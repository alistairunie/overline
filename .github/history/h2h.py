"""Builds the site's files of past meetings, h2h/, for the H2H tab (8.6.43).

    python3 tools/data/h2h_fetch.py                                          (ESPN's old scoreboards, saved)
    python3 tools/data/h2h_older.py                                          (the Super League's and AFLW's seasons before hist/'s)
    python3 tools/data/h2h_seed.py OUT_DIR [--data /home/claude/bt] [--cric /tmp/cric/raw] [--tennis RESULTS.jsonl] [--hist SITE/hist] [--nations DIR]
    python3 tools/data/h2h_seed.py SITE --update                             (the site's job: the results since, no old ones read again)

A file a league, or a few where one would be too big for a phone (SPLIT: which one a pair's in goes by the smaller of its two numbers):

  {"v": 1, "lg", "since": the first year there is, "p": {"2|13": [the last KEEP meetings, newest first]}, "r": {"2|13": [won, lost, drawn before those]}}

A pair goes by the two sides' numbers in the app, the smaller first. A meeting is [id, when (year, month, day and hour, UTC), where (1 the first one's ground,
2 the other's, 0 neither's), the first one's score, the other's, who won (1, 2, or 0 for a draw or no result), a word on it, where or what in].
index.json has the last day each league was asked for ("to"), for the ones the job asks ESPN about.

Soccer clubs aren't here: a club's old seasons at ESPN are small and have every competition in them, so the app reads those itself (Form.meetings). It
only has a national side's last 25 games, though, so countries have files of their own (nations-*.json, no numbers of ESPN's on them, so no box scores):
martj42's international_results, which is CC0, made again whenever a release wants it (--nations its folder, with espn.json, ESPN's own name for each number).
The box scores aren't either. The app opens a meeting's own page at ESPN when somebody taps it."""
import argparse, collections, datetime, glob, gzip, json, os, re, sys, time, urllib.error, urllib.request

UA = "LivePropTracker/4.2.1 (personal use)"
S = "https://site.api.espn.com/apis/site/v2/sports/"
SPLIT = {"nba": 8, "nhl": 8, "nfl": 4, "atp": 24, "wta": 24, "nations": 16}
KEEP = 24
# the ones the job asks ESPN for, a day at a time
ASK = {"nba": "basketball/nba", "nhl": "hockey/nhl", "nfl": "football/nfl", "wnba": "basketball/wnba", "afl": "australian-football/afl", "bbl": "cricket/8044"}
# and the ones that come out of the history files the site has already
HIST = ("nbl", "nrl", "nrlw", "rlint", "superleague", "rugby", "superrugby", "aflw", "test", "odi", "t20i", "atp", "wta")
BBL = {"Melbourne Stars": "509672", "Adelaide Strikers": "509667", "Sydney Thunder": "509674", "Sydney Sixers": "509673", "Perth Scorchers": "509670", "Hobart Hurricanes": "509669",
       "Brisbane Heat": "509668", "Melbourne Renegades": "509671"}
FULL = {"England": "1", "Australia": "2", "South Africa": "3", "West Indies": "4", "New Zealand": "5", "India": "6", "Pakistan": "7", "Sri Lanka": "8", "Zimbabwe": "9", "Bangladesh": "25", "Ireland": "29", "Afghanistan": "40"}


def when(iso):
    """2026-12-26T08:40Z as 26122608; a day alone is noon"""
    d = re.sub(r"\D", "", iso)[2:10]
    return int(d if len(d) == 8 else d[:6] + "12")


def meeting(gid, iso, home, away, hs, as_, w, tag="", place="", neutral=False):
    """(pair, row) from a game as home and away: w is 1 for home, 2 for away"""
    flip = int(home) > int(away)
    a, b = (away, home) if flip else (home, away)
    row = [int(gid) if str(gid).isdigit() else gid, when(iso), 0 if neutral else 2 if flip else 1, as_ if flip else hs, hs if flip else as_, w and (3 - w if flip else w), tag, place]
    while row[-1] == "": row.pop()
    return a + "|" + b, row


