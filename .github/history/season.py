"""Builds the site's file for each league that's between seasons, season/<league>.json (number 57): the draw that's coming, how the last season
finished, who led it, what each side let in, and who has changed clubs. The page shows it where a league has nothing on (Form.season, page: offHtml).

    python3 -I tools/data/season_seed.py OUT_DIR --site SITE          (SITE has hist/, dvp/, h2h/ and form/: the public repository, or a copy of it)
    python3 -I tools/data/season_seed.py SITE --update                (the site's job: every league that's off, once a day; one that's on is left alone)

One small file a league, so a phone makes one read:

  {"v": 1, "lg", "at": the day it was made, "y": the season to come, "n": what its first games are called, "from": when the first one starts ("" with no draw up yet),
   "teams": {id: [code, name, short name, crest, colour]}, "new": [sides that weren't in it last season], "gone": [ones that were],
   "grounds": [name], "g": [[id, start, round, home, away, ground, what else]], "moved": [[player, name, from, to, position, games last season]],
   "left": [[player, name, from, position, games last season, how]], "checked": the day the ones by hand were gone over,
   "last": {"y", "from", "to", "lad": [{"name", "rows"}] (the ladder as it finished, a row as Form.ladder has it), "fin": [[id, date, home, away, home score, away score, what it was]],
            "rep": State of Origin's the same way, "cols", "min": games before an average counts, "men": [[player, name, side, position, games, then a total for each of cols]],
            "let": {"pos", "of": {stat: {side: [games, what it let in a game in each position]}}}}}

A game's start is ESPN's, as it is everywhere else in the app, unless ESPN's can't be right: two games on one ground at the same minute (the 2027 Las Vegas games, both down for
midnight in New York). Then it's Fixture Download's. A start with no time in it ("2027-07-05") is a week that's known and nothing more: the two don't agree on the day, or a round's
games are all down for the same minute, which is how both of them hold a place for a round that hasn't been timed. What else: 1 neutral ground, 2 State of Origin, 4 no page of its own yet.

Rounds are Fixture Download's (ESPN doesn't number Super Rugby's); the WNBA has none, so its are weeks. Grounds go by Fixture Download too, which has the names on the gate.
Who has moved: a man on a side's list for the new season at ESPN who wasn't on its list for the last one and last played for somebody else. That's the NRL alone, with the ones ESPN hasn't
caught up with put in by hand. ESPN's AFL lists are every player a club has ever had, so the AFL's are all by hand (BY_HAND): the trades and free agents.
The numbers are added up the way the Teams tab and the try map add them up, off the same files, so they say the same thing."""
import argparse, collections, datetime, gzip, json, os, re, sys, time, urllib.error, urllib.request

UA, OWN = "LivePropTracker/4.2.1 (personal use)", "Overline/8.6.43 (https://overlinestats.com/)"
S, CORE = "https://site.api.espn.com/apis/site/v2/sports/", "https://sports.core.api.espn.com/v2/sports/"
FD, TS = "https://fixturedownload.com/feed/json/", "https://www.thesportsdb.com/api/v1/json/123/"
LOGO = "https://a.espncdn.com/i/teamlogos/"
UTC = datetime.timezone.utc
# what each league has. espn: its place there; fd: its file at Fixture Download; tsdb: TheSportsDB's number for it; men: the numbers people bet on, in the files we keep
LEAGUES = {
    "nrl": {"espn": "rugby-league/3", "fd": "nrl-%d", "men": "TRY,TA,LB,MR,TK,PTS", "let": "TRY,MR,TK", "pos": "LW LC SR HV FB HK MF RC RW IN", "table": 1, "squads": 1},
    "afl": {"espn": "australian-football/afl", "fd": "afl-%d", "men": "D,G,M,T,TC,K,HB,HO", "let": "G,D,M,T", "pos": "KF GF MID WNG RUC DEF", "table": 1},
    "superrugby": {"espn": "rugby/242041", "fd": "super-rugby-pacific-%d", "men": "TRY,PTS", "table": 1},
    "wnba": {"espn": "basketball/wnba", "men": "PTS,REB,AST,3PM,STL,BLK,PRA", "table": 1},
    "nrlw": {"men": "TRY,TA,LB,MR,TK,PTS", "let": "TRY,MR,TK", "pos": "LW LC SR HV FB HK MF RC RW IN"},
    "aflw": {"fd": "aflw-%d"},
    "superleague": {"tsdb": 4415},
    "rugby": {"fd": "6-nations-%d", "comp": "Six Nations", "espn": "rugby/164205", "espn_comp": "World Cup"},
    "rlint": {},
}
# Fixture Download's names for sides ESPN or the site's files call something else
SAME = {"actbrumbies": "brumbies", "nswwaratahs": "newsouthwaleswaratahs", "kangaroos": "northmelbourne", "unitedstatesofamerica": "usa"}
# where a ground is, when its own name doesn't say and it isn't at home
PLACE = {"Allegiant Stadium": "Allegiant Stadium, Las Vegas"}
# the NRL's newest side, which ESPN has as "Bears" and "PERTH" with no colour
NEW_SIDES = {"nrl": {"289856": ["PER", "Bears", "Bears", LOGO + "rugby/teams/500/289856.png", "c8202e"]}}
# the movers put in by hand: [who, from, to]. The AFL's are October 2026's trades and free agents, as two news sites had them on 27 December and each of them at the club we last had him playing for; anybody
# picked up since isn't in it. The NRL's are the ones ESPN's lists for 2027 hadn't got yet or had wrong when they were gone over against what's been reported (27 Dec 2026: 55 of ESPN's 57 were right; it had
# Jett Cleary at the Knights, and he's gone back to Penrith). One here goes over ESPN's; one with no "to" is left out. Do both again each December
BY_HAND = {"afl": {2027: [["1361", "11", "16"], ["1534", "5", "13"], ["13552", "11", "2"], ["1451", "15", "7"], ["1304", "2", "3"], ["37", "2", "3"], ["13484", "13", "2"], ["1157", "4", "5"], ["13511", "5", "2"], ["13767", "9", "17"],
                          ["706", "8", "9"], ["1496", "13", "10"], ["13695", "13", "10"], ["1151", "7", "6"], ["13606", "11", "18"], ["1173", "10", "13"], ["1292", "13", "6"], ["13447", "9", "6"], ["766", "18", "14"], ["222", "14", "16"],
                          ["739", "16", "14"], ["1457", "1", "12"], ["545", "8", "17"], ["440", "17", "10"], ["459", "16", "13"], ["1200", "15", "6"], ["1122", "4", "9"], ["86", "8", "14"], ["139", "11", "17"], ["1213", "8", "12"],
                          ["89", "8", "18"], ["75", "4", "15"], ["1434", "12", "5"], ["13411", "16", "5"], ["13437", "17", "9"], ["765", "11", "5"], ["1553", "14", "4"], ["13516", "18", "7"], ["1603", "13", "18"], ["1034", "1", "16"]]},
           "nrl": {2027: [["326653", "289201", "289199"], ["297208", "289196", ""], ["289614", "289207", "289195"], ["307421", "289207", "289195"], ["299198", "289194", "289195"], ["290127", "289201", "289195"], ["296006", "289208", "289195"],
                          ["305527", "289200", "289856"], ["296011", "289206", "289204"], ["301379", "289207", "289194"], ["305433", "289205", "289199"],
                          ["325887", "289206", "289208"], ["290303", "289194", "289200"]]}}
