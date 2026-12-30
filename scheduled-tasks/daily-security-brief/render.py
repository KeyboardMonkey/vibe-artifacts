"""Turns brief.json into the email (email.html, email.txt) and the attached report (HTML).

Usage:   python3 render.py brief.json
Reads:   brief.json (written by the routine), collected.json and kev.json (written by collect.py)
Writes:  email.html, email.txt, security-brief-YYYY-MM-DD.html

It checks the brief first and stops with a list of problems if something is missing or inconsistent.
All counts, deadlines and charts are calculated here, so they cannot disagree with the table.
Standard library only.
"""
import hashlib, html, json, os, re, sys
from datetime import date, timedelta

e = html.escape
brief = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "brief.json", encoding="utf-8"))
collected = json.load(open("collected.json", encoding="utf-8"))
kev = json.load(open("kev.json", encoding="utf-8"))
today = date.fromisoformat(brief["date"])

#            colour,    tint,      dark text, meaning
PRIORITY = {
    "ACT NOW":      ("#B3202A", "#FBE9EA", "#FF9A9A", "Exploited, and important to you. Fix or contain today."),
    "ASK SUPPLIER": ("#0B6477", "#E3F1F4", "#74CFDF", "Equipment or a service someone else runs. Ask them today."),
    "THIS WEEK":    ("#8F5400", "#FCF0DC", "#F2BC66", "Serious, but with less pressure. Plan it this week."),
    "PLAN":         ("#465373", "#ECEFF6", "#B4C0DE", "No rush. Put it on the list."),
}
NAME = {"ACT NOW": "Act now", "ASK SUPPLIER": "Ask the supplier", "THIS WEEK": "This week", "PLAN": "Plan"}
EXPLOITED = {"yes": "Exploited", "reported": "Attacks reported", "demonstrated": "Demonstrated only",
             "no": "Not exploited", "not stated": "Not stated"}

# ---------- checks ----------
problems = []


def check(condition, message):
    if not condition:
        problems.append(message)


def check_sources(where, sources):
    check(sources, f"{where}: needs at least one source")
    for source in sources or []:
        check(re.match(r"https?://\S+$", source.get("url", "")), f"{where}: bad link {source.get('url')!r}")


check("\u2014" not in json.dumps(brief, ensure_ascii=False), "The brief contains an em dash")
check(brief.get("headline"), "headline is missing")
check(len(brief.get("headline", "").split()) <= 28, "headline is longer than 28 words")
check(2 <= len(brief.get("insights", [])) <= 5, "insights needs 2 to 5 entries")
for index, item in enumerate(brief["findings"] + brief.get("week", []), 1):
    where = f"Finding {index} ({item.get('tool')})"
    check(item.get("priority") in PRIORITY, f"{where}: unknown priority {item.get('priority')!r}")
    check(re.fullmatch(r"P[0-4]", item.get("level", "")), f"{where}: level must be P0 to P4")
    for key in ("tool", "title", "what", "action", "area"):
        check(item.get(key), f"{where}: {key} is missing")
    check(len(item.get("title", "").split()) <= 14, f"{where}: title is longer than 14 words")
    check(len(item.get("what", "").split()) <= 45, f"{where}: what is longer than 45 words")
    check(item.get("exploited") in EXPLOITED, f"{where}: unknown exploited value {item.get('exploited')!r}")
    for cve in item.get("cves", []):
        check(re.fullmatch(r"CVE-\d{4}-\d{4,}", cve.get("id", "")), f"{where}: bad CVE {cve.get('id')!r}")
        check(cve.get("score") is None or 0 <= cve["score"] <= 10, f"{where}: bad score")
    if "CISA" in (item.get("exploited_by") or ""):
        check(any(c["id"] in kev for c in item.get("cves", [])), f"{where}: says CISA, but no CVE is in the CISA list")
    check_sources(where, item.get("sources"))
for breach in brief.get("breaches", []):
    check(breach.get("status") in ("confirmed", "claimed"), f"Breach {breach.get('org')}: status must be confirmed or claimed")
    check_sources(f"Breach {breach.get('org')}", breach.get("sources"))
for source in brief["sources"]:
    check(source.get("status") in ("read", "older copy", "failed"), f"Source {source.get('name')}: unknown status")
if problems:
    sys.exit("Fix these problems in brief.json, then run this again:\n- " + "\n- ".join(problems))

# ---------- shared calculations ----------
order = list(PRIORITY)
findings = sorted(brief["findings"], key=lambda f: (order.index(f["priority"]), f["level"],
                                                    -max([c.get("score") or 0 for c in f.get("cves", [])] or [0])))
counts = {p: sum(f["priority"] == p for f in findings) for p in order}
top = next((p for p in order if counts[p]), None)
state = {"ACT NOW": "#B3202A", "ASK SUPPLIER": "#B3202A", "THIS WEEK": "#8F5400"}.get(top, "#1B6B45")
long_date = f"{today:%A}, {today.day} {today:%B %Y}"
short = lambda d: f"{d.day} {d:%b}"
week = collected["week"]
read_ok = sum(s["status"] == "read" for s in brief["sources"])


def deadline(item):
    """Earliest CISA deadline of the finding's CVEs, as (date, text, is urgent)."""
    dates = sorted(date.fromisoformat(kev[c["id"]]["due"]) for c in item.get("cves", []) if c["id"] in kev)
    if not dates:
        return None
    left = (dates[0] - today).days
    text = (f"CISA date passed {-left} day{'s' * (left != -1)} ago" if left < 0 else "CISA date is today" if left == 0
            else f"CISA date in {left} day{'s' * (left != 1)}")
    return dates[0], text, left <= 3