# ---- what each source says ----
def of_espn(rows, lg):
    """h2h_fetch.py's rows"""
    for gid, iso, season, kind, h, a, hs, as_, how, neutral in rows:
        w = 1 if hs > as_ else 2 if as_ > hs else 0
        yield meeting(gid, iso, h, a, hs, as_, w, how, "Finals" if kind == 3 and lg not in ("nfl", "nba", "nhl", "wnba") else "Playoffs" if kind == 3 else "", bool(neutral))


def of_hist(lg, d):
    """hist/<league>.json's games, whichever kind of file it is"""
    if lg in ("atp", "wta"):
        ev = d["events"]
        for g in d["games"]:
            yield tennis(g[0], g[1], ev[g[2]][0], ev[g[2]][1], g[3], g[4], g[5], g[6], g[7])
    elif lg in ("test", "odi", "t20i"):
        for gid, day, a, b, at, city, sa, sb, res, how in d["games"]:
            w = 1 if res == a else 2 if res == b else 0
            yield meeting(gid, day, a, b, sa, sb, w, how if w else {"D": "Drawn", "T": "Tied", "N": "No result"}.get(res, ""), city, not at)
    elif lg == "nbl":
        for g in d["games"]:
            yield meeting(g[0], g[1], g[3], g[4], g[5], g[6], 1 if g[5] > g[6] else 2, "" if not g[7] else "OT" if g[7] == 1 else "%dOT" % g[7])
    else:
        for g in d["games"]:
            hs, as_ = g[5], g[6]
            yield meeting(g[0], g[1], g[3], g[4], hs, as_, 1 if hs > as_ else 2 if as_ > hs else 0, "", g[7] if not re.match(r"Round|Week", str(g[7])) else "", bool(g[9]) if len(g) > 9 else False)


def tennis(gid, iso, event, surface, rnd, won, lost, sets, how):
    """a match: where is the surface (1 hard, 2 clay, 3 grass), the scores are the sets each won, and the word is the sets themselves as the winner had them"""
    flip = int(won) > int(lost)
    a, b = (lost, won) if flip else (won, lost)
    n = [0, 0]
    for s in sets.split():
        m = re.match(r"(\d+)-(\d+)", s)
        if m and int(m.group(1)) != int(m.group(2)): n[0 if int(m.group(1)) > int(m.group(2)) else 1] += 1
    sf = (surface or "").lower()
    row = [int(gid), when(iso), 2 if "clay" in sf else 3 if "grass" in sf else 1, n[1] if flip else n[0], n[0] if flip else n[1], 2 if flip else 1, sets + ({1: " ret.", 2: "Walkover"}.get(how, "")), (event + (", " + rnd if rnd else "")).strip(", ")]
    return a + "|" + b, row


