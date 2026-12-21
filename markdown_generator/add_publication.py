#!/usr/bin/env python3
"""Generate one Jekyll publication page for this site's _publications collection."""

import argparse
import codecs
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import urlopen
import xml.etree.ElementTree as ET


ARXIV_ID = re.compile(
    r"(?:[0-9]{4}\.[0-9]{4,5}|[a-z][a-z.-]*/[0-9]{7})(?:v[1-9][0-9]*)?", re.I
)
ARXIV_HOSTS = {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}
ARXIV_VENUE = "arXiv Preprint"
ATOM = {"atom": "http://www.w3.org/2005/Atom"}


def arxiv_id(value):
    value = value.strip()
    url = urlsplit(value)
    if url.scheme in {"http", "https"} and url.hostname in ARXIV_HOSTS:
        value = re.sub(r"^/(?:abs|pdf|html)/", "", url.path.rstrip("/"))
        value = value.removesuffix(".pdf")
    else:
        value = re.sub(r"^arxiv:\s*", "", value, flags=re.I)
    if not ARXIV_ID.fullmatch(value):
        raise ValueError(f"Expected an arXiv ID or arxiv.org article URL, got {value!r}.")
    return value


def fetch_arxiv(identifier):
    query = urlencode({"id_list": identifier})
    try:
        with urlopen(f"https://export.arxiv.org/api/query?{query}", timeout=15) as response:
            feed = ET.parse(response).getroot()
    except (OSError, ET.ParseError) as error:
        raise ValueError(
            f"arXiv lookup failed for {identifier}: {error}. "
            "Supply --title, --author, and --date to generate the page offline."
        ) from error

    # An error response can also contain an Atom entry. Check the returned ID.
    entry = feed.find("atom:entry", ATOM)
    if entry is not None:
        returned_id = entry.findtext("atom:id", "", ATOM).split("/abs/")[-1]
        unversioned_id = re.sub(r"v[0-9]+$", "", returned_id)
        if identifier in {returned_id, unversioned_id}:
            title = entry.findtext("atom:title", "", ATOM)
            authors = [name.text for name in entry.findall("atom:author/atom:name", ATOM) if name.text]
            published = entry.findtext("atom:published", "", ATOM)[:10]
            if title.strip() and authors and published:
                return title, authors, published
    raise ValueError(f"arXiv returned no complete record for {identifier}.")


def bibtex_text(value):
    # Decode text accents and remove case-protection braces outside inline math.
    parts = re.split(r"((?<!\\)\$(?:\\.|[^$\\])*\$|\\\(.*?\\\))", value, flags=re.S)
    parts[::2] = [
        re.sub(r"(?<!\\)[{}]", "", codecs.decode(part, "ulatex")) for part in parts[::2]
    ]
    return "".join(parts)


def read_bibtex(path, key):
    try:
        import latexcodec  # Registers the ulatex codec used by bibtex_text.
        from pybtex.database import parse_file
        from pybtex.exceptions import PybtexError
    except ImportError as error:
        raise ValueError("BibTeX import requires Pybtex. Install it with python3 -m pip install pybtex.") from error

    try:
        entries = parse_file(path, bib_format="bibtex").entries
        entry = entries[key]
    except KeyError as error:
        raise ValueError(f"BibTeX key {key!r} was not found in {path}.") from error
    except PybtexError as error:
        raise ValueError(f"Could not read {path}: {error}") from error

    authors = []
    for person in entry.persons.get("author", []):
        name = " ".join(
            person.first_names + person.middle_names + person.prelast_names + person.last_names
        )
        if person.lineage_names:
            name += ", " + " ".join(person.lineage_names)
        authors.append(bibtex_text(name))
    return entry.fields, authors


def bibtex_date(fields):
    if fields.get("date"):
        return fields["date"]
    if not fields.get("year"):
        return None
    month = fields.get("month", "1").strip()
    if not month.isdecimal():
        try:
            month = str(datetime.strptime(month[:3].title(), "%b").month)
        except ValueError as error:
            raise ValueError(f"Unrecognized BibTeX month {month!r}. Supply --date.") from error
    return f"{fields['year']}-{month}-{fields.get('day', '1')}"


def doi_url(doi):
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", doi.strip(), flags=re.I)
    if not re.fullmatch(r"10\.[0-9]+/\S+", doi):
        raise ValueError(f"Invalid DOI {doi!r}.")
    return "https://doi.org/" + quote(doi, safe="/:;()+%")


def site_text(value):
    return html.escape(value).replace("&#x27;", "&apos;")


def yaml_single(value):
    return "'" + value.replace("'", "''") + "'"


def render_page(title, authors, publication_date, venue, paper_url, arxiv_url, stem):
    authors_text = site_text(", ".join(authors))
    if not authors_text[0].isalpha() or " " not in authors_text or any(c in authors_text for c in ":#"):
        authors_text = yaml_single(authors_text)
    citation_title = title if title.endswith((".", "?", "!")) else title + "."
    citation_authors = ",  ".join(authors)
    citation = f' {citation_authors}, "{citation_title}" {venue}, {publication_date.year}.'

    lines = [
        "---",
        "title: " + json.dumps(site_text(title), ensure_ascii=False),
        "collection: publications",
        "authors: " + authors_text,
        f"permalink: /publication/{stem}",
        f"date: {publication_date.isoformat()}",
        "venue: " + yaml_single(site_text(venue)),
    ]
    links = []
    for field, label, url in (("paperurl", "URL", paper_url), ("arxivurl", "arXiv", arxiv_url)):
        if url:
            lines.append(f"{field}: {yaml_single(url)}")
            destination = f"<{url}>" if "(" in url or ")" in url else url
            links.append(f'- [{label}]({destination}){{:target="_blank"}}')
    lines.extend(["citation: " + yaml_single(site_text(citation)), "---"])
    if links:
        lines.extend(["Links to article:", *links])
    return "\n".join(lines) + "\n"


