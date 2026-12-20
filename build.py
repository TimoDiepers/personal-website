# Updates the papers and code lists in index.html from ORCID, Crossref,
# Unpaywall and GitHub. Runs weekly via .github/workflows/update.yml.
# If a source is down, its list just stays as it was.

import datetime, html, json, os, re, subprocess, sys, urllib.error, urllib.request

ORCID = "0009-0002-8566-8618"
ME = "Diepers"

# my most-starred repos: all my own public ones plus the ones I started
# under other orgs (those don't show up under my user)
ORG_REPOS = ["brightway-lca/bw_timex", "RWTH-LTT/optimex",
             "brightway-lca/dynamic_characterization"]
TOP = 5
SKIP = {"TimoDiepers/personal-website", "TimoDiepers/research-group-website-template"}

REPO_NOTES = {
    "brightway-lca/bw_timex": "time-explicit LCA on top of Brightway",
    "RWTH-LTT/optimex": "optimizing transition pathways with time-explicit LCA",
    "brightway-lca/dynamic_characterization": "dynamic characterization functions for emissions spread over time",
    "TimoDiepers/bw_timex_app": "a small Streamlit front end for bw_timex",
}
REPO_LINKS = {"brightway-lca/dynamic_characterization":
              [("docs", "https://dynamic-characterization.readthedocs.io/en/latest/")]}

PAPER_LINKS = {
    "10.1021/acs.est.6c06868": [("code", "https://github.com/RWTH-LTT/optimex/blob/main/notebooks/methanol_and_iron.ipynb")],
    "10.2139/ssrn.7612037": [("interactive demo", "https://timodiepers.github.io/grid-expansion-impacts/")],
    "10.21105/joss.09621": [("code", "https://github.com/brightway-lca/bw_timex")],
    "10.1007/s11367-025-02539-3": [("code", "https://github.com/brightway-lca/bw_timex/blob/main/notebooks/paper_case_study.ipynb")],
}
PAPER_NOTES = {
    "10.2139/ssrn.7612037": "The grid itself could go from 1% to about a fifth of German electricity’s climate impact by 2045.",
}
SHARED_FIRST = {"10.1007/s11367-025-02539-3": {"Müller", "Diepers"}}

# stuff ORCID gets wrong or doesn't have
HIDE = {"10.21203/rs.3.rs-9630408/v1",
        "dvs studie - nachhaltigkeit in der schweißtechnischen produktion",
        "nachhaltigkeit in der schweißtechnischen produktion"}
EXTRA_PAPERS = [("2025", "DVS Focus Report: Sustainability in Welding Manufacturing",
                 "https://publications.rwth-aachen.de/record/1011748", "Report (in German)")]
PAPER_TYPES = {"journal-article", "preprint", "report", "working-paper", "book-chapter",
               "book", "conference-paper", "dissertation-thesis", "review"}


def esc(s):
    return html.escape(str(s), quote=False)


def link(text, url):
    return f'<a href="{html.escape(url)}">{esc(text)}</a>'


def fetch(url, **headers):
    req = urllib.request.Request(url, headers={"User-Agent": "tidi.dev", **headers})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return None
        raise


def dig(d, *keys):
    for k in keys:
        d = (d or {}).get(k)
    return d


def authors(doi):
    work = dig(fetch(f"https://api.crossref.org/works/{doi}"), "message")
    if not work:
        return None
    shared = SHARED_FIRST.get(doi, set())
    names = []
    for a in work.get("author", []):
        last = a.get("family") or a.get("name") or ""
        first = " ".join(p[0] + "." for p in (a.get("given") or "").split())
        name = esc(f"{first} {last}".strip()) + ("*" if last in shared else "")
        names.append(f"<b>{name}</b>" if last == ME else name)
    return ", ".join(names) + (" (*shared first authorship)" if shared else "")


def pdf(doi):
    oa = fetch(f"https://api.unpaywall.org/v2/{doi}?email=timo.diepers@rwth-aachen.de")
    return dig(oa, "best_oa_location", "url_for_pdf")


