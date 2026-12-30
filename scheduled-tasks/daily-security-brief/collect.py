"""Collects new CVEs, exploited vulnerabilities and industrial advisories, and matches them to an asset list.

Usage:   python3 collect.py HOURS [assets.csv] [time zone]
Reads:   assets.csv with the columns Vendor, Tool, Severity and, optionally, Aliases
Writes:  collected.json (what changed) and kev.json (CISA dates, used by render.py)

Aliases are separated by semicolons and add names the vendor column does not contain:
  jira; confluence     extra names to match
  -apple               do not match this vendor name (too broad)
  pypi:requests        also report the current version of this Python package

Standard library only. Every source is an official mirror on GitHub, or PyPI.
"""
import csv, json, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

HOURS = int(sys.argv[1]) if len(sys.argv) > 1 else 26
ASSETS = sys.argv[2] if len(sys.argv) > 2 else "assets.csv"
ZONE = ZoneInfo(sys.argv[3] if len(sys.argv) > 3 else "Europe/Berlin")

RAW = "https://raw.githubusercontent.com/"
CVE = RAW + "CVEProject/cvelistV5/main/cves/"
KEV = RAW + "cisagov/kev-data/develop/known_exploited_vulnerabilities.json"
ICS = RAW + "cisagov/CSAF/develop/csaf_files/OT/white/"
TOO_BROAD = {"", "os", "oss", "lg", "in-house", "in house", "internal", "open source", "various", "n/a"}

now = datetime.now(timezone.utc)
since = now - timedelta(hours=HOURS)
monday = (now.astimezone(ZONE) - timedelta(days=now.astimezone(ZONE).weekday())).replace(
    hour=0, minute=0, second=0, microsecond=0)
problems = []


def read(url):
    for _ in range(2):
        try:
            return urllib.request.urlopen(url, timeout=40).read()
        except Exception as error:
            message = f"{url}: {error}"
    problems.append(message)
    return None


def get(url):
    body = read(url)
    return json.loads(body) if body else None


# ---------- asset list ----------
with open(ASSETS, encoding="utf-8-sig") as handle:
    assets = [{(k or "").strip().lower(): (v or "").strip() for k, v in row.items() if isinstance(v, str) or v is None}
              for row in csv.DictReader(handle)]
if not assets or not {"vendor", "tool", "severity"} <= set(assets[0]):
    sys.exit("The asset list needs a header line with Vendor, Tool and Severity, and at least one row.")

terms, blocked, packages = set(), set(TOO_BROAD), set()
for asset in assets:
    for part in re.split(r"[/(),]", asset["vendor"]):
        terms.add(re.sub(r"^(formerly|via)\s+", "", part.strip().lower()))
    for alias in filter(None, (a.strip().lower() for a in asset.get("aliases", "").split(";"))):
        if alias.startswith("-"):
            blocked.add(alias[1:].strip())
        elif alias.startswith("pypi:"):
            packages.add(alias[5:].strip())
        else:
            terms.add(alias)
terms -= blocked
MATCH = re.compile(r"(?<!\w)(" + "|".join(sorted(map(re.escape, terms), key=len, reverse=True)) + r")(?!\w)", re.I)
KERNEL = re.compile(r"\blinux\b", re.I)

# ---------- exploited vulnerabilities (CISA KEV) ----------
kev = (get(KEV) or {"vulnerabilities": []})
with open("kev.json", "w", encoding="utf-8") as handle:
    json.dump({v["cveID"]: {"added": v["dateAdded"], "due": v["dueDate"],
                            "ransomware": v.get("knownRansomwareCampaignUse") == "Known"}
               for v in kev["vulnerabilities"]}, handle)
known = {v["cveID"] for v in kev["vulnerabilities"]}


def kev_since(day, only_matches=False):
    return [{key: v[key] for key in ("cveID", "vendorProject", "product", "dateAdded", "dueDate", "shortDescription")}
            for v in kev["vulnerabilities"]
            if v["dateAdded"] >= day.strftime("%Y-%m-%d")
            and (not only_matches or MATCH.search(f"{v['vendorProject']} {v['product']}"))]


# ---------- new CVEs ----------
published = {}
for entry in get(CVE + "deltaLog.json") or []:
    moment = datetime.fromisoformat(entry["fetchTime"].replace("Z", "+00:00"))
    if moment >= min(since, monday):
        for item in entry.get("new", []):
            published.setdefault(item["cveId"], (moment, item["githubLink"]))


