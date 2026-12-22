"""Builds the site's history files for the Teams tab and the NBL's squads: hist/nbl.json and hist/nrl.json (8.6.26).

    python3 tools/data/espn_fetch.py nbl 20250917 20260406 --types 2,3,5     (once a season: last season's box scores)
    python3 tools/data/espn_fetch.py nbl 20260915 <today> --types 2,3,5      (this season's; only new games are fetched)
    python3 tools/data/hist_seed.py OUT_DIR [--data /home/claude/bt] [--nrl DIR]
    python3 tools/data/hist_seed.py OUT_DIR --update     (the site's job: only the games since the files in OUT_DIR, from ESPN)

ESPN has no NBL squads worth using (its rosters mix in years of old players), no NBL season averages and no team schedules
for the NRL. Its box scores have all of it, so the app gets them in one small file each:

nbl.json  {"v": 1, "lg", "to": the last day in it, "cols": what each number is, "teams": {id: [abbr, name, short]},
           "names": {player: [name, short, position, number]},
           "games": [[id, date, season, home, away, home score, away score, extra time, rows]]}, a row being
          [player, 1 at home, 1 started, then the cols] or [player, home, 0] for a man who dressed and didn't get on.
          This season's games are whole; last season's have only the players who've dressed this season (for a player's last
          20 games and his averages a year ago).
nbl-squads.json  {"v": 1, "to", "squads": {team: [[player, name, short name, position, number]]}}: who's at each club, for
          matching a bookie's names (the lines server reads this one, so it's small).
nrl.json  the same as nbl.json with no rows, and the round in place of extra time: two seasons of results.

The app adds the games after "to" itself: the NBL's from its matchup games (Dvp, 84 days), the NRL's from ESPN's scoreboards.
The files are built whole for a release (release.sh HIST=1), and the job in the public repository (docs/site-github-job:
workflows/history.yml and history/history.py, a copy of this file) adds each day's games to them, so the squads stay right
between releases.
"""
import argparse, datetime, gzip, glob, json, os, re, sys, time, urllib.error, urllib.request

UA = "LivePropTracker/4.2.1 (personal use)"
COLS = ["MIN", "PTS", "REB", "AST", "STL", "BLK", "3PM", "3PA", "FGM", "FGA", "FTM", "FTA", "TO", "PF"]
# the codes people know the clubs by: ESPN's own have three NEWs and two CANs
NRL = {"289195": "BRI", "289197": "CBY", "289202": "NQL", "289346": "DOL", "289209": "SGI", "289194": "PAR", "289207": "NEW", "289199": "PEN", "289205": "SOU",
       "289198": "CBR", "289204": "SYD", "289196": "MAN", "289203": "CRO", "289208": "MEL", "289206": "GLD", "289201": "WAR", "289200": "WST", "289317": "NSW", "289318": "QLD"}
# positions for the men ESPN has as "NA" (its box scores and rosters both); anyone with enough games is placed by what he does
# anyway (Dvp.bbPos), so this is mostly for the ones who hardly play
POS = {"Kouat Noi": "F", "Jason Spurgin": "C", "Nick Rakocevic": "C", "David Johnson": "G", "Harry Wessels": "C", "Will Johnston": "G", "D'Shawn Schwartz": "F", "Skylar Mays": "G",
       "Preston Le Gassick": "G", "Flynn Cameron": "G", "Brandon Knight": "G", "Kael Robinson": "F", "Makur Maker": "C", "Bailey Hanson": "G", "Josh Oduro": "C", "Joe Ingles": "F",
       "Christian D'Angelo": "G", "Luke Paul": "G", "Billy Mcrae": "F", "Amarco Doyle": "F", "Kingsley Box": "G"}
# names ESPN has misspelt
NAME = {"Billy Mcrae": "Billy McRae", "Brodie Mcgregor": "Brodie McGregor", "Fletcher Macdonald": "Fletcher MacDonald", "Akech Allir": "Akech Aliir", "Tahjere Mccall": "Tahjere McCall"}


def num(x):
    m = re.match(r"^-?\d+(\.\d+)?$", str(x or ""))
    return int(float(m.group(0))) if m else 0


def two(x):
    p = str(x or "").split("-")
    return (num(p[0]), num(p[1])) if len(p) == 2 else (0, 0)


