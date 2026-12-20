#!/usr/bin/env python3
"""Refresh the auto-generated parts of index.html from ORCID and GitHub.

Stdlib only. Rewrites the blocks between <!-- NAME:start --> and <!-- NAME:end -->.
If a source fails, that block is left untouched and the script exits non-zero.
Run: python3 build.py   (set GITHUB_TOKEN to avoid API rate limits)
"""
import datetime, html, json, os, re, subprocess, sys, urllib.error, urllib.request

ORCID = "0009-0002-8566-8618"
GITHUB_USER = "TimoDiepers"

# Repos always listed (org repos don't show up under the user). Own public,
# non-fork repos with at least MIN_STARS stars are added automatically.
FEATURED_REPOS = [
    "brightway-lca/bw_timex",
    "RWTH-LTT/optimex",
    "brightway-lca/dynamic_characterization",
    "TimoDiepers/bw_timex_app",
]
MIN_STARS = 10
# Short descriptions in my own words (GitHub description is the fallback).
REPO_NOTES = {
    "brightway-lca/bw_timex": "time-explicit LCA on top of Brightway",
    "RWTH-LTT/optimex": "optimizing transition pathways with time-explicit LCA",
    "brightway-lca/dynamic_characterization": "dynamic characterization functions for emissions spread over time",
    "TimoDiepers/bw_timex_app": "a small Streamlit front end for bw_timex",
}
# Extra links per repo (e.g. docs when the repo has no homepage set).
REPO_LINKS = {"brightway-lca/dynamic_characterization":
              [("docs", "https://dynamic-characterization.readthedocs.io/en/latest/")]}
SKIP_REPOS = {"TimoDiepers/personal-website"}

# ORCID work types to show as publications.
PUB_TYPES = {"journal-article", "preprint", "report", "working-paper", "book-chapter",
             "book", "conference-paper", "dissertation-thesis", "review"}
# DOIs to hide. Preprints with the same title as a published work are dropped automatically.
HIDE_DOIS = {"10.21203/rs.3.rs-9630408/v1"}
# Titles to hide (lowercase), e.g. magazine write-ups of the same report.
HIDE_TITLES = {"dvs studie - nachhaltigkeit in der schweißtechnischen produktion",
               "nachhaltigkeit in der schweißtechnischen produktion"}
# Extra links per DOI, shown after the venue.
EXTRA_LINKS = {
    "10.1021/acs.est.6c06868": [("code", "https://github.com/RWTH-LTT/optimex/blob/main/notebooks/methanol_and_iron.ipynb")],
    "10.2139/ssrn.7612037": [("interactive demo", "https://timodiepers.github.io/grid-expansion-impacts/")],
    "10.21105/joss.09621": [("code", "https://github.com/brightway-lca/bw_timex")],
    "10.1007/s11367-025-02539-3": [("code", "https://github.com/brightway-lca/bw_timex/blob/main/notebooks/paper_case_study.ipynb")],
}
# One-line summary per paper, by DOI (or lowercase title for manual entries).
SUMMARIES = {
    "10.2139/ssrn.7612037": "The grid itself could go from 1% to about a fifth of German electricity's climate impact by 2045.",
}
# Works not (or not usefully) on ORCID: (year, title, url, venue).
MANUAL_PUBS = [
    ("2025", "DVS Focus Report: Sustainability in Welding Manufacturing",
     "https://publications.rwth-aachen.de/record/1011748", "Report (in German)"),
]
# Authors marked with * (equal contribution), by DOI -> family names.
EQUAL_CONTRIB = {"10.1007/s11367-025-02539-3": {"Müller", "Diepers"}}
MY_FAMILY_NAME = "Diepers"
UNPAYWALL_EMAIL = "timo.diepers@rwth-aachen.de"

TYPE_LABEL = {"preprint": "Preprint", "report": "Report", "working-paper": "Working paper",
              "dissertation-thesis": "Dissertation", "conference-paper": "Conference paper"}

e = lambda s: html.escape(str(s), quote=False)   # text
ea = lambda s: html.escape(str(s), quote=True)   # attribute values