def record(pair):
    moment, link = pair
    data = get(link)
    if not data or "cna" not in data.get("containers", {}):
        return None
    cna = data["containers"]["cna"]
    products = sorted({f"{a.get('vendor', '')} {a.get('product') or a.get('packageName', '')}".strip()
                       for a in cna.get("affected", [])})
    text = next((d["value"] for d in cna.get("descriptions", []) if d.get("lang", "").startswith("en")), "")
    scores = [metric[k]["baseScore"]
              for box in [cna] + data["containers"].get("adp", []) for metric in box.get("metrics", [])
              for k in metric if k.startswith("cvssV") and "baseScore" in metric[k]]
    name = " ".join(products).strip() or cna.get("title", "")
    identifier = data["cveMetadata"]["cveId"]
    return {"id": identifier, "moment": moment, "products": products[:5], "cvss": max(scores, default=None),
            "title": cna.get("title", ""), "text": text[:500], "in_kev": identifier in known,
            "kernel": bool(KERNEL.search(name)), "match": bool(MATCH.search(name))}


with ThreadPoolExecutor(24) as pool:
    records = [r for r in pool.map(record, published.values()) if r]


def tidy(rows, limit):
    rows = sorted(rows, key=lambda r: (r["in_kev"], r["cvss"] or 0), reverse=True)[:limit]
    return [{k: v for k, v in r.items() if k not in ("moment", "kernel", "match")} for r in rows]


recent = [r for r in records if r["moment"] >= since]
matches = [r for r in recent if r["match"] and not r["kernel"]]
kernel = [r for r in recent if r["kernel"]]

week = [r for r in records if r["moment"] >= monday]
days = []
for offset in range(now.astimezone(ZONE).weekday() + 1):
    day = (monday + timedelta(days=offset)).date()
    rows = [r for r in week if r["moment"].astimezone(ZONE).date() == day]
    days.append({"date": day.isoformat(), "new": len(rows),
                 "critical": sum((r["cvss"] or 0) >= 9 for r in rows),
                 "matches": sum(r["match"] and not r["kernel"] for r in rows)})

# ---------- industrial control systems (CISA) ----------
industrial = []
for line in (read(ICS + "changes.csv") or b"").decode().splitlines():
    path, stamp = [x.strip('"') for x in line.split(",")[:2]]
    if stamp >= (since - timedelta(days=1)).strftime("%Y-%m-%d"):
        document = (get(ICS + path) or {}).get("document", {})
        industrial.append({"id": path.split("/")[-1][:-5].upper(), "date": stamp[:10], "title": document.get("title")})

# ---------- tracked Python packages ----------
versions = {}
for package in sorted(packages):
    info = get(f"https://pypi.org/pypi/{package}/json") or {}
    versions[package] = {"latest": info.get("info", {}).get("version"),
                         "known_flaws": [f.get("aliases") or f.get("id") for f in info.get("vulnerabilities", [])]}

result = {
    "generated_utc": now.isoformat(timespec="minutes"),
    "window_start_utc": since.isoformat(timespec="minutes"),
    "asset_rows": len(assets),
    "kev_version": kev.get("catalogVersion"),
    "kev_new": kev_since(since - timedelta(days=1)),
    "kev_matches_30_days": kev_since(since - timedelta(days=30), only_matches=True),
    "cves_new": len(recent),
    "matches_total": len(matches), "matches": tidy(matches, 60),
    "linux_kernel_new": len(kernel), "linux_kernel_top": tidy(kernel, 3),
    "industrial": industrial[:40],
    "packages": versions,
    "week": {"start": monday.date().isoformat(), "days": days, "cves_new": len(week),
             "critical_new": sum((r["cvss"] or 0) >= 9 for r in week),
             "kev_new": len(kev_since(monday)), "kev_matches": kev_since(monday, only_matches=True),
             "critical_candidates": tidy([r for r in week if r["match"] and not r["kernel"]
                                          and ((r["cvss"] or 0) >= 9 or r["in_kev"])], 25)},
    "problems": problems[:20], "problems_total": len(problems),
}
with open("collected.json", "w", encoding="utf-8") as handle:
    json.dump(result, handle, indent=1, ensure_ascii=False)
print(json.dumps(result, indent=1, ensure_ascii=False))