def build_page(args):
    fields, bib_authors = read_bibtex(args.bibtex, args.key) if args.bibtex else ({}, [])
    bib_url = fields.get("url", "").strip()
    parsed_bib_url = urlsplit(bib_url)
    if parsed_bib_url.hostname in ARXIV_HOSTS and parsed_bib_url.path.startswith(("/abs/", "/pdf/", "/html/")):
        bib_arxiv, bib_url = bib_url, ""
    else:
        bib_arxiv = None
    if (fields.get("archiveprefix") or fields.get("eprinttype", "")).casefold() == "arxiv":
        bib_arxiv = fields.get("eprint") or bib_arxiv
    arxiv_source = args.arxiv or fields.get("arxiv_link") or bib_arxiv
    identifier = arxiv_id(arxiv_source) if arxiv_source else None
    arxiv_url = f"https://arxiv.org/abs/{identifier}" if identifier else None

    title = args.title
    if not title and fields.get("title"):
        title = bibtex_text(fields["title"])
    authors = args.author or bib_authors
    venue = args.venue
    if not venue and fields:
        venue = bibtex_text(fields.get("journal") or fields.get("journaltitle") or fields.get("booktitle", ""))
    venue = " ".join((venue or (ARXIV_VENUE if identifier else "")).split())
    raw_date = args.date or bibtex_date(fields)
    is_preprint = venue.casefold() == ARXIV_VENUE.casefold()
    if identifier and (not title or not authors or (not raw_date and is_preprint)):
        arxiv_title, arxiv_authors, arxiv_date = fetch_arxiv(identifier)
        title = title or arxiv_title
        authors = authors or arxiv_authors
        if is_preprint:
            raw_date = raw_date or arxiv_date

    title = " ".join((title or "").split())
    authors = [" ".join(author.split()) for author in authors if author.strip()]
    if not (title and authors and venue and raw_date):
        raise ValueError(
            "A publication needs a title, at least one author, a venue, and a date. "
            "Supply the missing --title, --author, --venue, or --date."
        )
    try:
        publication_date = datetime.strptime(raw_date.strip(), "%Y-%m-%d").date()
    except ValueError as error:
        raise ValueError(f"Invalid date {raw_date!r}. Use YYYY-MM-DD.") from error

    paper_url = args.paper_url or (doi_url(args.doi) if args.doi else bib_url)
    if not paper_url and fields.get("doi"):
        paper_url = doi_url(fields["doi"])
    if paper_url:
        paper_url = paper_url.strip()
        url = urlsplit(paper_url)
        if url.scheme not in {"http", "https"} or not url.hostname or re.search(r"[\s<>\x00-\x1f]", paper_url):
            raise ValueError("The paper URL must be an HTTP(S) URL with any spaces percent-encoded.")

    slug = args.slug
    if slug is None:
        ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii")
        slug = re.sub(r"[^A-Za-z0-9_-]", "", ascii_title.replace(" ", "-"))
        slug = re.sub(r"-+", "-", slug).strip("-")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", slug):
        raise ValueError("Supply --slug starting with a letter or digit and using only ASCII letters, digits, hyphens, and underscores.")

    stem = f"{publication_date.isoformat()}-{slug}"
    return f"{stem}.md", render_page(title, authors, publication_date, venue, paper_url, arxiv_url, stem)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Supply fields on the command line to override imported metadata. "
               "For a journal article linked to arXiv, supply the journal venue and publication date "
               "on the command line or in the BibTeX entry.",
    )
    parser.add_argument("--arxiv", metavar="ID_OR_URL", help="arXiv ID or article URL. Fetches missing preprint metadata.")
    parser.add_argument("--bibtex", type=Path, metavar="FILE", help="Import one entry from a BibTeX file (requires Pybtex).")
    parser.add_argument("--key", help="Entry key to import with --bibtex.")
    parser.add_argument("--title", help="Publication title. Quote it to preserve spaces and TeX.")
    parser.add_argument("--author", action="append", metavar="NAME", help="Full author name. Repeat in order for each author.")
    parser.add_argument(
        "--date", metavar="YYYY-MM-DD",
        help="Publication date. BibTeX year/month/day fields default missing month or day to 1.",
    )
    parser.add_argument("--venue", help=f"Journal or conference name. Defaults to {ARXIV_VENUE!r} for arXiv entries.")
    publisher_link = parser.add_mutually_exclusive_group()
    publisher_link.add_argument("--doi", help="Journal DOI or DOI URL, used as the publisher link.")
    publisher_link.add_argument("--paper-url", help="Publisher or paper URL.")
    parser.add_argument("--slug", help="Override the title-derived part of the filename and permalink.")
    parser.add_argument(
        "--output-dir", type=Path, metavar="DIR",
        help="Output directory. Defaults to _publications beside the markdown_generator folder.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print the Markdown to stdout without writing a file.")
    args = parser.parse_args()
    if bool(args.bibtex) != bool(args.key):
        parser.error("--bibtex and --key must be supplied together.")

    try:
        filename, markdown = build_page(args)
        if args.dry_run:
            sys.stdout.write(markdown)
            return
        output_dir = args.output_dir or Path(__file__).resolve().parent.parent / "_publications"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / filename
        with output_path.open("x", encoding="utf-8", newline="\n") as output:
            output.write(markdown)
        print(output_path)
    except FileExistsError as error:
        parser.error(f"Already exists: {error.filename}.")
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