def read_game(d, names, teams):
    """One finished NBL game's row from its summary, with its players' names and its teams put in; None if it isn't over."""
    h = d["header"]
    c = h["competitions"][0]
    if not c["status"]["type"].get("completed"):
        return None
    side = {t["homeAway"]: t for t in c["competitors"]}
    for t in c["competitors"]:
        teams[t["team"]["id"]] = [t["team"]["abbreviation"], t["team"]["displayName"], t["team"].get("name") or t["team"]["displayName"]]
    rows = []
    for t in (d.get("boxscore") or {}).get("players", []):
        home = 1 if t["team"]["id"] == side["home"]["team"]["id"] else 0
        s = t["statistics"][0]
        at = {n: i for i, n in enumerate(s["names"])}
        for a in s["athletes"]:
            p = a["athlete"]
            v = a.get("stats") or []
            g = lambda k: v[at[k]] if k in at and at[k] < len(v) else ""
            pos = (p.get("position") or {}).get("abbreviation") or ""
            was = names.get(p["id"], ["", "", "", ""])
            names[p["id"]] = [p["displayName"], p.get("shortName") or was[1], pos if pos not in ("", "NA", "ATH") else was[2], p.get("jersey") or was[3]]
            if num(g("MIN")) <= 0:
                rows.append([p["id"], home, 0])
                continue
            fg, three, ft = two(g("FG")), two(g("3PT")), two(g("FT"))
            rows.append([p["id"], home, 1 if a.get("starter") else 0, num(g("MIN")), num(g("PTS")), num(g("REB")), num(g("AST")), num(g("STL")), num(g("BLK")),
                         three[0], three[1], fg[0], fg[1], ft[0], ft[1], num(g("TO")), num(g("PF"))])
    ot = max(0, (c["status"].get("period") or 4) - 4)
    return [h["id"], c["date"], h["season"]["year"], side["home"]["team"]["id"], side["away"]["team"]["id"], num(side["home"].get("score")), num(side["away"].get("score")), ot, rows]


def tidy(names):
    for v in names.values():
        if not v[2]:
            v[2] = POS.get(v[0], "")
        if v[0] in NAME:
            v[0] = NAME[v[0]]
            v[1] = v[0][0] + ". " + v[0].split(" ", 1)[1]


def nbl(data):
    games, names, teams = [], {}, {}
    # (in the order they were played, so a number or a name that has changed is the newest one)
    when = lambda f: json.load(gzip.open(f))["header"]["competitions"][0]["date"]
    for f in sorted(glob.glob(os.path.join(data, "nbl", "sum", "*.json.gz")), key=when):
        g = read_game(json.load(gzip.open(f)), names, teams)
        if g:
            games.append(g)
    games.sort(key=lambda g: g[1])
    now = games[-1][2]
    here = {r[0] for g in games if g[2] == now for r in g[8]}
    out = []
    for g in games:
        if g[2] < now:
            g[8] = [r for r in g[8] if r[0] in here and len(r) > 3]
        out.append(g)
    tidy(names)
    return {"v": 1, "lg": "nbl", "to": out[-1][1][:10], "cols": ",".join(COLS), "teams": teams, "names": {k: v for k, v in names.items() if k in here}, "games": out}


def squads(doc):
    """Who's at each NBL club: everyone whose last game was for it, but for a man who came and went (under five games, under
    ten minutes in them and none of its last fifteen). {team: [[player, name, short name, position, number]]}, the regulars first."""
    now = max(g[2] for g in doc["games"])
    last, gp, mins, dates = {}, {}, {}, {}
    for g in doc["games"]:
        if g[2] != now:
            continue
        for t in (g[3], g[4]):
            dates.setdefault(t, []).append(g[1])
        for r in g[8]:
            team = g[3] if r[1] else g[4]
            if last.get(r[0], ("", ""))[0] != team:
                gp[r[0]] = mins[r[0]] = 0
            last[r[0]] = (team, g[1])
            if len(r) > 3:
                gp[r[0]] += 1
                mins[r[0]] += r[3]
    out = {t: [] for t in sorted(dates, key=int)}
    for p, (team, day) in sorted(last.items(), key=lambda x: -mins[x[0]]):
        if sum(d > day for d in dates[team]) >= 15 and gp[p] < 5 and mins[p] < 10 * max(gp[p], 1):
            continue
        out[team].append([p] + doc["names"][p])
    return {"v": 1, "to": doc["to"], "squads": out}


