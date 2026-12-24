"""Rewrites README.md and jobs.csv from a Jobs Every Hour list feed. Runs in GitHub Actions; standard library only.
list.json names the feed and how the list is cut into sections; if the feed cannot be read, both files stay as they are."""
import csv, datetime, json, re, sys, urllib.request

C = json.load(open("list.json", encoding="utf-8"))
APPLY = False           # set by main(): the feed names the employer's own address
MOST = 470_000          # GitHub shows the first 512 KB of a README


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "daily-job-list (+https://github.com/" + C["repo"] + ")"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def cell(s):
    return " ".join(str(s or "").replace("|", "/").replace("[", "(").replace("]", ")").replace("<", "‹").split())


def link(u):
    return str(u or "").replace(" ", "%20").replace("|", "%7C").replace("(", "%28").replace(")", "%29")


def day(s):
    try: d = datetime.date.fromisoformat(str(s)[:10])
    except ValueError: return ""
    return f"{d:%b} {d.day}"


def place(j):
    p = cell(j.get("location"))
    if j.get("remote") and "remote" not in p.lower(): p = (p + " · Remote").strip(" ·")
    return (p or "—") + (f" · and {j['also']} more" if j.get("also") else "")


def row(j):
    go = f'<a href="{link(j["apply"]).replace(chr(34), "%22")}" rel="nofollow">Apply</a>' if str(j.get("apply") or "").startswith("http") else ""
    return f"| **{cell(j['company'])}** | [{cell(j['title'])}]({link(j['url'])}) | {place(j)} | {cell(j.get('salary')) or '—'} | {day(j.get('posted'))} |" + (f" {go} |" if APPLY else "")


def field(j):
    return next((name for name, rx in C.get("fields", []) if re.search(rx, j["title"], re.I)), C.get("rest", "Other roles"))


def sections(jobs):
    """[(name, jobs)]: the countries named in "countries" first and by field in the first of them, or by field only."""
    names = [n for n, _ in C.get("fields", [])] + [C.get("rest", "Other roles")]
    by_field = lambda js, tail="": [(n + tail, got) for n in names if (got := [j for j in js if field(j) == n])]
    if not C.get("countries") or not any(j.get("country") for j in jobs): return by_field(jobs)
    out, left = [], list(jobs)
    for i, (name, lands) in enumerate(C["countries"]):
        here = [j for j in left if j.get("country") in lands]
        left = [j for j in left if j.get("country") not in lands]
        out += by_field(here, f": {name}") if not i and C.get("fields") else [(name, here)] if here else []
    return out + ([("Other countries", left)] if left else [])


def together(jobs):
    """One employer's same job in several places is one row, and one employer has at most C["each"] rows, so nobody fills the list."""
    first, n, out = {}, {}, []
    for j in jobs:
        if C.get("skip") and re.search(C["skip"], j["title"], re.I): continue
        k = (j["company"].lower(), re.sub(r"\W+", " ", j["title"].lower()).strip())
        if k in first: first[k]["also"] = first[k].get("also", 0) + 1; continue
        n[k[0]] = n.get(k[0], 0) + 1
        if n[k[0]] > C.get("each", 15): continue
        first[k] = j = dict(j); out.append(j)
    return out


def anchor(name):
    return re.sub(r"[^\w\- ]", "", name.lower()).replace(" ", "-")


def readme(jobs, total, today):
    jobs = together(jobs)
    secs = sections(jobs)
    more = " · ".join(f"[{name}]({url})" for name, url in C["more"])
    toc = "\n".join(f"| [{n}](#{anchor(n)}) | {len(js):,} |" for n, js in secs)
    head = "| Company | Role | Location | Pay | Posted |" + (" Apply |" if APPLY else "") + "\n" + "| --- " * (5 + APPLY) + "|\n"
    body = "\n\n".join(f"## {n}\n\n{head}" + "\n".join(map(row, js)) + "\n\n[Back to the top](#contents)" for n, js in secs)
    return f"""# {C['title']}

{C['intro']}

**{total:,} open · {len(jobs):,} of the newest below · updated {today:%B} {today.day}, {today.year}**

The jobs come from employers' own career pages, and a job drops off once its employer closes it. The role opens the full posting on
[Jobs Every Hour]({C['page']}){"; **Apply** goes to the employer's own page" if APPLY else ", where the button takes you to the employer's own page"}. Pay is shown where the employer states it.

⭐ Star this repository to find it again, or watch it to see new jobs as they come in. Prefer a spreadsheet? Take [jobs.csv](jobs.csv).

## Contents

| Section | Jobs |
| --- | --- |
{toc}

{body}

## More

{more}

The same list as JSON: {C['feed']} (free, no key; please link back to [Jobs Every Hour](https://jobseveryhour.com/)).
Something wrong in a row? [Open an issue](https://github.com/{C['repo']}/issues) with the link.
"""


def main():
    global APPLY
    try: d = fetch(C["feed"])
    except Exception as err: print("feed not reachable, nothing changed:", err); return
    jobs = d.get("jobs") or []
    if not jobs: print("feed is empty, nothing changed"); return
    APPLY = any(j.get("apply") for j in jobs)
    today = datetime.date.today()
    text = readme(jobs, d.get("total", len(jobs)), today)
    while len(text.encode()) > MOST:          # the oldest go first
        jobs = jobs[:-25]; text = readme(jobs, d.get("total", len(jobs)), today)
    with open("README.md", "w", encoding="utf-8") as f: f.write(text)
    with open("jobs.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["company", "title", "location", "country", "remote", "pay", "posted", "page", "apply"])
        # a cell that begins like a formula is written as text, so a spreadsheet does not run it
        safe = lambda s: "'" + s if s and s[0] in "=+-@" else s
        for j in jobs: w.writerow([safe(str(x or "")) for x in (j["company"], j["title"], j.get("location"), j.get("country"), "yes" if j.get("remote") else "", j.get("salary"), j.get("posted"), j["url"], j.get("apply") or j["url"])])
    print(f"README.md and jobs.csv rewritten: {len(together(jobs))} rows from {len(jobs)} jobs in {len(sections(jobs))} sections, {d.get('total')} open, {len(text.encode()):,} bytes")


main()