board = sorted(({"tool": f["tool"], "id": c["id"], "added": date.fromisoformat(kev[c["id"]]["added"]),
                 "due": date.fromisoformat(kev[c["id"]]["due"]), "ransomware": kev[c["id"]]["ransomware"]}
                for f in findings for c in f.get("cves", []) if c["id"] in kev), key=lambda b: b["due"])
overdue = [b for b in board if b["due"] < today]

# ---------- email ----------
FONT = "font-family:Segoe UI,Arial,sans-serif;"
INK, SOFT, LINE = "#1A2338", "#55607A", "#D9DFEA"
BASE = f"border-collapse:collapse;{FONT}font-size:13px;line-height:19px;color:{INK}"  # cells inherit this from their table


def chip(text, colour, solid=True):
    look = f"background:{colour};color:#FFFFFF" if solid else f"background:#FFFFFF;color:{colour};border:1px solid {colour}"
    return (f'<span style="{look};font-size:11px;font-weight:600;line-height:16px;padding:1px 7px;'
            f'border-radius:4px;display:inline-block;margin:0 4px 4px 0">{e(text)}</span>')


def email_links(sources):
    return "<br>".join(f'<a href="{e(s["url"])}" style="color:#1D4FA8">{e(s["name"])}</a>' for s in sources)


def heading(text, note=""):
    extra = f'<div style="{FONT}font-size:13px;color:{SOFT};padding-top:2px">{e(note)}</div>' if note else ""
    return (f'<tr><td style="padding:28px 24px 10px"><div style="{FONT}font-size:19px;font-weight:700;color:{INK}">'
            f'{e(text)}</div>{extra}</td></tr>')


def email_group(priority):
    colour, tint, _, meaning = PRIORITY[priority]
    rows = [f for f in findings if f["priority"] == priority]
    if not rows:
        return ""
    head = f"font-size:12px;font-weight:600;color:{SOFT};text-align:left;padding:8px 10px;border-bottom:1px solid {LINE};background:#F5F7FB"
    cell = f"padding:12px 10px;vertical-align:top;border-bottom:1px solid {LINE}"
    out = (f'<tr><td class="p" style="padding:22px 24px 0"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
           f'style="{BASE}"><tr><td colspan="4" bgcolor="{colour}" style="background:{colour};color:#FFFFFF;'
           f'{FONT}padding:11px 14px;border-radius:6px 6px 0 0"><span style="font-size:17px;font-weight:700">{NAME[priority]}: '
           f'{len(rows)}</span><span style="font-size:13px">&nbsp;&nbsp;{e(meaning)}</span></td></tr>'
           f'<tr class="hd"><th width="19%" style="{head}">Your tool</th><th width="37%" style="{head}">What happened</th>'
           f'<th width="32%" style="{head}">What to do</th><th width="12%" style="{head}">Sources</th></tr>')
    for f in rows:
        due = deadline(f)
        cves = "".join(f'<div style="font-size:12px;color:{SOFT}">{e(c["id"])}'
                       + (f', <b style="color:{INK}">{c["score"]:.1f}</b>' if c.get("score") is not None else ", no score yet")
                       + "</div>" for c in f.get("cves", []))
        out += (f'<tr><td class="c" bgcolor="{tint}" style="{cell};background:{tint};border-left:4px solid {colour}"><b>{e(f["tool"])}</b>'
                f'<div style="padding-top:5px">{chip(f["level"], colour)}{chip(f["tag"], colour, False) if f.get("tag") else ""}</div>'
                + (f'<div style="font-size:12px;color:{SOFT}">{e(f["condition"])}</div>' if f.get("condition") else "")
                + f'</td><td class="c" style="{cell}"><b>{e(f["title"])}</b><div style="padding:3px 0 5px">{e(f["what"])}</div>{cves}</td>'
                f'<td class="c" style="{cell}">{chip(EXPLOITED[f["exploited"]], "#B3202A", True) if f["exploited"] in ("yes", "reported") else chip(EXPLOITED[f["exploited"]], "#55607A", False)}'
                + (chip(due[1], "#B3202A" if due[2] else "#55607A", False) if due else "")
                + f'<div>{e(f["action"])}</div></td><td class="c z" style="{cell}">{email_links(f["sources"])}</td></tr>')
    return out + "</table></td></tr>"


def tile(value, label, colour):
    return (f'<td width="25%" style="padding:0 4px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'<td bgcolor="{colour}" align="center" style="background:{colour};border-radius:6px;padding:12px 6px;color:#FFFFFF;{FONT}">'
            f'<div style="font-size:28px;line-height:32px;font-weight:700">{value}</div><div style="font-size:12px">{e(label)}</div>'
            f'</td></tr></table></td>')


def email_week():
    items = brief.get("week", [])
    facts = [(f"{week['cves_new']:,}", "new vulnerabilities published"), (f"{week['critical_new']:,}", "of them critical (9.0 or higher)"),
             (week["kev_new"], "added to the CISA exploited list")]
    out = heading("The week so far", f"Monday {short(date.fromisoformat(week['start']))} to today")
    out += ('<tr><td style="padding:0 24px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>' + "".join(
        f'<td width="33%" style="{FONT}color:{INK};padding:10px 12px;border:1px solid {LINE};vertical-align:top"><b style="font-size:20px">{v}</b>'
        f'<div style="font-size:12px;color:{SOFT}">{e(l)}</div></td>' for v, l in facts) + "</tr></table></td></tr>")
    if items:
        out += '<tr><td style="padding:10px 24px 0"><table role="presentation" width="100%" cellpadding="0" cellspacing="0">' + "".join(
            f'<tr><td style="{FONT}font-size:13px;line-height:19px;color:{INK};padding:8px 10px;border-bottom:1px solid {LINE};'
            f'border-left:4px solid {PRIORITY[i["priority"]][0]}"><b>{e(i["tool"])}</b> ({i["level"]}): {e(i["title"])}. {e(i["action"])}</td></tr>'
            for i in items) + "</table></td></tr>"
    return out