def papers():
    data = fetch(f"https://pub.orcid.org/v3.0/{ORCID}/works", Accept="application/json")
    works = [g["work-summary"][0] for g in data["group"]]
    works = [w for w in works if w["type"] in PAPER_TYPES]

    # drop preprints once the published version is there
    def key(w):
        return re.sub(r"\W+", " ", dig(w, "title", "title", "value").lower()).strip()
    published = {key(w) for w in works if w["type"] != "preprint"}
    works = [w for w in works if w["type"] != "preprint" or key(w) not in published]

    rows = []
    for w in works:
        title = dig(w, "title", "title", "value")
        ids = dig(w, "external-ids", "external-id") or []
        doi = next((i["external-id-value"].lower() for i in ids
                    if i["external-id-type"] == "doi"), None)
        if doi in HIDE or title.lower() in HIDE:
            continue
        venue = dig(w, "journal-title", "value") or w["type"].replace("-", " ").capitalize()
        year = dig(w, "publication-date", "year", "value") or ""
        url = f"https://doi.org/{doi}" if doi else dig(w, "url", "value")
        who, links = None, []
        if doi:
            who = authors(doi)
            free = pdf(doi)
            if free:
                links.append(("pdf", free))
            if who:
                links.append(("bibtex", f"https://api.crossref.org/works/{doi}/transform/application/x-bibtex"))
            links += PAPER_LINKS.get(doi, [])
        rows.append((year, title, url, venue, who, links, PAPER_NOTES.get(doi)))

    have = {r[1].lower() for r in rows}
    rows += [(y, t, u, v, None, [], None) for y, t, u, v in EXTRA_PAPERS if t.lower() not in have]
    rows.sort(key=lambda r: r[0], reverse=True)

    out = []
    for year, title, url, venue, who, links, note in rows:
        s = f"<li>{link(title, url) if url else esc(title)}<br>\n"
        if who:
            s += f"{who}<br>\n"
        s += f"<i>{esc(venue)}</i>, {year}."
        if links:
            s += ' <span class="links">' + " / ".join(link(t, u) for t, u in links) + "</span>"
        if note:
            s += f"<br>\n{esc(note)}"
        out.append(s + "</li>")
    return "\n".join(out)


def code():
    token = os.environ.get("GITHUB_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    repos = []
    for name in ORG_REPOS:
        r = fetch(f"https://api.github.com/repos/{name}", **headers)
        if r:
            repos.append(r)
        else:
            print(f"can't see {name}, skipping", file=sys.stderr)
    mine = fetch("https://api.github.com/users/TimoDiepers/repos?type=owner&per_page=100", **headers)
    repos += [r for r in mine if not r["fork"] and not r["archived"] and r["full_name"] not in SKIP]
    repos.sort(key=lambda r: -r["stargazers_count"])
    for r in repos[:15]:
        print(f'  {r["stargazers_count"]:>4}  {r["full_name"]}')
    repos = repos[:TOP]
    out = []
    for r in repos:
        name, stars = r["full_name"], r["stargazers_count"]
        note = REPO_NOTES.get(name) or (r["description"] or "").rstrip(".")
        links = []
        if r["homepage"]:
            links.append(("docs" if "docs" in r["homepage"] else "site", r["homepage"]))
        links += REPO_LINKS.get(name, [])
        bits = [link(t, u) for t, u in links] + [f"{stars} star" + "s" * (stars != 1)]
        out.append(f'<li>{link(r["name"], r["html_url"])}'
                   f'{", " + esc(note) if note else ""} ({", ".join(bits)})</li>')
    return "\n".join(out)


def main():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")
    page = old = open(path, encoding="utf-8").read()
    failed = False

    for name, make in [("orcid", papers), ("github", code)]:
        try:
            block = make()
        except Exception as err:
            print(f"{name} failed: {err}", file=sys.stderr)
            failed = True
            continue
        page = re.sub(rf"(<!-- {name}:start -->\n).*?(<!-- {name}:end -->)",
                      lambda m: m[1] + block + "\n" + m[2], page, flags=re.S)
        print(f"{name}: {block.count('<li>')} entries")

    # "last updated" = today if anything changed, otherwise the last commit
    day = datetime.date.today()
    if page == old:
        try:
            last = subprocess.run(["git", "log", "-1", "--format=%cs"], cwd=os.path.dirname(path),
                                  capture_output=True, text=True, check=True).stdout.strip()
            day = datetime.date.fromisoformat(last)
        except Exception:
            pass
    page = re.sub(r'(<time id="updated">).*?(</time>)',
                  lambda m: f"{m[1]}{day.day} {day:%b %Y}{m[2]}", page)

    open(path, "w", encoding="utf-8").write(page)
    sys.exit(1 if failed else 0)


main()