# the ones who've left the league altogether, by how: r retired, d delisted, s to the Super League, u to rugby union, x gone from his club with nothing said about where. Nobody's lists take them off (ESPN had
# Mark Nawaqanitawase at the Roosters for 2027 after he'd gone to Japan), so they're by hand too: the ones nrl.com's signings tracker and afl.com.au's ins and outs had gone on 30 December 2026, each of them on
# no club's 2027 list at a second site. The AFL's last ten above came from the same: delisted, and picked up by somebody else. CHECKED is the day it was all gone over. Do it again each December
LEFT = {"nrl": {2027: {"r": "294478 289785 289924 290112 291876 291846 289704 291849 290351", "s": "289654 294444 289927 291787 289668 291816 289932 299200 297213 294734 290960 294483 290086 297210 297241 295494 294465 291857 302002 294477", "u": "306874 289935", "x": "289928 289781 290353 326222 304594 299289 289737"}},
        "afl": {2027: {"r": "1104 835 449 874 422 255 784 4 126 123 822 40 1062 454 138 796 619", "d": "1521 864 13387 1046 1539 1454 1412 1394 1316 1121 1387 13551 13478 474 13558 13442 13441 13399 1299 1422 13504 1302 1113 777 254 13673 13501 13487 1255 1149 1142 1493 1472 13771 13662 13528 13492 13424 1064 1030 172 1452 13634 13408"}}}
CHECKED = {2027: "2026-12-30"}


SLOWED = []


def slow(e, url):
    """asked too often (429): wait as long as it says, or a bit over a minute, and go again. Once a run for each of them: a second no is a no"""
    who, said = url.split("/")[2], (e.headers or {}).get("Retry-After") or ""
    wait = int(said) + 2 if said.isdigit() else 70
    if e.code != 429 or who in SLOWED or wait > 300: return False
    SLOWED.append(who); print("%s says slow down: waiting %d seconds" % (who, wait), flush=True); time.sleep(wait)
    return True


def get(url, ua, tries=3):
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "application/json", "Accept-Encoding": "gzip"}), timeout=60) as r:
                b = r.read()
                return json.loads(gzip.decompress(b) if r.headers.get("content-encoding") == "gzip" else b)
        except urllib.error.HTTPError as e:
            if slow(e, url): return get(url, ua, tries)
            if e.code in (403, 429): sys.exit("%s says %d: stopping" % (url.split("/")[2], e.code))
            if e.code in (400, 404): return None
        except Exception: pass
        time.sleep(2 * (n + 1))
    return None


def saved(folder):
    """the same reads from (and into) a folder, for a check or a second go"""
    net = get
    def read(url, ua, tries=3):
        f = os.path.join(folder, re.sub(r"[^A-Za-z0-9]+", "_", url.split("//")[1])[:150] + ".json")
        if os.path.exists(f): return json.load(open(f, encoding="utf-8"))
        time.sleep(1.5 if ua == OWN else .4)
        d = net(url, ua, tries); os.makedirs(folder, exist_ok=True); json.dump(d, open(f, "w", encoding="utf-8")); return d
    return read