def get(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "tidi.dev-build", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def get_or_none(url, headers=None):
    """Like get(), but a 404 (DOI unknown to the service) returns None."""
    try:
        return get(url, headers)
    except urllib.error.HTTPError as ex:
        if ex.code == 404:
            return None
        raise


def initials(given):
    parts = re.split(r"([\s-])", given or "")
    return "".join(p[0] + "." if p.strip(" -") else ("-" if p == "-" else " ") for p in parts if p).strip()


def authors_html(doi):
    """Author list from Crossref, own name in bold, equal contribution starred."""
    msg = (get_or_none(f"https://api.crossref.org/works/{doi}") or {}).get("message")
    if not msg:
        return None
    equal = EQUAL_CONTRIB.get(doi, set())
    names = []
    for a in msg.get("author", []):
        fam = a.get("family") or a.get("name") or ""
        name = e(f"{initials(a.get('given'))} {fam}".strip()) + ("*" if fam in equal else "")
        names.append(f"<b>{name}</b>" if fam == MY_FAMILY_NAME else name)
    return ", ".join(names) + (" (*shared first authorship)" if equal else "")


def oa_pdf(doi):
    d = get_or_none(f"https://api.unpaywall.org/v2/{doi}?email={UNPAYWALL_EMAIL}")
    loc = (d or {}).get("best_oa_location") or {}
    return loc.get("url_for_pdf")


def val(d, *keys):
    for k in keys:
        d = (d or {}).get(k)
    return d


def orcid_block():
    data = get(f"https://pub.orcid.org/v3.0/{ORCID}/works", {"Accept": "application/json"})
    items, seen = [], set()
    works = [g["work-summary"][0] for g in data.get("group", [])]  # ORCID's preferred version
    works = [w for w in works if w.get("type") in PUB_TYPES]
    norm = lambda w: re.sub(r"\W+", " ", (val(w, "title", "title", "value") or "").lower()).strip()
    published = {norm(w) for w in works if w["type"] != "preprint"}
    works = [w for w in works if not (w["type"] == "preprint" and norm(w) in published)]
    for w in works:
        title = val(w, "title", "title", "value") or ""
        ids = val(w, "external-ids", "external-id") or []
        doi = next((i["external-id-value"].lower() for i in ids if i.get("external-id-type") == "doi"), None)
        if doi in HIDE_DOIS or title.lower() in seen or title.strip().lower() in HIDE_TITLES:
            continue
        seen.add(title.lower())
        url = f"https://doi.org/{doi}" if doi else val(w, "url", "value")
        year = val(w, "publication-date", "year", "value") or ""
        venue = val(w, "journal-title", "value") or TYPE_LABEL.get(w["type"], "")
        links = []
        authors = None
        if doi:
            authors = authors_html(doi)
            pdf = oa_pdf(doi)
            if pdf:
                links.append(("pdf", pdf))
            if authors is not None:  # Crossref knows it, so it can render BibTeX
                links.append(("bibtex", f"https://api.crossref.org/works/{doi}/transform/application/x-bibtex"))
        links += EXTRA_LINKS.get(doi, [])
        items.append((year, title, url, venue, authors, links, SUMMARIES.get(doi)))
    known = {t.lower() for _, t, *_ in items}
    items += [(y, t, u, v, None, [], SUMMARIES.get(t.lower())) for y, t, u, v in MANUAL_PUBS
              if t.lower() not in known]
    items.sort(key=lambda x: x[0], reverse=True)
    out = []
    for year, title, url, venue, authors, extra, summary in items:
        head = f'<a href="{ea(url)}">{e(title)}</a>' if url else e(title)
        who = f"<br>\n{authors}" if authors else ""
        meta = ", ".join(x for x in (f"<i>{e(venue)}</i>" if venue else "", year) if x) + "."
        links = (" " + " / ".join(f'<a href="{ea(u)}">{e(l)}</a>' for l, u in extra)) if extra else ""
        note = f"<br>\n{e(summary)}" if summary else ""
        out.append(f"<li>{head}{who}<br>\n{meta}{links}{note}</li>")
    return "\n".join(out)


def github_block():
    tok = os.environ.get("GITHUB_TOKEN")
    h = {"Accept": "application/vnd.github+json", **({"Authorization": f"Bearer {tok}"} if tok else {})}
    repos = {}
    for name in FEATURED_REPOS:
        r = get_or_none(f"https://api.github.com/repos/{name}", h)
        if r is None:  # private, renamed or deleted
            print(f"::warning::GitHub repo {name} not found (private?), skipped", file=sys.stderr)
            continue
        repos[r["full_name"]] = r
    own = get(f"https://api.github.com/users/{GITHUB_USER}/repos?type=owner&per_page=100", h)
    for r in own:
        if not r["fork"] and not r["archived"] and not r["private"] and r["stargazers_count"] >= MIN_STARS:
            repos.setdefault(r["full_name"], r)
    featured = [repos.pop(n) for n in list(repos) if n in FEATURED_REPOS]
    rest = sorted((r for n, r in repos.items() if n not in SKIP_REPOS),
                  key=lambda r: r["stargazers_count"], reverse=True)
    out = []
    for r in featured + rest:
        desc = REPO_NOTES.get(r["full_name"]) or (r.get("description") or "").strip().rstrip(".")
        s = r["stargazers_count"]
        links = [("docs" if re.search(r"docs|readthedocs", h) else "site", h)
                 for h in [r.get("homepage")] if h]
        links += REPO_LINKS.get(r["full_name"], [])
        bits = [f'<a href="{ea(u)}">{e(l)}</a>' for l, u in links] + [f"{s} star{'s' * (s != 1)}"]
        out.append(f'<li><a href="{ea(r["html_url"])}">{e(r["name"])}</a>'
                   f'{", " + e(desc) if desc else ""} ({", ".join(bits)})</li>')
    return "\n".join(out)


def main():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")
    page = original = open(path, encoding="utf-8").read()
    ok = True
    for name, fn in (("orcid", orcid_block), ("github", github_block)):
        try:
            block = fn()
        except Exception as ex:  # keep the old block on any failure
            print(f"{name}: failed ({ex}); keeping previous content", file=sys.stderr)
            ok = False
            continue
        pat = re.compile(rf"(<!-- {name}:start -->\n).*?(<!-- {name}:end -->)", re.S)
        page = pat.sub(lambda m: m.group(1) + block + "\n" + m.group(2), page)
        print(f"{name}: {block.count('<li>')} items")
        for t in re.findall(r'<li><a href="[^"]*">([^<]*)</a>', block):
            print(f"  - {html.unescape(t)}")
    # Last updated: today if the refresh changed anything, else the latest commit's date.
    if page != original:
        day = datetime.date.today()
    else:
        try:
            day = datetime.date.fromisoformat(subprocess.run(
                ["git", "log", "-1", "--format=%cs"], capture_output=True, text=True,
                check=True, cwd=os.path.dirname(path)).stdout.strip())
        except Exception:
            day = None
    if day:
        stamp = f"{day.day} {day:%b %Y}"
        page = re.sub(r'(<time id="updated">)[^<]*(</time>)', rf"\g<1>{stamp}\g<2>", page)
    open(path, "w", encoding="utf-8").write(page)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
