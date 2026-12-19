"""ESPN's BBL squads for the games of the next ten days (and the XIs of any played in the last two), as cricinfo ids."""
import json, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
UA = "LivePropTracker/4.2.1 (personal use)"
def get(u):
    req = urllib.request.Request(u, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r: return json.loads(r.read().decode("utf-8"))
base = "https://site.api.espn.com/apis/site/v2/sports/cricket/8044/"
now = datetime.now(timezone.utc)
ids, games = set(), []
for k in range(-2, 11):
    d = (now + timedelta(days=k)).strftime("%Y%m%d")
    try: sb = get(base + "scoreboard?dates=" + d)
    except Exception as e: print("scoreboard", d, e, file=sys.stderr); continue
    for e in sb.get("events", []):
        games.append((e["id"], e["date"], e["name"]))
    time.sleep(0.3)
for gid, dt, nm in games:
    try: s = get(base + "summary?event=" + gid)
    except Exception as e: print("summary", gid, e, file=sys.stderr); continue
    n0 = len(ids)
    for sq in s.get("squads") or []:
        for a in sq.get("athletes") or []: ids.add(str(a["id"]))
    for r in s.get("rosters") or []:
        for p in r.get("roster") or []:
            a = p.get("athlete") or {}
            if a.get("id"): ids.add(str(a["id"]))
    print(gid, dt[:10], nm, "+%d" % (len(ids) - n0), file=sys.stderr)
    time.sleep(0.3)
json.dump(sorted(ids), open(sys.argv[1], "w"))
print(len(games), "games,", len(ids), "players")
