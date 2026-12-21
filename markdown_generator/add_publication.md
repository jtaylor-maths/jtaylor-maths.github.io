# Add a publication

Put [add_publication.py](add_publication.py) in your website’s `markdown_generator/` directory and run the commands below from the repository root. The script uses Python 3.9 or later. BibTeX import also requires Pybtex.

## Add an arXiv preprint

Replace the example ID with your paper’s arXiv ID or URL.

```bash
python3 markdown_generator/add_publication.py --arxiv 2303.10905 --dry-run
```

The script fetches the title, authors, and first submission date from arXiv and uses `arXiv Preprint` as the venue. Review the Markdown and rerun without `--dry-run` to write the file.

For an offline preview, supply `--title`, `--date`, and one `--author` per author alongside `--arxiv`. The script uses the ID to build the link.

## Import a BibTeX entry

Install Pybtex once in the Python environment you use for the script.

```bash
python3 -m pip install pybtex
```

Pass the `.bib` file and the key of the entry you want to import.

```bash
python3 markdown_generator/add_publication.py \
  --bibtex markdown_generator/pubs.bib \
  --key MeyerRaadTaylor_IndLimsNCCartans \
  --dry-run
```

The script uses the entry’s `url` or `doi` for the publisher link. It also reads the site’s `arxiv_link` field and standard arXiv `eprint` fields. If the entry stores the date as `year`, `month`, and `day`, a missing month or day defaults to `1`. Use `--date YYYY-MM-DD` to supply the publication date directly. Command-line metadata takes precedence over imported values.

## Enter an article manually

Use the journal or conference name and publication date. Give one `--author` per person, in the order they appear on the paper. Single quotes preserve shell-sensitive math such as `$C^*$` in the title.

```bash
python3 markdown_generator/add_publication.py \
  --title 'An example involving $C^*$-algebras' \
  --author 'First Author' \
  --author 'Second Author' \
  --date 2025-03-15 \
  --venue 'Journal Name' \
  --paper-url 'https://example.org/article' \
  --dry-run
```

Use `--doi` in place of `--paper-url` if you have a DOI. Add `--arxiv` with the paper’s ID or URL to include a separate preprint link alongside the publisher link.

## Save and publish

- Remove `--dry-run` to save `YYYY-MM-DD-Title-Slug.md` in `_publications/`. The matching permalink is `/publication/YYYY-MM-DD-Title-Slug`.
- Use `--output-dir ./publication-drafts` to write to a different directory. Use `--slug Short-Title` to set the title part of the filename and permalink.
- If the filename already exists, the script stops. To update that publication, preview the new Markdown and edit the existing file.
- Commit and push the new or updated file in `_publications/` through your usual GitHub Pages workflow.

Run `python3 markdown_generator/add_publication.py --help` for the full option list.
