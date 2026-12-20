# tidi.dev

One static `index.html`. No framework, no build step, no dependencies.

- **Edit by hand:** bio, contact links, news, talks.
- **Auto-generated:** the blocks between `<!-- orcid:start/end -->` and `<!-- github:start/end -->`.
  `build.py` (Python stdlib only) pulls works from ORCID, authors and BibTeX links from Crossref, open-access PDFs from Unpaywall, and repo stats from GitHub, then rewrites those blocks.
  `.github/workflows/update.yml` runs it every Monday and on demand (Actions → "Refresh ORCID + GitHub data" → Run workflow), committing only when something changed.
- **Config** sits at the top of `build.py`: featured repos, minimum stars for auto-listing your own repos, ORCID work types, hidden DOIs, extra links per DOI, equal-contribution authors, manual publications.

Run locally: `python3 build.py` (set `GITHUB_TOKEN` to avoid rate limits), then open `index.html`.

Deployed on Vercel as a static site (`vercel.json` sets framework to none and redirects the old detail-page URLs to `/`).