def espn(path):
    for k in range(4):
        try:
            req = urllib.request.Request("https://site.api.espn.com/apis/site/v2/sports/" + path, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                sys.exit("ESPN said 429 (too many requests): stopping")
            time.sleep(3 * (k + 1))
        except Exception:
            time.sleep(3 * (k + 1))
    return None


def update_nbl(doc):
    """The NBL games finished since the file's last few days, added to it. How many there were."""
    have = {g[0] for g in doc["games"]}
    day = datetime.date.fromisoformat(doc["to"]) - datetime.timedelta(days=4)
    now = datetime.datetime.now(datetime.timezone.utc).date()
    names, new = doc["names"], 0
    while day <= now:
        # (ESPN takes a day at a time for the NBL)
        board = espn("basketball/nbl/scoreboard?dates=" + day.strftime("%Y%m%d"))
        if board is None:
            sys.exit("ESPN's NBL scoreboard couldn't be read")
        for e in board.get("events", []):
            # (the league's own games: the regular season, the finals and the play-in, not a pre-season one)
            if e["id"] in have or not e["status"]["type"].get("completed") or (e.get("season") or {}).get("type") not in (2, 3, 5):
                continue
            d = espn("basketball/nbl/summary?event=" + e["id"])
            g = read_game(d, names, doc["teams"]) if d and d.get("header") else None
            if g and len(g[8]) >= 16:
                doc["games"].append(g)
                have.add(g[0])
                new += 1
            time.sleep(0.4)
        day += datetime.timedelta(days=1)
        time.sleep(0.3)
    doc["games"].sort(key=lambda g: g[1])
    year = doc["games"][-1][2]
    doc["games"] = [g for g in doc["games"] if g[2] >= year - 1]
    doc["to"] = doc["games"][-1][1][:10]
    seen = {r[0] for g in doc["games"] for r in g[8]}
    doc["names"] = {k: v for k, v in names.items() if k in seen}
    tidy(doc["names"])
    return new


def update_nrl(doc):
    """This year's NRL results, read again. How many are new."""
    year = datetime.date.today().year
    d = espn("rugby-league/3/scoreboard?dates=%d&limit=400" % year)
    if d is None:
        sys.exit("ESPN's NRL results couldn't be read")
    was = {g[0]: g for g in doc["games"]}
    fresh = nrl_games(d, year, doc["teams"])
    for g in fresh:
        was[g[0]] = g
    new = len(was) - len(doc["games"])
    games = sorted(was.values(), key=lambda g: g[1])
    doc["games"] = [g for g in games if g[2] >= games[-1][2] - 1]
    doc["to"] = doc["games"][-1][1][:10]
    return new


def nrl_games(d, y, teams):
    games = []
    for e in d.get("events", []):
        c = e["competitions"][0]
        if not e["status"]["type"].get("completed"):
            continue
        side = {t["homeAway"]: t for t in c["competitors"]}
        for t in c["competitors"]:
            i = t["team"]["id"]
            teams[i] = [NRL.get(i, t["team"]["abbreviation"]), t["team"]["displayName"], t["team"].get("shortDisplayName") or t["team"]["displayName"]]
        # the finals are weeks 28 to 31 in ESPN's count
        final = "final" in (e.get("season") or {}).get("slug", "")
        games.append([e["id"], e["date"], (e.get("season") or {}).get("year") or y, side["home"]["team"]["id"], side["away"]["team"]["id"], num(side["home"]["score"]), num(side["away"]["score"]),
                      "Finals" if final else "Round %s" % (e.get("week") or {}).get("number", ""), []])
    return games


def nrl(folder):
    teams, games = {}, []
    year = datetime.date.today().year
    for y in (year - 1, year, year + 1):
        f = os.path.join(folder, "nrl%d.json" % y)
        if not os.path.exists(f):
            if y > year:
                continue
            req = urllib.request.Request("https://site.api.espn.com/apis/site/v2/sports/rugby-league/3/scoreboard?dates=%d&limit=400" % y, headers={"User-Agent": UA})
            os.makedirs(folder, exist_ok=True)
            open(f, "wb").write(urllib.request.urlopen(req, timeout=60).read())
        games += nrl_games(json.load(open(f)), y, teams)
    games.sort(key=lambda g: g[1])
    return {"v": 1, "lg": "nrl", "to": games[-1][1][:10], "cols": "", "teams": teams, "names": {}, "games": games}


def write(out, name, doc):
    path = os.path.join(out, name + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, separators=(",", ":"), ensure_ascii=False)
    return os.path.getsize(path) / 1024


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--data", default=os.environ.get("DATA", "/home/claude/bt"))
    ap.add_argument("--nrl", default="/home/claude/bt/nrl")
    ap.add_argument("--update", action="store_true")
    o = ap.parse_args()
    os.makedirs(o.out, exist_ok=True)
    if o.update:
        docs = [json.load(open(os.path.join(o.out, lg + ".json"), encoding="utf-8")) for lg in ("nbl", "nrl")]
        n = [update_nbl(docs[0]), update_nrl(docs[1])]
        print("new games: NBL %d, NRL %d" % tuple(n))
        if not any(n):
            return
    else:
        docs = [nbl(o.data), nrl(o.nrl)]
    short = squads(docs[0])
    thin = [docs[0]["teams"][t][0] for t, p in short["squads"].items() if len(p) < 8]
    if len(short["squads"]) < 10 and not o.update or thin:
        sys.exit("doesn't look right: %d NBL sides, too few players at %s" % (len(short["squads"]), thin))
    for doc in docs:
        kb = write(o.out, doc["lg"], doc)
        print("%s: %d games to %s, %d players, %d KB" % (doc["lg"], len(doc["games"]), doc["to"], len(doc["names"]), kb))
    kb = write(o.out, "nbl-squads", short)
    print("nbl-squads: %s, %.1f KB" % (", ".join("%s %d" % (docs[0]["teams"][t][0], len(p)) for t, p in short["squads"].items()), kb))


if __name__ == "__main__":
    main()