def of_cricsheet(folder, lg, since):
    ids = BBL if lg == "bbl" else FULL
    types = {"bbl": {"T20"}, "test": {"Test"}, "odi": {"ODI"}, "t20i": {"T20", "IT20"}}[lg]
    seen, M = set(), []
    for where in (os.path.join(os.path.dirname(folder), "recent"), folder):
        for f in sorted(glob.glob(os.path.join(where, "*.json"))):
            mid = os.path.basename(f).split(".")[0]
            if mid in seen or not mid.isdigit(): continue
            try: d = json.load(open(f, encoding="utf-8"))
            except Exception: continue
            i = d.get("info", {})
            if i.get("gender") != "male" or i.get("match_type") not in types or not all(t in ids for t in i.get("teams", [])): continue
            if (lg == "bbl") != ("Big Bash" in ((i.get("event") or {}).get("name") or "")): continue
            seen.add(mid)
            if i["dates"][0] >= since: M.append((i["dates"][0], mid, d))
    M.sort(key=lambda m: (m[0], m[1]))
    # whose ground: a tour's name says ("India tour of New Zealand")
    n = collections.defaultdict(collections.Counter)
    for dt, mid, d in M:
        m = re.search(r" tour of (.+)$", (d["info"].get("event") or {}).get("name", ""))
        if m: n[d["info"].get("venue")][m.group(1).strip()] += 1
    host = {g: c.most_common(1)[0][0] for g, c in n.items()}
    if lg == "bbl":
        # Cricsheet's order isn't home and away (132 of 615 were the other way round), so a ground's side is the one with half the matches there or more
        n, at_all = collections.defaultdict(collections.Counter), collections.Counter()
        for dt, mid, d in M:
            at_all[d["info"].get("venue")] += 1
            for t in d["info"]["teams"]: n[d["info"].get("venue")][t] += 1
        host = {}
        for g, c in n.items():
            top = c.most_common(2)
            if at_all[g] > 1 and top[0][1] * 2 >= at_all[g] and top[0][1] > top[1][1]: host[g] = top[0][0]
    for dt, mid, d in M:
        i = d["info"]
        o, teams = i.get("outcome", {}), i["teams"]
        at = host.get(i.get("venue"), "")
        a, b = (teams[1], teams[0]) if at == teams[1] else (teams[0], teams[1])
        said = {a: [], b: []}
        for inn in d.get("innings", []):
            if inn.get("super_over"): continue
            total = down = 0
            for ov in inn.get("overs", []):
                for q in ov["deliveries"]:
                    total += q["runs"]["total"]
                    down += sum(1 for w in q.get("wickets", []) if w.get("kind") not in ("retired hurt", "retired not out"))
            pen = inn.get("penalty_runs") or {}
            total += (pen.get("pre") or 0) + (pen.get("post") or 0)
            said[inn["team"]].append("%d%s%s" % (total, "" if down >= 10 else "/%d" % down, "d" if inn.get("declared") else ""))
        w, by = o.get("winner"), o.get("by") or {}
        how = "an innings and %d runs" % by["runs"] if "innings" in by and "runs" in by else "%d run%s" % (by["runs"], "" if by["runs"] == 1 else "s") if "runs" in by else "%d wicket%s" % (by["wickets"], "" if by["wickets"] == 1 else "s") if "wickets" in by else ""
        if o.get("eliminator"): w, how = o["eliminator"], "super over"
        elif w and o.get("method") in ("D/L", "DLS", "VJD"): how += " (DLS)"
        stage = str((i.get("event") or {}).get("stage") or "")
        yield meeting(mid, dt, ids[a], ids[b], " & ".join(said[a]), " & ".join(said[b]), 1 if w == a else 2 if w == b else 0,
                      how if w else {"draw": "Drawn", "tie": "Tied"}.get(o.get("result"), "No result"), stage if lg == "bbl" and stage else i.get("city") or "", at not in teams)


def of_pulled(path, tour):
    """tools/tennis/pull.py's matches: the ones with a winner"""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tennis"))
    from history import row as made, surface
    for l in open(path):
        r = json.loads(l)
        if r["t"] != tour: continue
        P = [(p[0], p[1], "", p[3], [tuple(s) for s in p[4]]) for p in r["p"]]
        g = made(tour, r["id"], r["d"], r["e"], r["ev"], r.get("v") or "", r.get("r") or "", r["st"], P)
        if g: yield tennis(g[1], g[2], g[3], surface(g[5], int(g[2][5:7]), int(g[2][:4])), g[6], g[7][0], g[8][0], g[9], g[10])


# what ESPN calls the ones the open list has under another name
ALIAS = {"Turkey": "Türkiye", "Czech Republic": "Czechia", "DR Congo": "Congo DR", "Bosnia and Herzegovina": "Bosnia-Herzegovina", "Kyrgyzstan": "Kyrgyz Republic", "Saint Kitts and Nevis": "St. Kitts and Nevis",
         "Taiwan": "Chinese Taipei", "Saint Lucia": "St. Lucia", "Saint Vincent and the Grenadines": "St. Vincent and the Grenadines", "Brunei": "Brunei Darussalam", "United States Virgin Islands": "US Virgin Islands",
         "Saint Martin": "St. Martin"}
CUPS = (("FIFA World Cup qualification", "World Cup qualifier"), ("FIFA World Cup", "World Cup"), ("UEFA Euro qualification", "Euro qualifier"), ("UEFA Euro", "Euro"), ("UEFA Nations League", "Nations League"),
        ("African Cup of Nations qualification", "Africa Cup qualifier"), ("African Cup of Nations", "Africa Cup"), ("AFC Asian Cup qualification", "Asian Cup qualifier"), ("AFC Asian Cup", "Asian Cup"),
        ("CONCACAF Nations League", "Nations League"), ("Confederations Cup", "Confederations Cup"), ("Friendly", "Friendly"))