def when(s):
    d = datetime.datetime.fromisoformat(str(s).strip().replace(" ", "T").replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def iso(d): return d.astimezone(UTC).strftime("%Y-%m-%dT%H:%MZ")
def key(n): k = re.sub(r"[^a-z]", "", str(n).lower()); return SAME.get(k, k)
def num(x):
    try: return float(x)
    except (TypeError, ValueError): return 0.0
def whole(x): return int(x) if x == int(x) else round(x, 3)


# ---- the draw ----
def espn_games(d):
    """{id: a game} off a scoreboard"""
    out = {}
    for e in (d or {}).get("events", []):
        c = e["competitions"][0]; side = {x.get("homeAway"): x for x in c.get("competitors", [])}
        if "home" not in side or "away" not in side: continue
        t = e["status"]["type"]
        if re.search("POSTPONED|CANCEL|ABANDON", (t.get("name") or "").upper()): continue
        out[str(e["id"])] = {"id": str(e["id"]), "at": when(e["date"]), "timed": c.get("timeValid") is not False, "home": side["home"]["team"], "away": side["away"]["team"], "neutral": bool(c.get("neutralSite")),
                             "ground": (c.get("venue") or {}).get("fullName") or "", "city": ((c.get("venue") or {}).get("address") or {}).get("city") or "", "round": (e.get("week") or {}).get("number") if isinstance(e.get("week"), dict) else None,
                             "kind": (e.get("season") or {}).get("type"), "slug": (e.get("season") or {}).get("slug") or "", "over": bool(t.get("completed")), "score": (side["home"].get("score"), side["away"].get("score")),
                             "note": ((c.get("notes") or [{}])[0] or {}).get("headline") or ""}
    return out


def pair(games, rows):
    """{ESPN's id: Fixture Download's row}, by the two sides and whichever of their games is nearest in time; and the rows ESPN hasn't got"""
    by, left, used = {}, [], set()
    for m in rows:
        if not m.get("HomeTeam") or not m.get("AwayTeam"): continue
        at = when(m["DateUtc"])
        L = sorted((abs((g["at"] - at).total_seconds()), i) for i, g in games.items() if i not in used and key(g["home"]["displayName"]) == key(m["HomeTeam"]) and key(g["away"]["displayName"]) == key(m["AwayTeam"]))
        if L: used.add(L[0][1]); by[L[0][1]] = m
        else: left.append(m)
    return by, left


def starts(games, by):
    """{id: (start, is the time known)}: ESPN's, but for one that can't be right, and none for a round that hasn't been timed"""
    out, ground, minute = {}, collections.Counter(), collections.Counter()
    for g in games.values():
        if g["ground"]: ground[(g["at"], g["ground"])] += 1
        minute[(g["round"] if g["round"] is not None else iso(g["at"])[:10], g["at"])] += 1
    unset = set()
    for i, g in games.items():
        fd = when(by[i]["DateUtc"]) if i in by else None
        far = abs((fd - g["at"]).total_seconds()) / 3600 if fd else 0
        # (four games at once isn't a round the NRL or the AFL has ever played: it's a place held. The WNBA's last day is, so it goes by ESPN's own word for it)
        if not g["timed"] or far >= 20 or i in by and minute[(g["round"], g["at"])] >= 4: unset.add(g["round"] if g["round"] is not None else i)
        twice = g["ground"] and ground[(g["at"], g["ground"])] > 1
        out[i] = (fd if twice and fd and far < 20 else g["at"], True)
    return {i: (at, (games[i]["round"] if games[i]["round"] is not None else i) not in unset) for i, (at, _) in out.items()}


def monday(d):
    """the Monday of a week, by the clock in Sydney (near enough: ten hours on)"""
    x = (d + datetime.timedelta(hours=10)).date()
    return x - datetime.timedelta(days=x.weekday())


def look(lg, t, kept):
    """[code, name, short name, crest, colour] for a side: the one the site's file has, else ESPN's"""
    i = str(t["id"])
    if i in kept: return kept[i]
    if i in NEW_SIDES.get(lg, {}): return NEW_SIDES[lg][i]
    logo = t.get("logo") or next((x["href"] for x in t.get("logos") or []), "") or ""
    return [t.get("abbreviation") or "", t["displayName"], t.get("shortDisplayName") or t["displayName"], logo, t.get("color") or ""]


def draw(lg, cfg, year, read, kept, now):
    """the season's games as rows, with the sides and the grounds in them: {"g", "teams", "grounds"}, or None when nothing's up"""
    games, teams, grounds, rows = {}, {}, [], []
    def at_ground(n):
        n = PLACE.get(n, n)
        if n and n not in grounds: grounds.append(n)
        return grounds.index(n) if n else -1
    if cfg.get("espn"): games = espn_games(read(S + cfg["espn"] + "/scoreboard?dates=%d&limit=1000" % year, UA))
    games = {i: g for i, g in games.items() if not (lg in ("afl", "wnba") and g["kind"] != 2) and str(g["home"]["id"]) not in ("-1", "-2") and str(g["away"]["id"]) not in ("-1", "-2")}
    fd = [m for m in (read(FD + cfg["fd"] % year, OWN) or [])] if cfg.get("fd") else []
    comp = cfg.get("comp")
    if comp:
        # a national side's games are a competition's, each with its own name: Fixture Download has the one, ESPN the other
        ids = {key(v[1]): i for i, v in kept.items()}
        for m in fd:
            h, a = ids.get(key(m["HomeTeam"])), ids.get(key(m["AwayTeam"]))
            if not h or not a: continue
            for i in (h, a): teams[i] = kept[i]
            rows.append(["", iso(when(m["DateUtc"])), comp, h, a, at_ground(m.get("Location") or ""), 4])
        for i, g in games.items():
            for t in (g["home"], g["away"]): teams[str(t["id"])] = look(lg, t, kept)
            rows.append([i, iso(g["at"]), cfg["espn_comp"], str(g["home"]["id"]), str(g["away"]["id"]), at_ground(g["ground"]), 1])
    elif games:
        by, _ = pair(games, fd); t0 = starts(games, by)
        for i, g in games.items():
            for t in (g["home"], g["away"]): teams[str(t["id"])] = look(lg, t, kept)
            at, known = t0[i]; m = by.get(i)
            rep = lg == "nrl" and {str(g["home"]["id"]), str(g["away"]["id"])} == {"289317", "289318"}
            r = m["RoundNumber"] if m else g["round"]
            rows.append([i, iso(at) if known else monday(at).isoformat(), "Origin" if rep else r, str(g["home"]["id"]), str(g["away"]["id"]), at_ground((m or {}).get("Location") or g["ground"]), (1 if g["neutral"] else 0) + (2 if rep else 0)])
        if lg == "wnba":
            first = monday(min(when(r[1]) for r in rows))
            for r in rows: r[2] = (monday(when(r[1])) - first).days // 7 + 1
    elif fd:
        # the AFLW: Fixture Download's alone, with the AFL's numbers for the sides
        ids = {key(v[1]): i for i, v in kept.items()}
        L = sorted(fd, key=lambda m: m["DateUtc"])
        for k, m in enumerate(L):
            h, a = ids.get(key(m["HomeTeam"])), ids.get(key(m["AwayTeam"]))
            if not h or not a: continue
            for i in (h, a): teams[i] = kept[i]
            rows.append(["%d%03d" % (year, m["MatchNumber"]), iso(when(m["DateUtc"])), m["RoundNumber"], h, a, at_ground(m.get("Location") or ""), 0])
    if cfg.get("tsdb"):
        # (a request a round, and it says 429 past a few of them: 45 in a go, 28 of those for the season that's over, had it turn the job away on 28 December 2026. What's up is kept, and a
        # fifth of the rounds are asked about each day, with any in the next three weeks and the first one that isn't up yet)
        had = cfg.get("was") or {}; had = had if had.get("y") == year else {}; old, page = collections.defaultdict(list), lambda i: 0 if i in cfg.get("have", ()) else 4
        for g in had.get("g") or []: old[g[2]].append(g)
        soon = iso(now + datetime.timedelta(days=21))
        for r in range(1, 31):
            L = [] if r in old and min(g[1] for g in old[r]) > soon and (r + now.toordinal()) % 5 else (read(TS + "eventsround.php?id=%d&r=%d&s=%d" % (cfg["tsdb"], r, year), OWN) or {}).get("events") or []
            if not L and r in old:
                for g in old[r]:
                    for i in (g[3], g[4]): teams[i] = had["teams"][i]
                    rows.append(g[:5] + [at_ground(had["grounds"][g[5]]) if g[5] >= 0 else -1, page(g[0])])
                continue
            if not L and r > 2: break
            for e in L:
                if e.get("strPostponed") == "yes": continue
                for side in ("Home", "Away"):
                    i = str(e["id%sTeam" % side]); teams[i] = kept.get(i) or [SL.get(i, [e["str%sTeam" % side][:3].upper()])[0], SL.get(i, ["", e["str%sTeam" % side]])[1], SL.get(i, ["", "", e["str%sTeam" % side]])[2], (e.get("str%sTeamBadge" % side) or "") + "/small", SL.get(i, ["", "", "", ""])[3]]
                # (the app has a page for the round or two that's in its own file)
                rows.append([str(e["idEvent"]), iso(when(e["dateEvent"] + "T" + (e.get("strTime") or "19:00")[:5] + "Z")), r, str(e["idHomeTeam"]), str(e["idAwayTeam"]), at_ground(e.get("strVenue") or ""), page(str(e["idEvent"]))])
    if not rows: return None
    rows.sort(key=lambda r: (r[1] if len(r[1]) > 10 else r[1] + "T00:00Z", r[0]))
    if cfg.get("tsdb"):
        # (numbered as they come up in the draw, whichever day each round was read: nothing new makes the same file)
        order = list(dict.fromkeys(r[5] for r in rows if r[5] >= 0)); grounds = [grounds[k] for k in order]
        for r in rows: r[5] = order.index(r[5]) if r[5] >= 0 else -1
    return {"g": rows, "teams": teams, "grounds": grounds}


# the Super League's clubs as people know them, by TheSportsDB's number (rugby_hist.py's)
SL = {x.split(":")[0]: x.split(":")[1:] for x in "135219:WAK:Wakefield Trinity:Wakefield:c8102e|135215:HKR:Hull KR:Hull KR:c8102e|135220:WAR:Warrington Wolves:Warrington:1f5fb5|135212:CAT:Catalans Dragons:Catalans:c8102e|135214:HFC:Hull FC:Hull FC:3a3f46|135222:WIG:Wigan Warriors:Wigan:b3122b|135217:SAL:Salford Red Devils:Salford:c8102e|135216:LEE:Leeds Rhinos:Leeds:1f4fa8|135211:CAS:Castleford Tigers:Castleford:f39200|135218:STH:St Helens:St Helens:d8232a|137396:LEI:Leigh Leopards:Leigh:d2202f|135213:HUD:Huddersfield Giants:Huddersfield:7b1e3a|137398:BRA:Bradford Bulls:Bradford:b5121b|137541:YOR:York Knights:York:f2a900|137395:TOU:Toulouse Olympique:Toulouse:3b7dd8|136790:LON:London Broncos:London:26307c".split("|")}


# ---- last season ----
def espn_table(lg, cfg, year, read, kept):
    """the ladder as it finished, a row as Form.ladderGroups has it"""
    out = []
    def walk(d, deep):
        st = d.get("standings") or {}; rows = []
        for e in st.get("entries") or []:
            t, v = e["team"], {x.get("name"): str(x.get("displayValue") or "") for x in e.get("stats") or []}
            i, k = str(t["id"]), look(lg, dict(t, logo=(t.get("logos") or [{}])[0].get("href", "")), kept)
            r = {"id": i, "a": k[0], "n": k[1], "s": k[2], "l": k[3]}
            def put(name, *of):
                for x in of:
                    if v.get(x): r[name] = v[x]; return
            put("gp", "gamesPlayed"); put("w", "wins", "gamesWon"); put("x", "losses", "gamesLost"); put("d", "ties", "gamesDrawn"); put("df", "pointDifferential", "pointsDifference")
            if lg != "wnba": put("pts", "points")
            put("pct", "percentage") if lg == "afl" else put("pct", "winPercent") if lg == "wnba" else None
            if lg == "afl" and r.get("pct"): r["pct"] = "%g" % round(num(r["pct"]), 1)
            if lg == "wnba": put("ten", "Last Ten Games")
            f = v.get("form") or (v.get("overall") if lg in ("nrl", "superrugby") else "")
            if f and re.fullmatch("[WLD]+", f): r["fm"] = f[:5]
            rows.append((num(v.get("rank") or v.get("playoffSeed") or 999), r))
        if rows: out.append({"name": (d.get("name") or "") if deep else "", "rows": [r for _, r in sorted(rows, key=lambda x: x[0])]})
        for c in d.get("children") or []: walk(c, deep + 1)
    walk(read("https://site.api.espn.com/apis/v2/sports/" + cfg["espn"] + "/standings?season=%d" % year, UA) or {}, 0)
    if len(out) == 1: out[0]["name"] = ""
    return out


def our_table(lg, games, kept):
    """the ones ESPN hasn't got, added up as Form.ownLadder does: two points a win, or four with the percentage"""
    rec, aussie = {}, lg == "aflw"
    for g in sorted(games, key=lambda g: g[1], reverse=True):
        if not str(g[7]).startswith("Round "): continue
        for i, us, them in ((g[3], g[5], g[6]), (g[4], g[6], g[5])):
            n = rec.setdefault(i, [0, 0, 0, 0, 0, 0, ""]); n[0] += 1; n[1 if us > them else 2 if us < them else 3] += 1; n[4] += us; n[5] += them
            if len(n[6]) < 5: n[6] += "W" if us > them else "L" if us < them else "D"
    rows = []
    for i, n in rec.items():
        k, pts, pct = kept[i], (2 * n[1] + n[3]) * (2 if aussie else 1), 100.0 * n[4] / n[5] if n[5] else 0
        r = {"id": i, "a": k[0], "n": k[1], "s": k[2], "l": k[3], "gp": str(n[0]), "w": str(n[1]), "x": str(n[2]), "d": str(n[3]), "df": "%+d" % (n[4] - n[5]) if n[4] != n[5] else "0", "fm": n[6], "pts": str(pts)}
        if aussie: r["pct"] = "%g" % round(pct, 1)
        rows.append((-(pts * 1e4 + (pct if aussie else n[4] - n[5])), r))
    return [{"name": "", "rows": [r for _, r in sorted(rows, key=lambda x: x[0])]}] if rows else []


def finals(lg, rows):
    """[id, date, home, away, home score, away score, what it was], oldest first, the last one the decider. The NRL's and the AFL's weeks go by how many are left"""
    rows = sorted(rows, key=lambda g: g[1]); n = len(rows)
    if lg in ("nrl", "afl"):
        for k, g in enumerate(rows):
            left = n - 1 - k
            g[6] = "Grand final" if not left else "Preliminary final" if left < 3 else "Semi-final" if left < 5 else "Finals week one" if left < 9 else "Wildcard"
    return rows


def leaders(men, cols):
    """the ones worth keeping: the first twenty in each number, in all and a game (once he's played enough for that to mean something)"""
    least = max(3, round(max([m[4] for m in men] or [0]) * .4)); keep = set()
    for c in range(len(cols)):
        for each in (0, 1):
            L = [m for m in men if m[5 + c] > 0 and (not each or m[4] >= least)]
            L.sort(key=lambda m: (-(m[5 + c] / m[4] if each else m[5 + c]), m[0]))
            keep.update(m[0] for m in L[:20])
    return least, sorted((m for m in men if m[0] in keep), key=lambda m: m[0])


def let_in(store, cfg, lg, skip):
    """what each side let in a game in each position, over the games the matchups go by (Dvp.tries' map, and a matchup's own table)"""
    cols, pos = store["cols"].split(","), cfg["pos"].split()
    games = [g for g in store["games"] if g["id"] not in skip]
    # a player counts in the position he's played most (Dvp.flMain), but in league in the one he had that day
    main = {}
    if lg == "afl":
        n = collections.defaultdict(collections.Counter)
        for g in games:
            for r in g["r"]: n[r[0]][r[2]] += 1
        main = {p: c.most_common(1)[0][0] for p, c in n.items()}
    out = {}
    for stat in cfg["let"].split(","):
        at, T = 3 + cols.index(stat), collections.defaultdict(lambda: [0] + [0.0] * len(pos))
        for g in games:
            for s in (g["h"], g["a"]): T[s][0] += 1
            for r in g["r"]:
                b = main.get(r[0], r[2])
                if b in pos and r[at] > 0: T[g["a"] if r[1] else g["h"]][1 + pos.index(b)] += r[at]
        out[stat] = {s: [v[0]] + [whole(round(x / v[0], 2)) for x in v[1:]] for s, v in T.items() if v[0] >= 4}
    return {"pos": cfg["pos"], "of": out}


def last_season(lg, cfg, year, site, read, hist, kept):
    """how it finished, from the files the site has (and ESPN's table and finals, for the ones ESPN has)"""
    f = lambda p: json.load(open(os.path.join(site, p), encoding="utf-8")) if os.path.exists(os.path.join(site, p)) else None
    out, men, cols = {"y": year}, [], cfg.get("men", "").split(",") if cfg.get("men") else []
    ORI = ("289317", "289318") if lg == "nrl" else ("9272", "9273") if lg == "nrlw" else ()
    fin, rep, days, tot = [], [], [], {}
    if hist:
        games = [g for g in hist["games"] if g[2] == year]
        if not games: return None
        rep_ = lambda g: g[3] in ORI and g[4] in ORI
        club = [g for g in games if not rep_(g)]
        days = [g[1][:10] for g in club if str(g[7]).startswith("Round")] + [g[1][:10] for g in club]
        rep = [[g[0], g[1], g[3], g[4], g[5], g[6], "Origin"] for g in games if rep_(g)]
        fin = [[g[0], g[1], g[3], g[4], g[5], g[6], g[7]] for g in club if not str(g[7]).startswith("Round")]
        out["lad"] = our_table(lg, club, kept) if not cfg.get("table") else espn_table(lg, cfg, year, read, kept)
        hc = hist["cols"].split(",") if hist.get("cols") else []
        for g in club:
            for r in g[8] or []:
                bare = len(r) == 5 and len(hc) > 2
                v = {"TRY": r[3], "PTS": r[4]} if bare else {c: r[3 + k] for k, c in enumerate(hc)} if len(r) > 3 else None
                if v is None: continue
                t = tot.setdefault(r[0], ["", 0, [0] * len(cols)]); t[0] = g[3] if r[1] else g[4]; t[1] += 1
                for k, c in enumerate(cols): t[2][k] += max(0, v.get(c, 0))
        for p, t in tot.items():
            n = hist["names"].get(p) or ["", "", "", ""]
            if n[0]: men.append([p, n[0], t[0], n[2], t[1]] + [whole(x) for x in t[2]])
    elif lg == "afl":
        old = espn_games(read(S + cfg["espn"] + "/scoreboard?dates=%d&limit=1000" % year, UA)); store = f("dvp/afl.json")
        real = {i: g for i, g in old.items() if g["over"] and g["kind"] in (2, 3)}
        if not real: return None
        days = [iso(g["at"])[:10] for g in real.values()]
        fin = [[i, iso(g["at"]), str(g["home"]["id"]), str(g["away"]["id"]), int(num(g["score"][0])), int(num(g["score"][1])), ""] for i, g in real.items() if g["kind"] == 3]
        out["lad"], sc, pos = espn_table(lg, cfg, year, read, kept), store["cols"].split(","), collections.defaultdict(collections.Counter)
        for g in sorted(store["games"], key=lambda g: g["d"]):
            # (the practice matches before the season are in ESPN's list and the matchups' store: they aren't the season)
            if g["id"] not in real: continue
            for r in g["r"]:
                t = tot.setdefault(r[0], ["", 0, [0] * len(cols)]); t[0] = g["h"] if r[1] else g["a"]; t[1] += 1; pos[r[0]][r[2]] += 1
                for k, c in enumerate(cols): t[2][k] += r[3 + sc.index(c)]
        men = [[p, store["names"][p][0], t[0], pos[p].most_common(1)[0][0], t[1]] + [whole(x) for x in t[2]] for p, t in tot.items() if p in store["names"]]
    elif lg == "wnba":
        old = espn_games(read(S + cfg["espn"] + "/scoreboard?dates=%d&limit=1000" % year, UA))
        real = {i: g for i, g in old.items() if g["over"] and g["kind"] in (2, 3)}
        if not real: return None
        days = [iso(g["at"])[:10] for g in real.values()]; post = sorted((g for g in real.values() if g["kind"] == 3), key=lambda g: g["at"])
        # the Finals: the games between the last two standing
        two = {str(post[-1]["home"]["id"]), str(post[-1]["away"]["id"])} if post else set()
        fin = [[g["id"], iso(g["at"]), str(g["home"]["id"]), str(g["away"]["id"]), int(num(g["score"][0])), int(num(g["score"][1])), "Finals"] for g in post if {str(g["home"]["id"]), str(g["away"]["id"])} == two]
        out["lad"] = espn_table(lg, cfg, year, read, kept)
        # (the regular season's numbers, as the Teams tab has them: ESPN's playoffs are a season of their own)
        season = {g["id"] for g in real.values() if g["kind"] == 2}; tot = {}
        for t in {str(x["id"]) for g in real.values() for x in (g["home"], g["away"])}:
            d = f("form/wnba/%s.json" % t)
            if not d: continue
            c = d["c"]["b"].split(",")
            for p, said in d["p"].items():
                n = (d["m"].get(p) or "|||").split("|")
                for row in said.split("|", 1)[1].split(";"):
                    v = row.split(" "); g = d["g"][int(v[0])].split(",") if v[0].isdigit() else ["", ""]
                    if g[0] not in season: continue
                    x = {k: num(q) for k, q in zip(c, v[1:])}
                    if x.get("MIN", 0) <= 0: continue
                    x["PRA"] = x["PTS"] + x["REB"] + x["AST"]
                    q = tot.setdefault(p, [n[0], t, n[3], {}, [0.0] * len(cols)])
                    if g[0] in q[3]: continue
                    q[3][g[0]] = 1
                    for k, s in enumerate(cols): q[4][k] += x.get(s, 0)
        men = [[p, q[0], q[1], q[2], len(q[3])] + [whole(x) for x in q[4]] for p, q in tot.items() if q[0]]
    else: return None
    if not out.get("lad"): return None
    out.update({"from": min(days), "to": max(days), "fin": finals(lg, fin)})
    if rep: out["rep"] = sorted(rep, key=lambda g: g[1])
    out["_who"] = {m[0]: m[1:5] for m in men}          # (everybody: his name, the side he last played for, his position, his games)
    if men: out["cols"] = ",".join(cols); out["min"], out["men"] = leaders(men, cols)
    if cfg.get("let"):
        store = f("dvp/%s.json" % lg)
        if store:
            pre = set() if lg != "afl" else {g["id"] for g in store["games"]} - set(real)
            old = {g["id"] for g in store["games"] if g["d"][:4] != str(year)} if lg == "nrlw" else set()
            out["let"] = let_in(store, cfg, lg, pre | old)
    return out


# ---- who has moved ----
def movers(now, before, last):
    """[[player, from, to]]: now and before are {side: its list for the new season, for the last one}, last {player: the side he last played for}. A man still on his old side's list
    as well (ESPN doesn't always take him off) has moved all the same; one on two new lists is left alone, and so is everybody at a side whose list isn't up"""
    at = collections.defaultdict(list)
    for t, L in now.items():
        for p in L:
            if last.get(p) and t != last[p] and p not in before.get(t, ()): at[p].append(t)
    return [[p, last[p], t[0]] for p, t in sorted(at.items()) if len(t) == 1]


def espn_squads(cfg, year, ids, read):
    out = {}
    for t in ids:
        d = read(CORE + cfg["espn"].replace("/", "/leagues/", 1) + "/seasons/%d/teams/%s/athletes?limit=200" % (year, t), UA) or {}
        out[t] = [m.group(1) for x in d.get("items", []) for m in [re.search(r"athletes/(\d+)", x.get("$ref", ""))] if m]
    return out


# ---- the lot ----
def make(lg, site, read, now):
    """one league's file, or None: it's on (a game in the last fortnight and another in the next), or there's nothing to say about it"""
    cfg = dict(LEAGUES[lg]); p = os.path.join(site, "hist", lg + ".json"); hist = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None
    if cfg.get("tsdb"):
        up = os.path.join(site, "season", lg + ".json")
        cfg["have"] = {x[0] for x in (hist or {}).get("next", [])}; cfg["was"] = json.load(open(up, encoding="utf-8")) if os.path.exists(up) else None
    kept = dict((hist or {}).get("teams") or {}); kept.update({i: v for i, v in NEW_SIDES.get(lg, {}).items() if i not in kept})
    for y in (now.year, now.year + 1):
        # (nothing's left of this year's once the next game there is belongs to the one after)
        if cfg.get("tsdb") and (hist or {}).get("next") and all(x[2] > y for x in hist["next"]): continue
        d = draw(lg, cfg, y, read, kept, now)
        if d and any((when(r[1]) if len(r[1]) > 10 else when(r[1] + "T00:00Z")) > now for r in d["g"]): break
        d = None
    stamp = iso(now)
    past = sorted(g[1] for g in (hist or {}).get("games", []) if g[1] <= stamp)
    if d:
        if lg == "rugby": d["g"] = [r for r in d["g"] if r[1] > stamp]
        first = d["g"][0][1]; gone = past[-1] if past else ""
        if first <= stamp[:len(first)]: print("%s: its season's on, left as it is" % lg); return None
        if gone and (when(first if len(first) > 10 else first + "T00:00Z") - now).days < 14 and (now - when(gone)).days < 14: print("%s: it's on, left as it is" % lg); return None
    elif past and (now - when(past[-1])).days < 14: print("%s: it's on, left as it is" % lg); return None
    out = {"v": 1, "lg": lg, "at": stamp[:10], "y": y if d else (int(past[-1][:4]) + 1 if past else now.year + 1), "from": d["g"][0][1] if d else ""}
    out["n"] = "" if not d else d["g"][0][2] if isinstance(d["g"][0][2], str) and d["g"][0][2] != "Origin" else "Round 1" if lg != "wnba" else "its first game"
    if d: out.update(d)
    # (a national side has no season: its table is the last two years', which Teams has already)
    L = last_season(lg, cfg, out["y"] - 1, site, read, hist, kept) if lg not in ("rugby", "rlint") else None
    who = L.pop("_who") if L else {}
    if L:
        sides = {r["id"] for g in L["lad"] for r in g["rows"]}
        if d:
            now_ = {t for r in d["g"] for t in (r[3], r[4]) if not r[6] & 2}
            out["new"], out["gone"] = sorted(now_ - sides), sorted(sides - now_)
        else: out["teams"] = {i: kept[i] for i in sorted(sides) if i in kept}
        for g in L["lad"]:
            for r in g["rows"]: out["teams"].setdefault(r["id"], kept.get(r["id"]) or [r["a"], r["n"], r["s"], r["l"], ""])
        for g in L.get("rep", []):
            for t in (g[2], g[3]): out["teams"].setdefault(t, kept[t])
        if d and not out["new"]: out.pop("new")
        if d and not out["gone"]: out.pop("gone")
        out["last"] = L
        if d and cfg.get("squads"):
            ids = sorted(now_); a, b = espn_squads(cfg, out["y"], ids, read), espn_squads(cfg, out["y"] - 1, ids, read)
            out["moved"] = [[p, who[p][0], f, t, who[p][2], who[p][3]] for p, f, t in movers(a, b, {p: w[1] for p, w in who.items()})]
            out["lists"] = [t for t in ids if not a[t]]          # (whose list isn't up)
        for p, f, t in BY_HAND.get(lg, {}).get(out["y"], []):
            w = who.get(p); out["moved"] = [m for m in out.get("moved") or [] if m[0] != p]
            if w and w[1] == f and t: out["moved"].append([p, w[0], f, t, w[2], w[3]])
        if out.get("moved") and not cfg.get("squads"): out["some"] = 1      # (there are more than these)
        gone = LEFT.get(lg, {}).get(out["y"], {}); at = {m[0] for m in out.get("moved") or []}
        if gone:
            out["left"] = [[p, who[p][0], who[p][1], who[p][2], who[p][3], k] for k, L_ in gone.items() for p in L_.split() if p in who and p not in at]
            out["checked"] = CHECKED[out["y"]]
    elif not d: print("%s: nothing up, and nothing kept" % lg); return None
    return out


def right(d):
    """what has to hold before a file goes out"""
    bad = []
    if d["from"]:
        rounds = collections.defaultdict(collections.Counter)
        for g in d["g"]:
            if g[3] not in d["teams"] or g[4] not in d["teams"] or g[3] == g[4]: bad.append("a side that isn't there: %s" % g[0])
            for t in (g[3], g[4]): rounds[g[2]][t] += 1
        if d["lg"] not in ("wnba", "rugby", "superleague"):
            for r, c in rounds.items():
                if r != "Origin" and max(c.values()) > 1: bad.append("round %s has a side in it twice" % r)
        at = collections.Counter((g[1], g[5]) for g in d["g"] if len(g[1]) > 10 and g[5] >= 0)
        if any(n > 1 for n in at.values()): bad.append("two games on one ground at once: %s" % [k for k, n in at.items() if n > 1][:2])
    for m in (d.get("last") or {}).get("men", []):
        if m[2] not in d["teams"]: bad.append("nobody's side: %s" % m[1])
    for m in d.get("moved", []):
        if m[2] == m[3] or m[2] not in d["teams"] or m[3] not in d["teams"]: bad.append("moved nowhere: %s" % m[1])
    both = {m[0] for m in d.get("moved", [])}
    for m in d.get("left", []):
        if m[2] not in d["teams"] or m[0] in both or m[5] not in "rdsux": bad.append("left wrong: %s" % m[1])
    return bad


def short(d, was):
    """what the file that's up has and this one hasn't: a source that answered with half of it (or none) doesn't take the rest away"""
    if not was or was.get("y") != d.get("y"): return []
    n = lambda x, *k: len(x.get(k[0]) or []) if len(k) == 1 else n(x.get(k[0]) or {}, *k[1:])
    return ["%s went from %d to %d" % (" ".join(k), n(was, *k), n(d, *k)) for k in (("g",), ("moved",), ("last", "men"), ("last", "fin"), ("last", "lad")) if n(d, *k) < n(was, *k) * .8]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--site", default=""); ap.add_argument("--update", action="store_true"); ap.add_argument("--only", default="")
    ap.add_argument("--saved", default="", help="a folder to keep what's read in, and read it from after"); ap.add_argument("--now", default=""); o = ap.parse_args()
    site = o.site or o.out; now = when(o.now) if o.now else datetime.datetime.now(UTC); read = saved(o.saved) if o.saved else get; bad = 0
    if read is get:
        def read(url, ua, tries=3): time.sleep(3 if "thesportsdb" in url else 1.5 if ua == OWN else .4); return get(url, ua, tries)
    os.makedirs(os.path.join(o.out, "season"), exist_ok=True)
    for lg in (o.only.split(",") if o.only else LEAGUES):
        # (one source being down doesn't stop the others, and a file that's there stays as it was)
        try: d = make(lg, site, read, now)
        except (SystemExit, Exception) as e: print("%s: %s" % (lg, repr(e)[:200])); bad += 1; continue
        if not d: continue
        f = os.path.join(o.out, "season", lg + ".json"); was = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else None
        wrong = right(d) + short(d, was)
        if wrong: print("%s: not right, left as it was: %s" % (lg, "; ".join(wrong[:4]))); bad += 1; continue
        if was and dict(was, at="") == dict(d, at=""): print("%s: no change" % lg); continue
        with open(f + ".tmp", "w", encoding="utf-8") as x: json.dump(d, x, separators=(",", ":"), ensure_ascii=False)
        os.replace(f + ".tmp", f)
        L = d.get("last") or {}
        print("%s: %s, %d games in the draw, %d in the table, %d players, %d moved, %d KB" % (lg, "first game " + d["from"] if d["from"] else "no draw yet", len(d.get("g", [])), sum(len(g["rows"]) for g in L.get("lad", [])), len(L.get("men", [])), len(d.get("moved", [])), os.path.getsize(f) / 1024))
    if bad: sys.exit("%d couldn't be made this time" % bad)


if __name__ == "__main__": main()
