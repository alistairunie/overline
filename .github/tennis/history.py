"""Overline's tennis history for the Teams tab: hist/atp.json and hist/wta.json (8.6.27).

  history.py full   RESULTS.jsonl DIR     from results already pulled (pull.py)
  history.py update DIR                   the site's job: the matches finished since, from ESPN's scoreboards

Each file has every current player's last 20 or more singles matches, with his wins and losses this season:

  {"v": 1, "lg", "to": the last match's time, "year": the season the wins and losses are for,
   "events": [[name, surface, ESPN's id, place]],
   "players": {id: [name, country, won, lost, [hard won, hard lost, clay won, clay lost, grass won, grass lost], titles]},
   "games": [[id, time, event, round, winner, loser, sets as the winner had them, 1 if the loser retired, 2 for a walkover]]}

The results are ESPN's own scoreboards, read with the app's own user agent. A match belongs to the season its tournament
does: the ones between Christmas and New Year are the new season's."""
import json, os, re, sys, time
from datetime import date, datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ratings import both, get, surface, whose

KEEP = 22        # matches kept for each player
ROUND = {"Round 1": "R1", "Round 2": "R2", "Round 3": "R3", "Round 4": "R4", "Quarterfinal": "QF", "Semifinal": "SF", "Final": "Final", "Group Stage": "Group",
         "Qualifying 1st Round": "Q1", "Qualifying 2nd Round": "Q2", "Qualifying Final": "Q3", "Qualifying 3rd Round": "Q3"}


def season(d):
    return (date.fromisoformat(d[:10]) + timedelta(days=8)).year


def event_name(n):
    n = re.sub(r"\s+(presented|powered|delivered) by .*$", "", n or "", flags=re.I)
    return re.sub(r"\s+", " ", n).strip()


def rows_of(board, women=()):
    """a scoreboard's finished singles matches: (tour, id, time, event, event id, place, round, winner, loser, sets, how), a player being (id, name, country)"""
    out = []
    for e in board.get("events", []):
        for g in e.get("groupings", []):
            slug = (g.get("grouping") or {}).get("slug", "")
            for c in g.get("competitions", []):
                tour = whose(slug, c, women)
                if not tour: continue
                st = ((c.get("status") or {}).get("type") or {}).get("name")
                P = []
                for x in c.get("competitors", []):
                    a = x.get("athlete") or {}
                    f = re.search(r"/countries/\d+/([a-z]+)\.", ((a.get("flag") or {}).get("href") or "")) if isinstance(a.get("flag"), dict) else None
                    P.append((str(x.get("id") or ""), a.get("displayName") or "", f.group(1).upper() if f else "", bool(x.get("winner")), [(int(s.get("value") or 0), s.get("tiebreak")) for s in x.get("linescores", [])]))
                place = (c.get("venue") or {}).get("fullName") or (e.get("venue") or {}).get("displayName") or ""
                r = row(tour, str(c.get("id")), (c.get("date") or "")[:16], e.get("name"), str(e.get("id")), place, (c.get("round") or {}).get("displayName") or "", st, P)
                if r: out.append(r)
    return out


def row(tour, mid, when, event, eid, place, rnd, st, P):
    if st not in ("STATUS_FINAL", "STATUS_RETIRED", "STATUS_WALKOVER") or len(P) != 2 or P[0][3] == P[1][3]: return None
    if not P[0][0].isdigit() or not P[1][0].isdigit(): return None
    w, x = (P[0], P[1]) if P[0][3] else (P[1], P[0])
    sets = []
    for a, b in zip(w[4], x[4]):
        low = min([t for t in (a[1], b[1]) if t is not None], default=None)
        sets.append("%d-%d%s" % (a[0], b[0], "(%s)" % low if low is not None else ""))
    return (tour, mid, when, event_name(event), eid, place, ROUND.get(rnd, rnd), w[:3], x[:3], " ".join(sets), 2 if st == "STATUS_WALKOVER" else 1 if st == "STATUS_RETIRED" else 0)


def add(doc, r):
    """one match into a tour's file; false if it's there already"""
    tour, mid, when, event, eid, place, rnd, w, x, sets, how = r
    if mid in doc["_ids"]: return False
    doc["_ids"].add(mid)
    y = season(when)
    if y > doc["year"]:
        doc["year"] = y
        for p in doc["players"].values(): p[2] = p[3] = p[5] = 0; p[4] = [0] * 6
    key = (eid, event)
    if key not in doc["_ev"]:
        doc["_ev"][key] = len(doc["events"]); doc["events"].append([event, surface(place, int(when[5:7]), int(when[:4])), eid, place])
    s = {"hard": 0, "clay": 2, "grass": 4}[doc["events"][doc["_ev"][key]][1]]
    for p, won in ((w, 1), (x, 0)):
        q = doc["players"].setdefault(p[0], [p[1], p[2], 0, 0, [0] * 6, 0])
        if p[1]: q[0] = p[1]
        if p[2]: q[1] = p[2]
        # a walkover isn't a match won or lost
        if y == doc["year"] and how != 2:
            q[2 if won else 3] += 1; q[4][s + (0 if won else 1)] += 1
        if y == doc["year"] and won and rnd == "Final": q[5] += 1
    doc["games"].append([mid, when, doc["_ev"][key], rnd, w[0], x[0], sets, how])
    doc["to"] = max(doc["to"], when)
    return True


def opened(doc):
    doc["_ids"] = {g[0] for g in doc["games"]}; doc["_ev"] = {(e[2], e[0]): i for i, e in enumerate(doc["events"])}
    return doc