def of_nations(folder, since="2000"):
    import csv, unicodedata
    norm = lambda x: re.sub(r"[^a-z]", "", unicodedata.normalize("NFD", x.lower()).encode("ascii", "ignore").decode())
    ids = {norm(v): k for k, v in json.load(open(os.path.join(folder, "espn.json"), encoding="utf-8")).items()}
    idof = lambda t: ids.get(norm(ALIAS.get(t, t)))
    pens = {(r["date"], r["home_team"], r["away_team"]): r["winner"] for r in csv.DictReader(open(os.path.join(folder, "shootouts.csv"), encoding="utf-8"))}
    for r in csv.DictReader(open(os.path.join(folder, "results.csv"), encoding="utf-8")):
        h, a = idof(r["home_team"]), idof(r["away_team"])
        if r["date"] < since or not h or not a or not r["home_score"].isdigit() or not r["away_score"].isdigit(): continue
        hs, as_, won = int(r["home_score"]), int(r["away_score"]), pens.get((r["date"], r["home_team"], r["away_team"]))
        w = 1 if hs > as_ else 2 if as_ > hs else 1 if won == r["home_team"] else 2 if won == r["away_team"] else 0
        cup = next((b for a_, b in CUPS if r["tournament"] == a_), r["tournament"])
        yield meeting("", r["date"], h, a, hs, as_, w, "Pens" if hs == as_ and w else "", cup, r["neutral"] == "TRUE")


# ---- the files ----
def load(out, lg):
    P, R, since = {}, {}, None
    for f in sorted(glob.glob(os.path.join(out, "h2h", lg + ".json")) + glob.glob(os.path.join(out, "h2h", lg + "-*.json"))):
        d = json.load(open(f))
        P.update(d["p"])
        R.update(d.get("r") or {})
        since = d["since"]
    return P, R, since


def save(out, lg, P, R, since):
    """The files that have changed, and only those; how many there were"""
    os.makedirs(os.path.join(out, "h2h"), exist_ok=True)
    n, wrote = SPLIT.get(lg, 1), 0
    for k in range(n):
        mine = {q: P[q] for q in sorted(P, key=lambda q: [int(x) for x in q.split("|")]) if n == 1 or int(q.split("|")[0]) % n == k}
        doc = {"v": 1, "lg": lg, "since": since, "p": mine, "r": {q: R[q] for q in mine if q in R}}
        path = os.path.join(out, "h2h", lg + ("-%d" % k if n > 1 else "") + ".json")
        text = json.dumps(doc, separators=(",", ":"), ensure_ascii=False)
        if not os.path.exists(path) or open(path, encoding="utf-8").read() != text:
            open(path, "w", encoding="utf-8").write(text)
            wrote += 1
    return wrote


def add(P, R, pairs):
    """New meetings in with what's there: newest first, the last KEEP of them, the ones that drop off counted; how many were new"""
    n = 0
    had = {q: {str(r[0]) for r in rows} for q, rows in P.items()}
    for q, row in pairs:
        if str(row[0]) in had.setdefault(q, set()): continue
        rows = P.setdefault(q, [])
        if len(rows) >= KEEP and row[1] < rows[-1][1]: continue   # (older than what's kept, and counted when it went)
        had[q].add(str(row[0]))
        rows.append(row)
        n += 1
    for q, rows in P.items():
        rows.sort(key=lambda r: (-r[1], str(r[0])))
        for r in rows[KEEP:]:
            t = R.setdefault(q, [0, 0, 0])
            t[{1: 0, 2: 1}.get(r[5], 2)] += 1
        del rows[KEEP:]
    return n


