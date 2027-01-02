"""What everybody did last season, and half of the season before it: last/<league>.json on the site (8.6.60).

Our own number for a man came off his last few weeks: 28 days in the NBA, 21 in the NHL, 42 in the NFL, 56 in soccer. What he did last season says as much again, more in hockey, and the
bookies' lines don't have all of it either (docs/model-review-2027-01-03.md). It doesn't move, so it's one small file a league, made once a season.

    python3 tools/data/last_seed.py OUT_DIR --update             only the files whose season has gone by (the site's job, once a day; nothing to do on all but a few days a year)
    python3 tools/data/last_seed.py OUT_DIR --update --only nhl  one of them now

    last/<league>.json    {"v": 1, "s": what season, "of": [the seasons in it], "c": the columns, "all": everybody's added up, "p": {player: "1230 411.5 ..."}}

nba, wnba: GP MIN PTS REB AST 3PM STL BLK. nhl: GP TOI SOG G A. nfl: GP REC REC_YDS RUSH_YDS RUSH_ATT PASS_YDS PASS_TD CMP PASS_ATT TD (by foot or catch). soccer, every league in one file as
men move: N (matches, a start 0.95 of one and a sub's game a quarter) SH SOT G A FC FS CARDS OFF. It's by ESPN's player id, and the numbers are last season's with half of the one before's put on.

The US leagues come off ESPN's own table of every player, 400 a request: two to six requests a season. Soccer's come off each side's squad page for that season, one request a side.
"""
import argparse, datetime, json, os, ssl, time, urllib.request

UA = "LivePropTracker/4.2.1 (personal use)"
CA = "/root/.ccr/ca-bundle.crt"
ctx = ssl.create_default_context(cafile=CA) if os.path.exists(CA) else ssl.create_default_context()
TABLE = "https://site.web.api.espn.com/apis/common/v3/sports/%s/statistics/byathlete?isqualified=false&page=%d&limit=400&season=%d&seasontype=2"
US = {
    "nba": ("basketball/nba", "GP MIN PTS REB AST 3PM STL BLK", "general.gamesPlayed general.minutes offensive.points general.rebounds offensive.assists offensive.threePointFieldGoalsMade defensive.steals defensive.blocks"),
    # (the WNBA's table has averages where the NBA's has totals: "x" is that many a game)
    "wnba": ("basketball/wnba", "GP MIN PTS REB AST 3PM STL BLK", "general.gamesPlayed xgeneral.avgMinutes offensive.points xgeneral.avgRebounds xoffensive.avgAssists xoffensive.avgThreePointFieldGoalsMade xdefensive.avgSteals xdefensive.avgBlocks"),
    "nhl": ("hockey/nhl", "GP TOI SOG G A", "general.games general.timeOnIce offensive.shotsTotal offensive.goals offensive.assists"),
    "nfl": ("football/nfl", "GP REC REC_YDS RUSH_YDS RUSH_ATT PASS_YDS PASS_TD CMP PASS_ATT TD", "general.gamesPlayed receiving.receptions receiving.receivingYards rushing.rushingYards rushing.rushingAttempts "
            "passing.passingYards passing.passingTouchdowns passing.completions passing.passingAttempts rushing.rushingTouchdowns+receiving.receivingTouchdowns"),
}
# the leagues a soccer player's last season is looked for in, the ones with a season a calendar year by themselves. The ones we have numbers for and where their signings come from
SOCCER = "eng.1 eng.2 esp.1 ita.1 ger.1 fra.1 aus.1 ned.1 por.1 esp.2 ita.2 ger.2 fra.2 bel.1 mex.1 tur.1 sco.1 aut.1 den.1".split()
YEARLY = "usa.1 bra.1".split()
# the year before counts for half: only read where most of our players were
BEFORE = "eng.1 eng.2 esp.1 ita.1 ger.1 fra.1 aus.1".split()
SOC = (("SH", "totalShots"), ("SOT", "shotsOnTarget"), ("G", "totalGoals"), ("A", "goalAssists"), ("FC", "foulsCommitted"), ("FS", "foulsSuffered"), ("CARDS", "yellowCards redCards"), ("OFF", "offsides"))


def get(url, tries=3):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=40, context=ctx) as x: return json.loads(x.read())
        except Exception as e: err = e; time.sleep(4)
    raise RuntimeError("%s: %s" % (url[-90:], str(err)[:100]))


def last(lg, day):
    """the last season that's over on a day, by ESPN's number for it (the NBA's and the NHL's by the year they end, the rest by the year they start)"""
    if lg in ("nba", "nhl"): return day.year - (0 if day.month >= 9 else 1)
    if lg == "wnba": return day.year - 1 - (0 if day.month >= 4 else 1)
    if lg == "nfl": return day.year - 1 - (0 if day.month >= 8 else 1)
    return day.year - 1 - (0 if day.month >= 7 else 1)


