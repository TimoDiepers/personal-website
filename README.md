# tidi.dev

My homepage. Plain HTML: `index.html` and `cv.html`, edit and push.

The papers and code lists are filled in by `build.py` (no dependencies) from
ORCID, Crossref, Unpaywall and GitHub. A GitHub Action runs it every Monday and
after every push, and commits if anything changed. To run it locally:

    python3 build.py

Hosted on Vercel, see `vercel.json`.
