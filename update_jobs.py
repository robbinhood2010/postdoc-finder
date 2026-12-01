"""Fetch postdoc positions from LinkedIn and build the website into the `site` folder.

Run every day by GitHub Actions (.github/workflows/update.yml).

    python3 update_jobs.py site [URL of the previous jobs.json]
"""
import json
import os
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request

import job_finder as jf

# ---- what to search (matches the CV) ----
POSTDOC = '"postdoctoral" OR "postdoc" OR "post-doctoral" OR "post doctoral"'
PD = '("postdoctoral" OR "postdoc" OR "post-doctoral")'
AREA_QUERIES = [  # used where postdocs are plentiful, to keep results on topic
    PD + ' AND (solar OR photovoltaic OR perovskite OR "solar cell")',
    PD + ' AND (hydrogen OR "renewable energy" OR "energy materials" OR battery OR electrochemical)',
    PD + ' AND (photonics OR optical OR optoelectronic OR laser OR microwave)',
    PD + ' AND ("control systems" OR microgrid OR "power systems" OR "smart grid" OR "power electronics")',
    PD + ' AND (semiconductor OR "electrical engineering" OR "machine learning" OR DFT OR "thin film")',
]
# code -> (LinkedIn geoId, queries)
COUNTRIES = {
    "SA": ("100459316", [POSTDOC]), "AE": ("104305776", [POSTDOC]), "QA": ("104170880", [POSTDOC]),
    "KW": ("103239229", [POSTDOC]), "BH": ("100425729", [POSTDOC]), "OM": ("103619019", [POSTDOC]),
    "EG": ("106155005", [POSTDOC]),
    "DE": ("101282230", AREA_QUERIES), "GB": ("101165590", AREA_QUERIES), "FR": ("105015875", AREA_QUERIES),
    "NL": ("102890719", AREA_QUERIES), "SE": ("105117694", AREA_QUERIES), "IT": ("103350119", AREA_QUERIES),
    "ES": ("105646813", AREA_QUERIES), "CH": ("106693272", AREA_QUERIES),
}
POSTED = "r2592000"       # last month
PAGES = int(os.environ.get("PAGES", "3"))            # 10 jobs per page, per area query
BROAD_PAGES = int(os.environ.get("BROAD_PAGES", "5"))  # per broad postdoc query
MAX_NEW_DETAILS = int(os.environ.get("MAX_NEW_DETAILS", "200"))  # the rest are fetched on later days
jf.MIN_GAP = float(os.environ.get("MIN_GAP", "1.5"))

IS_POSTDOC = re.compile(r"post[\s-]?doc|postdoktorand", re.I)

# Research areas: id, weight, pattern (matched on title + description)
AREAS = [
    ("solar", 6, r"solar|photovoltaic|perovskite|tandem cell|\bpv\b"),
    ("hydrogen", 4, r"hydrogen|electrocatal|photocatal|fuel cell|batter(y|ies)|energy storage|energy materials"),
    ("photonics", 4, r"photonic|optic|optoelectronic|laser|fib(er|re)|microwave|\brf\b|terahertz|millimeter"),
    ("control", 4, r"control system|microgrid|power system|smart grid|inverter|power electronic|grid integration"),
    ("electronics", 3, r"semiconductor|thin[- ]film|nanoelectronic|device physics|\bdft\b|first[- ]principles|electronic device"),
    ("ai", 2, r"machine learning|deep learning|artificial intelligence|\bai\b|optimi[sz]ation"),
]
EXTRA = [(2, r"electrical engineering|electronic engineering"), (2, r"renewable|sustainable energy|energy system")]


def rate(job, detail):
    """Score how well a postdoc fits the CV, and list its research areas."""
    title = job["title"]
    text = title + " " + (detail or {}).get("description", "")
    score, areas = 0, []
    for area, weight, pattern in AREAS:
        if re.search(pattern, text, re.I):
            areas.append(area)
            score += weight + (2 if re.search(pattern, title, re.I) else 0)
    score += sum(w for w, pattern in EXTRA if re.search(pattern, text, re.I))
    return score, areas or ["other"]


def previous_data(url):
    if not url:
        return {}
    try:
        req = urllib.request.Request(url + "?t=" + str(int(time.time())), headers={"User-Agent": jf.UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except Exception as e:  # first run, or the site is not live yet
        print("No previous jobs:", e)
        return {}


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "site"
    old = previous_data(sys.argv[2] if len(sys.argv) > 2 else "")
    old_ids = {j["id"] for j in old.get("jobs", [])}
    old_details = old.get("details", {})

    found, failed = {}, 0
    for code, (geo, queries) in COUNTRIES.items():
        for keywords in queries:
            pages = BROAD_PAGES if keywords == POSTDOC else PAGES
            for page in range(pages):
                q = {"keywords": keywords, "geoId": geo, "f_TPR": POSTED, "sortBy": "DD", "start": page * 10}
                try:
                    jobs = jf.parse_search(jf.fetch(jf.SEARCH_URL + urllib.parse.urlencode(q)))
                except Exception as e:
                    print(f"  {code} search failed: {e}")
                    failed += 1
                    break
                for j in jobs:
                    if IS_POSTDOC.search(j["title"]) and j["id"] not in found:
                        found[j["id"]] = {**j, "country": code, "isNew": bool(old_ids) and j["id"] not in old_ids}
                if len(jobs) < 10:
                    break
        print(f"{code}: {sum(1 for j in found.values() if j['country'] == code)} postdocs")

    if not found:
        sys.exit("LinkedIn returned no postdocs, keeping yesterday's page.")

    details, fetched = {}, 0
    # best title matches first, so the daily detail budget goes to the likeliest fits
    for j in sorted(found.values(), key=lambda j: -rate(j, None)[0]):
        d = old_details.get(j["id"])
        if (not d or d.get("error")) and fetched < MAX_NEW_DETAILS:
            try:
                d = jf.parse_detail(jf.fetch(jf.DETAIL_URL + j["id"]))
                fetched += 1
            except Exception as e:
                print(f"  details for {j['id']} failed: {e}")
                d = None
        if d:
            details[j["id"]] = d
        j["score"], j["areas"] = rate(j, d)

    os.makedirs(out, exist_ok=True)
    for f in ("index.html", "icon.png"):
        shutil.copy(f, os.path.join(out, f))
    data = {"updated": int(time.time() * 1000), "time": POSTED, "failed": failed,
            "jobs": list(found.values()), "details": details}
    with open(os.path.join(out, "jobs.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    print(f"Done: {len(found)} postdocs, {len(details)} with full details ({fetched} new), {failed} failed searches.")


if __name__ == "__main__":
    main()