def num(t):
    a = str(t).replace(",", "").split(":")
    try: return float(a[0]) + (float(a[1]) / 60 if len(a) > 1 else 0)
    except ValueError: return 0.0


def table(lg, year):
    """{player: [the league's columns]} for one season of a US league"""
    path, cols, where = US[lg]; men, page, of = {}, 1, 1
    while page <= of:
        d = get(TABLE % (path, page, year)); of = (d.get("pagination") or {}).get("pages", 1); page += 1; names = {c["name"]: c["names"] for c in d.get("categories", [])}; time.sleep(0.5)
        for a in d.get("athletes", []):
            v = {}
            for c in a["categories"]:
                for n, t in zip(names[c["name"]], c.get("totals") or []): v[c["name"] + "." + n] = num(t)
            gp = v.get(where.split()[0], 0.0); men[a["athlete"]["id"]] = [sum(v.get(p.lstrip("x"), 0.0) for p in w.split("+")) * (gp if w[0] == "x" else 1.0) for w in where.split()]
    return men


def squads(lg, year):
    """the same off each side's page in one soccer league: {player: [N, SH, ...]}, a man who changed sides added up"""
    S = get("https://site.web.api.espn.com/apis/v2/sports/soccer/%s/standings?season=%d" % (lg, year)); ids = [e["team"]["id"] for c in S.get("children", []) for e in (c.get("standings") or {}).get("entries", [])]; out = {}
    for t in dict.fromkeys(ids):
        d = get("https://site.api.espn.com/apis/site/v2/sports/soccer/%s/teams/%s/roster?season=%d" % (lg, t, year)); time.sleep(0.35)
        for a in d.get("athletes", []):
            st = {s["name"]: s.get("value", 0) or 0 for c in ((a.get("statistics") or {}).get("splits") or {}).get("categories") or [] for s in c.get("stats", [])}
            add(out, a["id"], soc_row(st))
    return out


def soc_row(st):
    sub = st.get("subIns", 0); return [0.95 * (st.get("appearances", 0) - sub) + 0.25 * sub] + [sum(st.get(k, 0) for k in names.split()) for _, names in SOC]


def add(men, pid, row, times=1.0):
    was = men.get(pid); men[pid] = [times * v for v in row] if was is None else [a + times * v for a, v in zip(was, row)]


def put(out, lg, season, of, cols, men, least):
    men = {p: r for p, r in men.items() if r[0] >= least and any(v > 0 for v in r[1:])}
    if len(men) < (150 if lg == "wnba" else 400): raise SystemExit("%s: only %d players, so the old file stays" % (lg, len(men)))
    say = lambda v: ("%.1f" % v).rstrip("0").rstrip(".") if v else "0"
    o = {"v": 1, "s": season, "of": of, "c": cols, "all": " ".join(say(sum(r[i] for r in men.values())) for i in range(len(cols.split()))), "p": {p: " ".join(say(v) for v in men[p]) for p in sorted(men, key=int)}}
    os.makedirs(os.path.join(out, "last"), exist_ok=True); path = os.path.join(out, "last", lg + ".json")
    with open(path, "w", encoding="utf-8") as f: json.dump(o, f, separators=(",", ":"))
    print("%s: %d players, %s, %d KB" % (path, len(men), of, os.path.getsize(path) // 1000), flush=True)


def make(out, lg, day):
    y = last(lg, day); men = {}
    if lg != "soccer":
        for p, r in table(lg, y).items(): add(men, p, r)
        for p, r in table(lg, y - 1).items(): add(men, p, r, 0.5)
        return put(out, lg, y, [y, y - 1], US[lg][1], men, 5 if lg == "nfl" else 8)
    for l in SOCCER + YEARLY:
        for p, r in squads(l, y + 1 if l in YEARLY and day.month < 7 else y).items(): add(men, p, r)
    for l in BEFORE:
        for p, r in squads(l, y - 1).items(): add(men, p, r, 0.5)
    put(out, lg, y, [y, y - 1], "N " + " ".join(k for k, _ in SOC), men, 4)


def update(out, only, day=None):
    day = day or datetime.datetime.now(datetime.timezone.utc).date(); bad = []
    for lg in only or ["nba", "wnba", "nhl", "nfl", "soccer"]:
        path = os.path.join(out, "last", lg + ".json")
        try: had = json.load(open(path, encoding="utf-8")).get("s")
        except (OSError, ValueError): had = None
        # (a season's own numbers settle a fortnight after it's done: nothing here changes over on the day)
        if had == last(lg, day) and not only: continue
        try: make(out, lg, day)
        except Exception as e: bad.append(lg); print("%s didn't come: %s" % (lg, str(e)[:160]), flush=True)
    if bad: raise SystemExit(1)
    print("last season's numbers are up to date")


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("out"); a.add_argument("--update", action="store_true"); a.add_argument("--only", default=""); q = a.parse_args()
    update(q.out, [x for x in q.only.split(",") if x])