def fresh(tour):
    return opened({"v": 1, "lg": tour, "to": "", "year": 0, "events": [], "players": {}, "games": []})


def write(doc, path, ranked):
    """The current players' last matches: the ranked ones, and anyone with ten matches this season or last."""
    games = sorted(doc["games"], key=lambda g: (g[1], g[0]), reverse=True)
    since = (date.fromisoformat(doc["to"][:10]) - timedelta(days=400)).isoformat()
    n = {}
    for g in games:
        if g[1][:10] >= since and g[3][0] != "Q":
            for p in (g[4], g[5]): n[p] = n.get(p, 0) + 1
    who = {p for p, k in n.items() if k >= 10} | set(ranked)
    had, keep = {}, []
    for g in games:
        if any(p in who and had.get(p, 0) < KEEP for p in (g[4], g[5])):
            keep.append(g)
            for p in (g[4], g[5]): had[p] = had.get(p, 0) + 1
    used = sorted({g[2] for g in keep}); at = {e: i for i, e in enumerate(used)}
    seen = {p for g in keep for p in (g[4], g[5])} | who
    out = {"v": 1, "lg": doc["lg"], "to": doc["to"], "year": doc["year"], "events": [doc["events"][e] for e in used], "players": {p: v for p, v in doc["players"].items() if p in seen},
           "games": [[g[0], g[1], at[g[2]]] + g[3:] for g in keep]}
    # a match the job has counted but that nobody's last 20 needs any more mustn't be counted again
    out["seen"] = sorted(i for i in doc["_ids"] | set(doc.get("seen", [])) if i not in {g[0] for g in keep} and doc.get("_when", {}).get(i, "9") >= (date.fromisoformat(doc["to"][:10]) - timedelta(days=12)).isoformat())
    if len(who) < 150 or len(keep) < 1000: raise SystemExit("%s doesn't look right: %d players, %d matches" % (doc["lg"], len(who), len(keep)))
    json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("%s: %d current players, %d matches to %s, %d KB" % (path, len(who), len(keep), out["to"], os.path.getsize(path) // 1000))


def ranked(tour):
    d = json.loads(get("https://site.api.espn.com/apis/site/v2/sports/tennis/%s/rankings" % tour)); ids = [str((x.get("athlete") or {}).get("id")) for x in (d.get("rankings") or [{}])[0].get("ranks", [])]
    if ids: return ids
    # (the page went blank on 1 January 2027, waiting for the new season's first: last season's last are under their own week, the players by number)
    try:
        weeks = json.loads(get("https://sports.core.api.espn.com/v2/sports/tennis/leagues/%s/rankings?lang=en&region=us" % tour)).get("items") or [{}]
        return re.findall(r"/athletes/(\d+)", get(weeks[0]["$ref"].replace("http://", "https://")))
    except Exception as e: print("no rankings for", tour, str(e)[:100]); return []


def full(src, out):
    os.makedirs(out, exist_ok=True)
    docs = {t: fresh(t) for t in ("atp", "wta")}
    ms = [json.loads(l) for l in open(src, encoding="utf-8")]
    ms.sort(key=lambda m: (m["d"], m["id"]))
    for m in ms:
        if m["d"] < (datetime.now(timezone.utc) - timedelta(days=1100)).isoformat(): continue
        cc = re.findall(r"^(?:\(\w+\) )?(.*?) \(([A-Z]{3})\) (?:bt|bye|w/o)? ?(?:\(\w+\) )?(.*?) \(([A-Z]{3})\)", m.get("note") or "")
        code = {cc[0][0]: cc[0][1], cc[0][2]: cc[0][3]} if cc else {}
        P = [(p[0], p[1], code.get(p[1], ""), p[3], p[4]) for p in m["p"]]
        r = row(m["t"], m["id"], m["d"], m["e"], m["ev"], m["v"] or "", m["r"] or "", m["st"], P)
        if r: add(docs[m["t"]], r)
    for t, d in docs.items():
        d["_when"] = {g[0]: g[1] for g in d["games"]}
        write(d, os.path.join(out, t + ".json"), ranked(t))


def update(folder):
    women = set(json.load(open(os.path.join(folder, "wta.json"), encoding="utf-8"))["players"]); had = {}
    for t in ("atp", "wta"):
        path = os.path.join(folder, t + ".json")
        d = opened(json.load(open(path, encoding="utf-8"))); d["_ids"] |= set(d.get("seen", []))
        since, today = date.fromisoformat(d["to"][:10]), datetime.now(timezone.utc).date()
        day, days, found = since - timedelta(days=2), [], {}
        while day < today: days.append(day); day += timedelta(days=6)
        for x in days + [today]:
            if x not in had: had[x] = [r for b in both(x) for r in rows_of(b, women)]; time.sleep(0.5)
            for r in had[x]:
                if r[0] == t and r[2][:10] >= (since - timedelta(days=3)).isoformat(): found[r[1]] = r
        new = sum(add(d, r) for r in sorted(found.values(), key=lambda r: (r[2], r[1])))
        d["_when"] = {g[0]: g[1] for g in d["games"]}; d["_when"].update({i: r[2] for i, r in found.items()})
        print(t, new, "new results")
        if new: write(d, path, ranked(t))


if __name__ == "__main__":
    {"full": lambda: full(sys.argv[2], sys.argv[3]), "update": lambda: update(sys.argv[2])}[sys.argv[1]]()