def build(o):
    raw = os.path.join(o.data, "h2h", "raw")
    today = datetime.date.today().isoformat()
    only = o.only.split(",") if o.only else None
    for lg in list(ASK) + list(HIST):
        if only and lg not in only: continue
        P, R, got = {}, {}, []
        for f in sorted(glob.glob(os.path.join(raw, lg + "-[0-9]*.json")) + (glob.glob(os.path.join(raw, "rugby-*.json")) if lg == "rugby" else [])):
            got += list(of_espn(json.load(open(f)), lg))
        if lg in ("bbl", "test", "odi", "t20i"):
            got += list(of_cricsheet(os.path.join(o.cric, {"bbl": "bbl", "test": "tests", "odi": "odis", "t20i": "t20s"}[lg] + "_male_json"), lg, "2005-01-01"))
        if lg in ("atp", "wta") and o.tennis: got += list(of_pulled(o.tennis, lg))
        h = os.path.join(o.hist, lg + ".json")
        if lg in HIST and os.path.exists(h):
            # (the site's own file knows a final from a round, and has the ones ESPN hasn't: it goes first)
            got = list(of_hist(lg, json.load(open(h)))) + got
        h = os.path.join(raw, lg + "-old.json")
        if os.path.exists(h): got += list(of_hist(lg, json.load(open(h))))   # (h2h_older.py's)
        if lg == "rugby":
            # the sides the app follows, not every pair of nations that's ever met
            ids = set(json.load(open(os.path.join(o.hist, "rugby.json")))["teams"])
            got = [x for x in got if all(t in ids for t in x[0].split("|"))]
        if lg in ("atp", "wta"):
            # players who've had a match this season or last
            last = collections.defaultdict(int)
            for q, r in got:
                for t in q.split("|"): last[t] = max(last[t], r[1])
            old = int((datetime.date.today() - datetime.timedelta(days=400)).strftime("%y%m%d")) * 100
            got = [x for x in got if all(last[t] > old for t in x[0].split("|"))]
        if not got:
            print("%-12s nothing" % lg)
            continue
        since = "20%02d" % (min(r[1] for q, r in got) // 1000000)
        # everything at once, so that a pair's oldest are counted rather than passed over
        seen = set()
        for q, r in got:
            if (q, str(r[0])) in seen: continue
            seen.add((q, str(r[0])))
            P.setdefault(q, []).append(r)
        add(P, R, [])
        save(o.out, lg, P, R, since)
        size = [os.path.getsize(f) for f in glob.glob(os.path.join(o.out, "h2h", lg + ".json")) + glob.glob(os.path.join(o.out, "h2h", lg + "-*.json"))]
        print("%-12s %6d meetings, %5d pairs, since %s, %d file%s, the biggest %d KB" % (lg, len(seen), len(P), since, len(size), "" if len(size) == 1 else "s", max(size) // 1024), flush=True)
    if o.nations and (not only or "nations" in only):
        P = {}
        for q, row in of_nations(o.nations): P.setdefault(q, []).append(row)
        R = {}
        add(P, R, [])
        save(o.out, "nations", P, R, "2000")
        size = [os.path.getsize(f) for f in glob.glob(os.path.join(o.out, "h2h", "nations-*.json"))]
        print("%-12s %6d meetings, %5d pairs, since 2000, %d files, the biggest %d KB" % ("nations", sum(map(len, P.values())) + sum(sum(x) for x in R.values()), len(P), len(size), max(size) // 1024))
    index = os.path.join(o.out, "h2h", "index.json")
    if not only:
        # (Cricsheet is a few days behind, so the Big Bash is asked for from a fortnight back: run --update straight after)
        json.dump({"v": 1, "to": {lg: today if lg != "bbl" else (datetime.date.today() - datetime.timedelta(days=14)).isoformat() for lg in ASK}}, open(index, "w"), separators=(",", ":"))


# ---- the site's job ----
def get(url):
    for n in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"}), timeout=60) as r:
                b = r.read()
                return json.loads(gzip.decompress(b) if r.headers.get("content-encoding") == "gzip" else b)
        except urllib.error.HTTPError as e:
            if e.code in (400, 404): return {"events": []}
            if n == 3: raise
        except Exception:
            if n == 3: raise
        time.sleep(3 * (n + 1))


def espn_row(e):
    """h2h_fetch.py's row, or None: not over, called off, or a pre-season or all-star one"""
    c = (e.get("competitions") or [{}])[0]
    t = ((c.get("status") or e.get("status") or {}).get("type") or {})
    name = (t.get("name") or "").upper()
    if t.get("state") != "post" or not t.get("completed", True) or any(x in name for x in ("POSTPONED", "CANCEL", "ABANDON", "FORFEIT", "SUSPENDED")): return None
    kind = (e.get("season") or {}).get("type")
    if kind in (1, 4) or (c.get("type") or {}).get("abbreviation") == "ALLSTAR": return None
    side = {x.get("homeAway"): x for x in c.get("competitors", [])}
    h, a = side.get("home"), side.get("away")
    if not h or not a: return None
    try: sc = [int(float(x.get("score"))) for x in (h, a)]
    except (TypeError, ValueError): return None
    how = t.get("altDetail") or ""
    return [str(e["id"]), (e.get("date") or "")[:16], 0, kind or 2, str(h["team"]["id"]), str(a["team"]["id"]), sc[0], sc[1], how if how != "FT" else "", 1 if c.get("neutralSite") else 0]


def bbl_row(e):
    c = e["competitions"][0]
    t = (c.get("status") or {}).get("type") or {}
    side = {x.get("homeAway"): x for x in c.get("competitors", [])}
    h, a = side.get("home"), side.get("away")
    if t.get("state") != "post" or not h or not a: return None
    sc = [(x.get("score") or "").split(" (")[0] for x in (h, a)]
    w = 1 if str(h.get("winner")).lower() == "true" else 2 if str(a.get("winner")).lower() == "true" else 0
    said = (c.get("status") or {}).get("summary") or ""
    m = re.search(r"won by (\d+) (run|wkt|wicket)s?", said, re.I)
    how = "%s %s%s" % (m.group(1), "run" if m.group(2).lower() == "run" else "wicket", "" if m.group(1) == "1" else "s") if m else "super over" if w else "No result"
    if m and re.search(r"\bDLS?\b|D/L", said): how += " (DLS)"
    return meeting(e["id"], e["date"][:16], str(h["team"]["id"]), str(a["team"]["id"]), sc[0], sc[1], w, how, ((c.get("venue") or {}).get("address") or {}).get("city") or "")


def update(out):
    index = os.path.join(out, "h2h", "index.json")
    D = json.load(open(index))
    today, changed, bad = datetime.date.today(), 0, []
    for lg, path in ASK.items():
        P, R, since = load(out, lg)
        if not P: continue
        day, new = max(datetime.date.fromisoformat(D["to"].get(lg, today.isoformat())) - datetime.timedelta(days=1), today - datetime.timedelta(days=40)), []
        try:
            while day <= today:
                for e in get(S + path + "/scoreboard?limit=200&dates=" + day.strftime("%Y%m%d")).get("events", []):
                    if lg == "bbl": r = bbl_row(e)
                    else:
                        r = espn_row(e)
                        r = list(of_espn([r], lg))[0] if r else None
                    if r: new.append(r)
                day += datetime.timedelta(days=1)
                time.sleep(0.5)
        except Exception as x:
            bad.append("%s: %s" % (lg, x))   # (what it got is kept, and it's asked again from the same day next time)
        else:
            D["to"][lg] = today.isoformat()
        n = add(P, R, new)
        if n: changed += save(out, lg, P, R, since)
        print("%-12s %d new" % (lg, n), flush=True)
    for lg in HIST:
        f = os.path.join(out, "hist", lg + ".json")
        P, R, since = load(out, lg)
        if not P or not os.path.exists(f): continue
        n = add(P, R, of_hist(lg, json.load(open(f))))
        if n: changed += save(out, lg, P, R, since)
        print("%-12s %d new" % (lg, n), flush=True)
    if changed: json.dump(D, open(index, "w"), separators=(",", ":"))
    for b in bad: print("couldn't read " + b)
    if bad: sys.exit(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--update", action="store_true")
    ap.add_argument("--data", default="/home/claude/bt")
    ap.add_argument("--cric", default="/tmp/cric/raw")
    ap.add_argument("--tennis", default="")
    ap.add_argument("--hist", default="/home/claude/overline/hist")
    ap.add_argument("--nations", default="")
    ap.add_argument("--only", default="")
    o = ap.parse_args()
    update(o.out) if o.update else build(o)