def email_breaches():
    if not brief.get("breaches"):
        return ""
    cell = f"padding:9px 10px;vertical-align:top;border-bottom:1px solid {LINE}"
    head = f"font-size:12px;font-weight:600;color:#FFFFFF;text-align:left;padding:8px 10px;background:#2B3A5E"
    return heading("Notable breaches") + (
        f'<tr><td class="p" style="padding:0 24px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="{BASE}">'
        f'<tr class="hd"><th width="24%" style="{head}">Organisation</th><th width="46%" style="{head}">What was exposed</th>'
        f'<th width="14%" style="{head}">Status</th><th width="16%" style="{head}">Source</th></tr>'
        + "".join(f'<tr><td class="c" style="{cell}"><b>{e(b["org"])}</b>{"<br>" + chip("Your supplier", "#0B6477") if b.get("supplier") else ""}</td>'
                  f'<td class="c" style="{cell}">{e(b["exposed"])}</td><td class="c" style="{cell}">{b["status"].capitalize()}</td>'
                  f'<td class="c z" style="{cell}">{email_links(b["sources"])}</td></tr>' for b in brief["breaches"]) + "</table></td></tr>")


not_read = [s for s in brief["sources"] if s["status"] != "read"]
coverage = (f"{read_ok} of {len(brief['sources'])} sources read." if not not_read else
            f"{read_ok} of {len(brief['sources'])} sources read. Not fully checked: "
            + "; ".join(f"{s['name']} ({s['status']}{', ' + s['note'] if s.get('note') else ''})" for s in not_read) + ".")
FOOT = "Automated brief. The asset list has no version numbers, so a row means \"check this\". Confirm with the vendor notice before making changes."
report_name = f"security-brief-{brief['date']}.html"
more = f"{brief['more']['count']} more: {brief['more']['note']}" if brief.get("more", {}).get("count") else ""

email = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>@media(max-width:640px){{.hd{{display:none!important}}.c{{display:block!important;width:auto!important;border-bottom:0!important;padding:8px 12px!important}}.z{{border-bottom:2px solid #D9DFEA!important}}.p{{padding-left:10px!important;padding-right:10px!important}}}}</style></head><body style="margin:0;padding:0;background:#E8ECF4">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#E8ECF4" style="background:#E8ECF4"><tr><td align="center" style="padding:16px 8px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#FFFFFF" style="max-width:920px;background:#FFFFFF;border-radius:8px">
<tr><td bgcolor="{state}" style="background:{state};border-radius:8px 8px 0 0;padding:26px 24px;color:#FFFFFF;{FONT}">
<div style="font-size:14px">Daily security brief, {long_date}</div>
<div style="font-size:23px;line-height:30px;font-weight:700;padding-top:6px">{e(brief["headline"])}</div></td></tr>
<tr><td style="padding:16px 20px 0"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>{"".join(tile(counts[p], NAME[p], PRIORITY[p][0]) for p in order)}</tr></table></td></tr>
<tr><td style="{FONT}font-size:13px;line-height:20px;color:{SOFT};padding:14px 24px 0">{e(brief["window"])} {collected["cves_new"]:,} new vulnerabilities checked against {collected["asset_rows"]} assets. The attached report adds the deadline board, charts and a checklist you can tick off.{f' <b style="color:{INK}">{e(brief["notice"])}</b>' if brief.get("notice") else ""}</td></tr>
{heading("What stands out")}<tr><td style="padding:0 24px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:separate;border-spacing:0 4px">{"".join(f'<tr><td bgcolor="#F0F3F9" style="{FONT}font-size:14px;line-height:21px;color:{INK};padding:8px 12px;border-left:4px solid #2B3A5E;background:#F0F3F9">{e(i)}</td></tr>' for i in brief["insights"])}</table></td></tr>
{"".join(email_group(p) for p in order) or heading("Nothing on your list needs action today")}
{f'<tr><td style="{FONT}font-size:13px;color:{SOFT};padding:12px 24px 0">{e(more)}</td></tr>' if more else ""}
{email_week()}{email_breaches()}
{heading("Coverage")}<tr><td style="{FONT}font-size:13px;line-height:20px;color:{INK};padding:0 24px">{e(coverage)}</td></tr>
<tr><td style="{FONT}font-size:12px;line-height:18px;color:{SOFT};padding:20px 24px 26px">{e(FOOT)}</td></tr>
</table></td></tr></table></body></html>"""

text = [f"DAILY SECURITY BRIEF, {long_date}", "", brief["headline"], "", brief["window"],
        ", ".join(f"{NAME[p]}: {counts[p]}" for p in order), ""]
for p in order:
    for f in [f for f in findings if f["priority"] == p]:
        due = deadline(f)
        text += [f"[{NAME[p]}] {f['tool']} ({f['level']}){': ' + f['condition'] if f.get('condition') else ''}", f"  {f['title']}. {f['what']}",
                 "  " + ("; ".join(f"{c['id']} {c['score'] if c.get('score') is not None else 'no score yet'}" for c in f.get("cves", [])) or "No CVE")
                 + f". {EXPLOITED[f['exploited']]}." + (f" CISA deadline {short(due[0])} ({due[1]})." if due else ""),
                 f"  Do: {f['action']}", "  " + " ".join(s["url"] for s in f["sources"]), ""]
text += [more, "", "WHAT STANDS OUT"] + [f"- {i}" for i in brief["insights"]]
text += ["", "THE WEEK SO FAR", f"{week['cves_new']:,} new vulnerabilities, {week['critical_new']} critical, {week['kev_new']} added to the CISA exploited list."]
text += [f"- {i['tool']} ({i['level']}): {i['title']}. {i['action']}" for i in brief.get("week", [])]
text += ["", "NOTABLE BREACHES"] + [f"- {b['org']}: {b['exposed']} ({b['status']}) {b['sources'][0]['url']}" for b in brief.get("breaches", [])]
text += ["", "COVERAGE", coverage, "", FOOT]


# ---------- report ----------
def links(sources):
    return "".join(f'<a href="{e(s["url"])}" target="_blank" rel="noopener">{e(s["name"])}</a>' for s in sources)


def slug(p):
    return p.lower().replace(" ", "-")


def finding_html(f, n):
    due = deadline(f)
    cves = "".join(f'<li><a href="https://nvd.nist.gov/vuln/detail/{c["id"]}" target="_blank" rel="noopener">{c["id"]}</a>'
                   + (f'<span class="meter" style="--v:{c["score"] * 10:.0f}%" aria-hidden="true"></span><b>{c["score"]:.1f}</b>' if c.get("score") is not None else "<em>no score yet</em>")
                   + (f'<small>{e(c["by"])}</small>' if c.get("by") else "") + "</li>" for c in f.get("cves", []))
    ticket = "\n".join(filter(None, [f"[{NAME[f['priority']]}] {f['tool']}: {f['title']}", f["what"], "CVEs: " + ", ".join(c["id"] for c in f["cves"]) if f.get("cves") else "",
                                     f"Action: {f['action']}", f"CISA deadline: {due[0].isoformat()}" if due else "", *[s["url"] for s in f["sources"]]]))
    key = hashlib.sha256((f["tool"] + f["title"]).encode()).hexdigest()[:10]
    return f"""<article class="find {slug(f['priority'])}" data-p="{slug(f['priority'])}" id="f{n}">
<div class="who"><h4>{e(f['tool'])}</h4><p><span class="lvl">{f['level']}</span>{f'<span class="tag">{e(f["tag"])}</span>' if f.get('tag') else ''}</p>{f'<p class="cond">{e(f["condition"])}</p>' if f.get('condition') else ''}</div>
<div class="what"><h5>{e(f['title'])}</h5><p>{e(f['what'])}</p>{f'<ul class="cves">{cves}</ul>' if cves else ''}</div>
<div class="do"><p class="flags"><span class="ex {f['exploited'].replace(' ', '-')}">{EXPLOITED[f['exploited']]}{f' ({e(f["exploited_by"])})' if f.get('exploited_by') else ''}</span>{f'<span class="due{" hot" if due[2] else ""}">{due[1]}</span>' if due else ''}</p><p>{e(f['action'])}</p>
<p class="src">{links(f['sources'])}</p><p class="tools"><label><input type="checkbox" data-done="{key}"> Done</label><button type="button" data-copy="{e(ticket)}">Copy as ticket</button></p></div></article>"""


def board_html():
    if not board:
        return ""
    start = max(min(b["added"] for b in board), today - timedelta(days=30))
    end = max(max(b["due"] for b in board), today + timedelta(days=3)) + timedelta(days=1)
    span = (end - start).days
    at = lambda d: max(0, min(100, (d - start).days / span * 100))
    rows = ""
    for b in board:
        late = b["due"] < today
        left = (b["due"] - today).days
        status = f"{-left} days late" if left < -1 else "1 day late" if left == -1 else "Due today" if left == 0 else f"{left} day{'s' * (left != 1)} left"
        tip = f"{b['id']}: listed {short(b['added'])}, deadline {short(b['due'])}, {status.lower()}"
        rows += (f'<div class="lane" tabindex="0" data-tip="{e(tip)}"><div class="lname"><b>{e(b["tool"])}</b><span>{b["id"]}</span></div><div class="track">'
                 f'<i class="allow" style="left:{at(b["added"]):.2f}%;width:{max(at(min(b["due"], today) if late else b["due"]) - at(b["added"]), .8):.2f}%"></i>'
                 + (f'<i class="late{" cut" if b["due"] < start else ""}" style="left:{at(b["due"]):.2f}%;width:{at(today) - at(b["due"]):.2f}%"></i>' if late else "")
                 + f'<i class="now" style="left:{at(today):.2f}%"></i></div><div class="lstat{" hot" if left <= 0 else ""}">{status}</div></div>')
    ticks = "".join(f'<span style="left:{at(d):.2f}%">{short(d)}</span>' for d in
                    (start + timedelta(days=i) for i in range(0, span, max(span // 4, 1))) if abs((d - today).days) > span / 9)
    rows += f'<div class="lane axis"><div class="lname"></div><div class="track">{ticks}<span class="tnow" style="left:{at(today):.2f}%">Today</span></div><div class="lstat"></div></div>'
    head = (f"{len(overdue)} of {len(board)} CISA deadlines have already passed" if overdue else "No CISA deadline has passed yet")
    table = "".join(f"<tr><td>{e(b['tool'])}</td><td>{b['id']}</td><td>{short(b['added'])}</td><td>{short(b['due'])}</td></tr>" for b in board)
    return f"""<section><h2>{head}</h2><p class="lead">Flaws on this list are being exploited, and CISA has set a fix date for each. The dates bind only US federal agencies, but they show how urgent each flaw is. If you have already patched, tick it off below.</p>
<div class="board"><p class="key"><span><i class="k1"></i>Time CISA allowed</span><span><i class="k2"></i>Past the deadline</span></p>{rows}</div>
<details><summary>Show as a table</summary><div class="scroll"><table><thead><tr><th>Tool</th><th>CVE</th><th>Listed</th><th>Deadline</th></tr></thead><tbody>{table}</tbody></table></div></details></section>"""


def bars(rows, unit):
    peak = max([v for _, v, _ in rows] or [1]) or 1
    return "".join(f'<div class="bar" tabindex="0" data-tip="{e(tip)}"><span>{e(label)}</span><div><i style="width:{v / peak * 100:.1f}%"></i></div><b>{v:,}</b></div>'
                   for label, v, tip in rows)


def week_html():
    days = [(f"{date.fromisoformat(d['date']):%a} {short(date.fromisoformat(d['date']))}{' so far' if d['date'] == brief['date'] else ''}", d["new"],
             f"{d['new']:,} new, {d['critical']} critical, {d['matches']} on your list") for d in week["days"]]
    areas = {}
    for f in findings:
        areas.setdefault(f["area"], []).append(f)
    by_area = [(a, len(v), f"{len(v)} finding{'s' * (len(v) != 1)}, {sum(x['priority'] == 'ACT NOW' for x in v)} to act on now")
               for a, v in sorted(areas.items(), key=lambda kv: -len(kv[1]))]
    if len(by_area) > 6:
        rest = by_area[5:]
        by_area = by_area[:5] + [("Other", sum(v for _, v, _ in rest), ", ".join(a for a, _, _ in rest))]
    urgent = [f for f in findings if f["priority"] in ("ACT NOW", "ASK SUPPLIER")]
    seen = {c["id"] for f in urgent for c in f.get("cves", [])}
    rows = [(f, "today") for f in urgent] + [(i, i.get("first_reported", "")) for i in brief.get("week", [])
                                             if not i.get("cves") or not {c["id"] for c in i["cves"]} <= seen]
    body = "".join(f'<tr class="{slug(i["priority"])}"><td><b>{e(i["tool"])}</b> <span class="lvl">{i["level"]}</span></td><td>{e(i["title"])}</td>'
                   f'<td>{NAME[i["priority"]]}</td><td>{e(since if since == "today" or not since else short(date.fromisoformat(since)))}</td></tr>' for i, since in rows)
    return f"""<section><h2>Critical this week</h2><p class="lead">Everything urgent from Monday {short(date.fromisoformat(week['start']))} to today, including items from earlier briefs that are still open.</p>
{f'<div class="scroll"><table class="wk"><thead><tr><th>Your tool</th><th>Finding</th><th>Priority</th><th>Reported</th></tr></thead><tbody>{body}</tbody></table></div>' if rows else '<p>Nothing critical so far this week.</p>'}
<div class="two"><div><h3>New vulnerabilities per day</h3><p>{week['cves_new']:,} this week, {week['critical_new']} of them critical. CISA added {week['kev_new']} to its exploited list, {len(week['kev_matches'])} matching your assets.</p>{bars(days, 'new')}</div>
<div><h3>Where today's findings are</h3><p>Grouped by the vendor or area they affect.</p>{bars(by_area, 'findings')}</div></div></section>"""


CSS = """
:root{--bg:#EDF1F8;--card:#fff;--ink:#1A2338;--soft:#55607A;--line:#D5DCE9;--hush:#F5F7FB;--link:#1D4FA8;--bar:#3A5BB8;--allow:#A9B8DB;--late:#C62B36;--state:%STATE%;
--act-now:#B3202A;--ask-supplier:#0B6477;--this-week:#8F5400;--plan:#465373;--on:#fff;
--act-now-t:#FBE9EA;--ask-supplier-t:#E3F1F4;--this-week-t:#FCF0DC;--plan-t:#ECEFF6;--t:#E3F1F4;
--head:Bahnschrift,"DIN Alternate","Roboto Condensed","Segoe UI",system-ui,sans-serif;--body:"Segoe UI",system-ui,-apple-system,Roboto,Helvetica,Arial,sans-serif}
[data-theme=dark]{--bg:#121826;--card:#1A2234;--ink:#E9EDF7;--soft:#A7B1C9;--line:#303B54;--hush:#202A40;--link:#9DBBFF;--bar:#7F9DF0;--allow:#55658F;--late:#F0626B;
--act-now:#FF9A9A;--ask-supplier:#74CFDF;--this-week:#F2BC66;--plan:#B4C0DE;--on:#121826;--act-now-t:#3A2230;--ask-supplier-t:#17333F;--this-week-t:#383022;--plan-t:#28324A;--t:#17333F;color-scheme:dark}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%;scroll-behavior:smooth}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 var(--body)}
a{color:var(--link);text-underline-offset:3px}h1,h2,h3,h4,h5,p,ul{margin:0}:focus-visible{outline:3px solid var(--link);outline-offset:2px;border-radius:3px}
.wrap{max-width:1160px;margin:0 auto;padding:0 28px}
header{background:var(--state);color:#fff;padding:34px 0 0}header p{max-width:70ch}
h1{font:600 clamp(30px,5vw,54px)/1.08 var(--head);letter-spacing:-.01em;max-width:21ch;margin:10px 0 18px;text-wrap:balance}
.when{font-size:17px;padding-right:80px}
.tally{display:grid;grid-template-columns:repeat(4,1fr);gap:2px;margin-top:30px}
.tally button{all:unset;box-sizing:border-box;cursor:pointer;background:rgba(0,0,0,.2);padding:14px 18px 16px;display:grid;gap:2px;border-top:4px solid transparent}
.tally button:hover{background:rgba(0,0,0,.3)}.tally button[aria-pressed=true]{background:var(--bg);color:var(--ink);border-top-color:var(--c)}.tally button:focus-visible{outline:3px solid #fff;outline-offset:-4px}
.tally b{font:600 40px/1 var(--head)}.tally span{font-size:15px}
#theme{position:fixed;z-index:9;top:16px;right:18px;width:60px;height:32px;padding:0;border:0;border-radius:16px;background:#fff;box-shadow:0 0 0 1px rgba(26,35,56,.25);cursor:pointer}
#theme i{position:absolute;top:4px;left:4px;width:24px;height:24px;border-radius:50%;background:#B3202A;color:#fff;display:grid;place-items:center;transition:transform .2s}
#theme svg{width:15px;height:15px}#theme .moon{display:none}[data-theme=dark] #theme{background:#0C1120;box-shadow:0 0 0 1px #55658F}[data-theme=dark] #theme i{transform:translateX(28px);background:#F2BC66;color:#121826}[data-theme=dark] #theme .sun{display:none}[data-theme=dark] #theme .moon{display:block}
section{padding:46px 0 0}h2{font:600 30px/1.15 var(--head);letter-spacing:-.005em}h3{font:600 20px/1.25 var(--head)}.lead{color:var(--soft);max-width:72ch;margin:6px 0 20px}
.stand{list-style:none;padding:0;margin:18px 0 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:22px 34px}.stand li{border-top:3px solid var(--ink);padding-top:12px;font-size:17px;line-height:1.5}
.group{margin-top:26px}.group>h3{display:flex;flex-wrap:wrap;gap:4px 14px;align-items:baseline;background:var(--c);color:var(--on);padding:10px 18px}.group>h3 small{font:400 14.5px/1.4 var(--body)}
.find{display:grid;grid-template-columns:200px minmax(0,1fr) minmax(0,1fr);gap:26px;background:var(--card);padding:20px 18px;border-bottom:1px solid var(--line);border-left:5px solid var(--c)}
.act-now{--c:var(--act-now);--t:var(--act-now-t)}.ask-supplier{--c:var(--ask-supplier);--t:var(--ask-supplier-t)}.this-week{--c:var(--this-week);--t:var(--this-week-t)}.plan{--c:var(--plan);--t:var(--plan-t)}
.find h4{font:600 18px/1.25 var(--head)}.find h5{font:600 16.5px/1.35 var(--body);margin-bottom:5px}.who p{margin-top:7px}.cond{color:var(--soft);font-size:14px;line-height:1.4}
.lvl,.tag,.ex,.due{display:inline-block;font-size:13px;line-height:20px;font-weight:600;padding:1px 8px;border-radius:4px;margin:0 6px 4px 0}.lvl{background:var(--c,var(--plan));color:var(--on)}.tag{background:var(--t);color:var(--ink)}
.ex{background:var(--hush);box-shadow:inset 0 0 0 1px var(--line)}.ex.yes,.ex.reported{background:var(--act-now);color:var(--on);box-shadow:none}.due{box-shadow:inset 0 0 0 1px var(--soft)}.due.hot{box-shadow:inset 0 0 0 1.5px var(--act-now);color:var(--act-now)}
.cves{list-style:none;padding:0;margin-top:12px;display:grid;gap:4px;font-size:14.5px}.cves li{display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px}.cves small,.cves em{color:var(--soft);font-style:normal;font-size:13px}
.meter{width:74px;height:8px;border-radius:4px;background:linear-gradient(var(--late),var(--late)) 0/var(--v) 100% no-repeat,var(--line)}
.do .src{margin-top:10px;display:flex;flex-wrap:wrap;gap:4px 16px;font-size:14.5px}.tools{margin-top:12px;display:flex;gap:16px;align-items:center;font-size:14.5px}.tools label{display:flex;gap:7px;align-items:center;cursor:pointer;min-height:32px}.tools input{width:18px;height:18px;accent-color:#1B6B45}
.tools button{font:inherit;color:inherit;background:var(--hush);border:1px solid var(--line);border-radius:5px;padding:4px 11px;cursor:pointer;min-height:32px}.tools button:hover{border-color:var(--soft)}
.find.done{background:var(--hush)}.find.done .what,.find.done .who,.find.done .do>p:not(.tools){opacity:.5}[hidden]{display:none!important}
.board{background:var(--card);padding:18px 20px 12px;border:1px solid var(--line)}.key{display:flex;flex-wrap:wrap;gap:6px 22px;font-size:14px;color:var(--soft);margin-bottom:8px}.key i{display:inline-block;width:22px;height:10px;border-radius:3px;margin-right:7px}.k1{background:var(--allow)}.k2{background:var(--late)}
.lane{display:grid;grid-template-columns:230px minmax(0,1fr) 122px;gap:16px;align-items:center;padding:7px 0;border-top:1px solid var(--line)}.lname{line-height:1.3;font-size:15px}.lname b{display:block;font-weight:600}.lname span{color:var(--soft);font-size:13px}
.track{position:relative;height:26px}.track i{position:absolute;top:5px;height:16px}.allow{background:var(--allow);border-radius:4px 0 0 4px}.late{background:var(--late);border-radius:0 4px 4px 0;margin-left:2px}.now{width:0;top:-8px!important;height:42px!important;border-left:1.5px dashed var(--soft)}
.lstat{font-size:14.5px;font-weight:600;text-align:right}.lstat.hot{color:var(--act-now)}.axis{border-top-color:var(--soft)}.axis .track{height:20px}.axis span{position:absolute;transform:translateX(-50%);font-size:13px;color:var(--soft);white-space:nowrap}.axis span:first-child{transform:none}.axis .tnow{color:var(--ink);font-weight:600}
details{margin-top:12px}summary{cursor:pointer;color:var(--link);width:max-content}.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;background:var(--card);margin-top:10px;font-size:15px}th{background:#2B3A5E;color:#fff;text-align:left;font-weight:600;padding:10px 14px}td{padding:11px 14px;border-bottom:1px solid var(--line);vertical-align:top}.wk th:first-child{border-left:5px solid #2B3A5E}.wk tbody td:first-child{border-left:5px solid var(--c)}
.two{display:grid;grid-template-columns:1fr 1fr;gap:40px;margin-top:34px}.two p{color:var(--soft);font-size:15px;margin:4px 0 14px}.bar{display:grid;grid-template-columns:136px minmax(0,1fr) 52px;gap:12px;align-items:center;padding:5px 0;font-size:15px}.bar div{height:18px;border-left:1px solid var(--soft)}.bar i{display:block;height:100%;background:var(--bar);border-radius:0 4px 4px 0;min-width:2px}.bar b{font-variant-numeric:tabular-nums;font-weight:600}
.health{list-style:none;padding:0;margin-top:14px;columns:3 240px;column-gap:34px;font-size:15px}.health li{break-inside:avoid;padding:6px 0;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;gap:12px}.health span{color:var(--soft);text-align:right}.health .bad span{color:var(--act-now);font-weight:600}
footer{margin-top:56px;padding:22px 0 50px;border-top:1px solid var(--line);color:var(--soft);font-size:14.5px}footer p{max-width:85ch;margin-bottom:8px}
#tip{position:fixed;z-index:20;pointer-events:none;background:var(--ink);color:var(--bg);font-size:14px;line-height:1.4;padding:7px 11px;border-radius:5px;max-width:280px}#say{position:absolute;left:-9999px}
@media(max-width:860px){.wrap{padding:0 16px}.find{grid-template-columns:1fr;gap:12px;padding:18px 14px}.two{grid-template-columns:1fr;gap:30px}.lane{grid-template-columns:minmax(0,1fr) auto;gap:2px 12px}.track{grid-column:1/-1;grid-row:2}.axis .lname,.axis .lstat{display:none}.tally{grid-template-columns:1fr 1fr}.bar{grid-template-columns:104px minmax(0,1fr) 46px}}
@media(prefers-reduced-motion:reduce){*{transition:none!important;scroll-behavior:auto!important}}
@media print{#theme,.tools{display:none}header,.group>h3,th,.lvl,.ex,.track i{-webkit-print-color-adjust:exact;print-color-adjust:exact}.find{break-inside:avoid}body{background:#fff}}
"""

JS = """
(function(){var r=document.documentElement,b=document.getElementById('theme');function get(k){try{return localStorage.getItem(k)}catch(e){return null}}function set(k,v){try{localStorage.setItem(k,v)}catch(e){}}
function paint(){var d=r.dataset.theme==='dark';b.setAttribute('aria-pressed',d);b.setAttribute('aria-label',d?'Switch to light mode':'Switch to dark mode')}paint();
b.onclick=function(){r.dataset.theme=r.dataset.theme==='dark'?'light':'dark';set('brief-theme',r.dataset.theme);paint()};
var f=null,t=[].slice.call(document.querySelectorAll('.tally button'));t.forEach(function(x){x.onclick=function(){f=f===x.dataset.f?null:x.dataset.f;t.forEach(function(y){y.setAttribute('aria-pressed',y.dataset.f===f)});
document.querySelectorAll('.group').forEach(function(g){g.hidden=!!f&&g.dataset.g!==f});if(f)document.getElementById('findings').scrollIntoView()}});
document.querySelectorAll('[data-done]').forEach(function(c){var k='brief-done-'+c.dataset.done,a=c.closest('.find');function s(){a.classList.toggle('done',c.checked)}c.checked=get(k)==='1';s();c.onchange=function(){set(k,c.checked?'1':'0');s()}});
document.querySelectorAll('[data-copy]').forEach(function(c){c.onclick=function(){var v=c.dataset.copy,ok=function(){c.textContent='Copied';document.getElementById('say').textContent='Copied';setTimeout(function(){c.textContent='Copy as ticket'},1600)};
function old(){var a=document.createElement('textarea');a.value=v;document.body.appendChild(a);a.select();try{document.execCommand('copy');ok()}catch(e){}a.remove()}
if(navigator.clipboard&&window.isSecureContext)navigator.clipboard.writeText(v).then(ok,old);else old()}});
var tip=document.getElementById('tip');function show(el,x,y){tip.textContent=el.dataset.tip;tip.hidden=false;var w=tip.offsetWidth;tip.style.left=Math.max(8,Math.min(innerWidth-w-8,x-w/2))+'px';tip.style.top=(y>70?y-tip.offsetHeight-12:y+18)+'px'}
document.querySelectorAll('[data-tip]').forEach(function(el){el.onmousemove=function(ev){show(el,ev.clientX,ev.clientY)};el.onmouseleave=el.onblur=function(){tip.hidden=true};el.onfocus=function(){var q=el.getBoundingClientRect();show(el,q.left+q.width/2,q.top)}})})();
"""

groups = "".join(f'<div class="group {slug(p)}" data-g="{slug(p)}"><h3>{NAME[p]}: {counts[p]} <small>{e(PRIORITY[p][3])}</small></h3>'
                 + "".join(finding_html(f, i) for i, f in enumerate(findings) if f["priority"] == p) + "</div>" for p in order if counts[p])
tally = "".join(f'<button type="button" class="{slug(p)}" data-f="{slug(p)}" aria-pressed="false"{"" if counts[p] else " disabled"}><b>{counts[p]}</b><span>{NAME[p]}</span></button>' for p in order)
breaches = "".join(f'<tr><td><b>{e(b["org"])}</b>{" <span class=tag>Your supplier</span>" if b.get("supplier") else ""}</td><td>{e(b["exposed"])}</td><td>{b["status"].capitalize()}</td><td>{links(b["sources"])}</td></tr>' for b in brief.get("breaches", []))
health = "".join(f'<li{"" if s["status"] == "read" else " class=bad"}>{e(s["name"])}<span>{s["status"].capitalize()}{": " + e(s["note"]) if s.get("note") else ""}</span></li>' for s in brief["sources"])
data = json.dumps({"date": brief["date"], "findings": findings, "week": brief.get("week", []), "breaches": [b["org"] for b in brief.get("breaches", [])]}, ensure_ascii=False).replace("</", "<\\/")

report = f"""<!DOCTYPE html>
<!-- Syed Ishaq B. | ishaqzafar.com -->
<html lang="en" data-theme="light"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>Security brief, {long_date}</title>
<script>try{{var t=localStorage.getItem('brief-theme');if(t==='dark'||t==='light')document.documentElement.dataset.theme=t;else if(matchMedia('(prefers-color-scheme:dark)').matches)document.documentElement.dataset.theme='dark'}}catch(e){{}}</script>
<style>{CSS.replace("%STATE%", state)}</style></head><body>
<button id="theme" type="button"><i><svg class="sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><circle cx="12" cy="12" r="4.2"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/></svg><svg class="moon" viewBox="0 0 24 24" fill="currentColor"><path d="M20 14.6A8.5 8.5 0 0 1 9.4 4 8.5 8.5 0 1 0 20 14.6z"/></svg></i></button>
<header><div class="wrap"><p class="when">Security brief, {long_date}</p><h1>{e(brief["headline"])}</h1><p>{e(brief["window"])} {collected["cves_new"]:,} new vulnerabilities checked against {collected["asset_rows"]} assets.</p>
<div class="tally" role="group" aria-label="Filter findings by priority">{tally}</div></div></header>
<main class="wrap">{f'<p class="lead" style="margin:22px 0 0"><b>{e(brief["notice"])}</b></p>' if brief.get("notice") else ""}
<section><h2>What stands out</h2><ul class="stand">{"".join(f"<li>{e(i)}</li>" for i in brief["insights"])}</ul></section>
{board_html()}
<section id="findings"><h2>Findings for your tools</h2><p class="lead">Tick items off as you go. Your ticks stay in this browser.</p>{groups or "<p>No matches today.</p>"}{f'<p class="lead" style="margin-top:14px">{e(more)}</p>' if more else ""}</section>
{week_html()}
{f'<section><h2>Notable breaches</h2><div class="scroll"><table><thead><tr><th>Organisation</th><th>What was exposed</th><th>Status</th><th>Source</th></tr></thead><tbody>{breaches}</tbody></table></div></section>' if breaches else ""}
<!-- sig:U3llZCBJc2hhcSBCLiB8IGlzaGFxemFmYXIuY29t -->
<section><h2>{read_ok} of {len(brief["sources"])} sources read</h2><p class="lead">An older copy or a failed source can hide news, so it is listed here and never counted as "nothing new".</p><ul class="health">{health}</ul></section>
</main><footer><div class="wrap"><p>How priorities work: act now means exploited and rated P0 or P1, or a P0 tool with a critical flaw that needs no login. This week covers exploited flaws in lower-rated tools and other high-severity flaws in P0 or P1 tools. Everything else is planned.</p><p>{e(FOOT)}</p></div></footer>
<div id="tip" hidden></div><div id="say" role="status"></div>
<script type="application/json" id="brief-data">{data}</script><script>{JS}</script></body></html>"""

for name, content in (("email.html", email), ("email.txt", "\n".join(text)), (report_name, report)):
    with open(name, "w", encoding="utf-8") as handle:
        handle.write(content)
    raw = content.encode()
    print(f"{name}: {len(raw):,} bytes, sha256:{hashlib.sha256(raw).hexdigest()}:{os.path.abspath(name)}")
print("Subject: Daily security brief, " + f"{today.day:02d} {today:%b %Y}: " + (
    f"{counts['ACT NOW']} act now, {counts['THIS WEEK']} this week" if findings else "no matches"))
total = len(email.encode()) + len("\n".join(text).encode())
if total > 60_000:
    sys.exit(f"The email and its text version are {total:,} bytes together. The limit is 60,000. "
             "Move the lowest-ranked findings to 'more', then run this again.")
