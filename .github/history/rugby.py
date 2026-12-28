"""Builds the site's history files for the rugby leagues and the AFLW (8.6.27): hist/nrl.json, nrlw.json, rlint.json, rugby.json,
superleague.json and aflw.json; and superrugby.json (8.6.40), two seasons of it, with who scored and no player numbers.

    python3 tools/data/rugby_fetch.py 2023 2026 ; python3 tools/data/cd_fetch.py nrlw 2022 2026 ; python3 tools/data/cd_fetch.py rlint 2023 2026
    python3 tools/data/rugby_hist.py OUT_DIR [--data /home/claude/bt]        (the NRL's box scores for two seasons are fetched if they aren't saved)
    python3 tools/data/rugby_hist.py OUT_DIR --update                        (the site's job: only the games since the files in OUT_DIR)

A side's results, and every player's numbers in them. ESPN has no team schedules or season stats for any of these, and hasn't got
the NRLW or the league internationals at all (those are Champion Data's match files, as Leagues.feed in the app reads them).

{"v": 1, "lg", "to": the last day in it, "cols": what each number is, "teams": {id: [code, name, short name, crest, colour]},
 "names": {player: [name, short name, the position he starts in, his number there, a letter for each of his last ten starts (SPOTS)]},
 "games": [[id, date, season, home, away, home score, away score, round or competition, rows, 1 on neutral ground]]}

Two of them are results alone, as nobody has an open feed of their players: the Super League's, from TheSportsDB's free API (its
public key, 123), and the AFLW's, from Fixture Download's files. So are the league internationals Champion Data hasn't got (the
2025 Pacific championships and Ashes, the 2026 World Cup). Those two files have what's to come as well, "next": [[id, date,
season, home, away, round, ground]].

A row is [player, 1 at home, 1 started, then the cols]. A union Test ESPN has no player numbers for has [player, home, started,
tries, points], which come from its list of who scored. The NRL's file is two seasons; the others have every one there is.
The app adds the games after "to" itself (Form.ownGames, Form.seasonBook)."""
import argparse, collections, datetime, glob, gzip, json, os, re, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

UA, OWN = "LivePropTracker/4.2.1 (personal use)", "Overline/8.6.27 (https://overlinestats.com/)"
ESPN, CD = "https://site.api.espn.com/apis/site/v2/sports/", "https://mc.championdata.com/data/"
COLS = ["TRY", "MR", "TK", "PTS", "TA", "LB", "OL"]
KEYS = {"tries": "TRY", "metres": "MR", "tackles": "TK", "tryAssists": "TA", "cleanBreaks": "LB", "offload": "OL", "conversionGoals": "CG", "penaltyGoals": "PG", "dropGoalsConverted": "DG"}
CD_KEYS = {"tries": "TRY", "runMetres": "MR", "tackles": "TK", "tryAssists": "TA", "lineBreaks": "LB", "offloads": "OL", "conversions": "CG", "penaltyGoals": "PG", "fieldGoals": "DG", "points": "P"}
LOGO = "https://a.espncdn.com/i/teamlogos/"
# the clubs' codes and colours, by ESPN's id (Espn.LOOKS in the app)
NRL = {x.split(":")[0]: x.split(":", 1)[1] for x in "289195:BRI:760135|289197:CBY:00539f|289202:NQL:0b3a7e|289346:DOL:e0242e|289209:SGI:e2231b|289194:PAR:006eb5|289207:NEW:0c4da2|289199:PEN:2a2a2c|289205:SOU:0a6b3d|289198:CBR:95c93d|289204:SYD:e4002b|289196:MAN:6f163d|289203:CRO:00a9d8|289208:MEL:5f259f|289206:GLD:009ddc|289201:WAR:1d4f91|289200:WST:f68b1f|289317:NSW:5cb3e4|289318:QLD:7d1128".split("|")}
CLUBS = {"broncos": "BRI", "bulldogs": "CBY", "cowboys": "NQL", "dolphins": "DOL", "dragons": "SGI", "eels": "PAR", "knights": "NEW", "panthers": "PEN", "rabbitohs": "SOU", "raiders": "CBR", "roosters": "SYD", "sea eagles": "MAN",
         "sharks": "CRO", "storm": "MEL", "titans": "GLD", "warriors": "WAR", "tigers": "WST", "bears": "PER", "maroons": "QLD", "blues": "NSW"}
# union's national sides (Espn.UNION_LOOKS) and league's (Leagues.RL_LOOKS, FLAGS)
UNION = "1:ENG:e4e8f0|2:SCO:1f4e9e|3:IRE:1a9a50|4:WAL:d30731|5:RSA:1f8a55|6:AUS:e0b400|8:NZL:3a4650|9:FRA:2354c7|10:ARG:5bb5e8|20:ITA:2e86de|14:FIJ:9ccbe0|15:SAM:1f4fb5|16:TGA:c8102e|23:JPN:d8233c|81:GEO:a5182c|27:POR:b5121b|12:ROM:e6b800|29:URU:5aa7de|11:USA:2b4c8c:United States:USA|25:CAN:c8102e|82:NAM:2b5fb0|32:BIL:c8102e:British and Irish Lions:Lions|7:GER:e0b400|33:BRA:2f9a4a|289211:ESP:c60b1e|289243:CHI:c8102e|289267:BEL:e0b400|289268:HKG:c8102e|289324:NED:f36c21"
# Super Rugby's sides (8.6.40; Espn.UNION_LOOKS has them the same), and its place at ESPN
UNION += "|25936:CRU:c8102e|25938:HIG:1f4fa8|25932:BLU:2b6fd6|25939:HUR:f2c230|25934:CHI:d6342b|289319:MOA:2aa6b8:Moana Pasifika:Moana|289338:DRU:7fc4ea:Fijian Drua:Drua|25889:BRU:e8b023|227:WAR:5fb0e6:NSW Waratahs:Waratahs|182:RED:9b1b3b:Queensland Reds:Reds|25893:FOR:2f62c9:Western Force:Force"
SUPER = "rugby/242041"
UNION = {x.split(":")[0]: x.split(":")[1:] for x in UNION.split("|")}
FLAGS = dict(x.split(":") for x in "AUS:aus NZL:nzl ENG:eng FRA:fra TON:tga SAM:sam FIJ:fij PNG:png COOK:cok COK:cok JAM:jam WAL:wal SCO:sco IRE:irl GRE:gre ITA:ita SER:ser USA:usa LEB:lbn".split())
RL = dict(x.split(":") for x in "AUS:e0b400 NZL:2f3a40 ENG:c8102e FRA:2354c7 TON:c8102e SAM:1f4fb5 FIJ:7fb8d6 PNG:c8102e COOK:1f8a4c JAM:1f8a4c WAL:d30731 SCO:1f4e9e IRE:1a9a50 LEB:c8102e GRE:2e86de ITA:2e86de".split())
COMPS = {"180659": "Six Nations", "244293": "Rugby Championship", "17567": "Nations Championship", "289234": "Test match", "164205": "World Cup", "268565": "Lions tour"}
TOP, MORE = set("1 2 3 4 5 6 8 9 10 14 20 23 32".split()), set("7 11 12 15 16 25 27 29 33 81 82 289211 289243 289267 289268 289324".split())
UNION_POS = "PR HK PR LK LK BF OF N8 SH FH LW IC OC RW FB".split()
SLOTS = [("Fullback", "FB"), ("Wing", "RW"), ("Centre", "RC"), ("Centre", "LC"), ("Wing", "LW"), ("Five-Eighth", "FE"), ("Halfback", "HB"), ("Prop", "PR"), ("Hooker", "HK"), ("Prop", "PR"), ("Second Row", "SR"), ("Second Row", "SR"), ("Lock", "LK")]


SLOWED = []


def slow(e, url):
    """asked too often (429): wait as long as it says, or a bit over a minute, and go again. Once a run for each of them: a second no is a no"""
    who, said = url.split("/")[2], (e.headers or {}).get("Retry-After") or ""
    wait = int(said) + 2 if said.isdigit() else 70
    if e.code != 429 or who in SLOWED or wait > 300: return False
    SLOWED.append(who); print("%s says slow down: waiting %d seconds" % (who, wait), flush=True); time.sleep(wait)
    return True


def get(url, ua):
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "application/json"}), timeout=40) as r: return json.load(r)
        except urllib.error.HTTPError as e:
            if slow(e, url): return get(url, ua)
            if e.code in (403, 429): sys.exit("%s says %d: stopping" % (url.split("/")[2], e.code))
            if e.code in (400, 404): return None
        except Exception: pass
        time.sleep(2 * (k + 1))
    return None


num = lambda x: int(round(float(x))) if re.match(r"^-?\d+(\.\d+)?$", str(x or "")) else 0


ALONE = ("superleague", "aflw")
# every spot there is in the two codes, as a letter: a is FB
SPOTS = "FB RW RC LC LW FE HB PR HK SR LK W C BF OF N8 SH FH IC OC".split()


class Book:
    """one league's file as it's put together"""
    def __init__(self, lg, was=None):
        self.lg, self.teams, self.names, self.games, self.lists = lg, {}, {}, [], collections.defaultdict(list)
        if was: self.teams, self.names, self.games = was["teams"], was["names"], was["games"]
        self.have = {g[0] for g in self.games}
        self.next = (was or {}).get("next", [])

    def man(self, pid, name, short, pos, jersey, started, at):
        old = self.names.get(pid, ["", "", "", "", ""])
        self.names[pid] = [name or old[0], short or old[1], old[2], old[3], old[4] if len(old) > 4 else ""]
        self.lists[pid].append((at, pos, str(jersey or ""), bool(started)))

    def place(self, pid):
        """the spot he starts in now (the most of his last ten starts, the latest of two level) and the number he wears there: a
        letter for each of those starts is kept in his row, so the job can carry on from a game or two"""
        l, was = sorted(self.lists[pid]), self.names[pid]
        ran = (was[4] + "".join(chr(97 + SPOTS.index(p)) for _, p, _, st in l if st and p in SPOTS))[-10:]
        if ran:
            pos = SPOTS[ord(max(reversed(ran), key=ran.count)) - 97]
            num_ = next((j for _, p, j, st in reversed(l) if st and p == pos and j), was[3] if was[2] == pos else "") or l[-1][2]
        else: pos, num_ = was[2] or l[-1][1].replace("RSV", "INT"), l[-1][2] or was[3]
        self.names[pid] = was[:2] + [pos, num_, ran]

    def doc(self, keep=None):
        self.games.sort(key=lambda g: (g[1], g[0]))
        if keep: self.games = [g for g in self.games if g[2] > self.games[-1][2] - keep]
        seen = {r[0] for g in self.games for r in g[8]}
        for p in list(self.lists):
            if p in self.names: self.place(p)
        self.lists.clear()
        d = {"v": 1, "lg": self.lg, "to": self.games[-1][1][:10], "cols": ",".join(COLS) if seen else "", "teams": self.teams, "names": {k: v for k, v in self.names.items() if k in seen}, "games": self.games}
        if self.lg in ALONE: d["next"] = sorted(self.next, key=lambda x: x[1])
        return d


def initial(n): return n if " " not in n else n[0] + ". " + n.split(" ", 1)[1]


# ---- ESPN's: the NRL and union ----
def espn_rows(book, d, union):
    """[rows], from a match's page: the same reading as Espn.parseLeague and Leagues.tidyRugby"""
    c = d["header"]["competitions"][0]
    on, got = set(), collections.defaultdict(lambda: [0, 0, 0, 0])
    for x in c.get("details") or []:
        what = (x.get("type") or {}).get("text", "").lower()
        ids = [str((p.get("athlete") or {}).get("id") or "") for p in x.get("participants") or []]
        if what.startswith("substitute on"): on.update(ids)
        k = {"try": 0, "conversion": 1, "penalty goal": 2, "drop goal": 3}.get(what)
        if k is not None and ids and ids[0]: got[ids[0]][k] += 1
    rows, big = [], 0
    for side in d.get("rosters") or []:
        home = 1 if side.get("homeAway") == "home" else 0
        for p in side.get("roster") or []:
            a, st = p["athlete"], {KEYS[s["name"]]: num(s.get("value", s.get("displayValue"))) for s in p.get("stats") or [] if s["name"] in KEYS}
            pid, n = str(a["id"]), num(p.get("jersey"))
            started = 1 <= n <= 15 if union else bool(p.get("starter"))
            big += st.get("TK", 0) > 0 or st.get("MR", 0) > 0
            rows.append((pid, home, started, st, p, n, a))
    full, out = big >= 10, []
    for pid, home, started, st, p, n, a in rows:
        g = got.get(pid, [0, 0, 0, 0])
        # (a run or a missed tackle is a man who came on, though neither is kept)
        ran = sum(num(s.get("value")) for s in p.get("stats") or [] if s["name"] in ("runs", "missedTackles", "points"))
        if not started and not p.get("subbedIn") and pid not in on and not sum(st.values()) and not sum(g) and not ran: continue
        spot = (p.get("position") or {}).get("abbreviation") or ""
        pos = UNION_POS[n - 1] if union and started else "INT" if union else spot_of(spot, n)
        # (ESPN doesn't say who starts in the NRL: a man with a spot does, R is the bench and RSV didn't play)
        book.man(pid, a.get("displayName", ""), a.get("shortName", ""), pos, p.get("jersey"), started if union else spot.upper() not in ("", "R", "I", "RSV"), c.get("date") or "")
        if union and not full:
            # (nine of 2025's Super Rugby games have a score and nobody down for any of it: nobody's nought in those, there's just nothing to go by)
            if book.lg == "superrugby" and not got and sum(num(t.get("score")) for t in c.get("competitors") or []) > 10: return []
            out.append([pid, home, int(started), g[0], 5 * g[0] + 2 * g[1] + 3 * (g[2] + g[3])]); continue
        if union: pts = max(5 * st.get("TRY", 0) + 2 * st.get("CG", 0) + 3 * (st.get("PG", 0) + st.get("DG", 0)), 0)
        else: pts = 4 * st.get("TRY", 0) + 2 * (st.get("CG", 0) + st.get("PG", 0)) + st.get("DG", 0)
        st["PTS"] = pts
        out.append([pid, home, int(started)] + [st.get(k, 0) for k in COLS])
    return out


def spot_of(pos, n):
    """Espn.leaguePos: ESPN's NRL positions as team lists give them (2 and 3 the right, 4 and 5 the left)"""
    p = pos.upper()
    if p == "W": return {2: "RW", 5: "LW"}.get(n, "W")
    if p == "C": return {3: "RC", 4: "LC"}.get(n, "C")
    return {"SH": "HB", "P": "PR", "FR": "PR", "H": "HK", "L": "LK", "R": "INT", "I": "INT"}.get(p, pos)


def espn_game(book, e, comp, rows):
    c = e["competitions"][0]
    side = {t["homeAway"]: t for t in c["competitors"]}
    for t in c["competitors"]:
        i, x = t["team"]["id"], t["team"]
        if book.lg == "nrl":
            code, colour = NRL.get(i, "%s:" % x.get("abbreviation", "")).split(":")
            book.teams[i] = [code, x["displayName"], x.get("shortDisplayName") or x["displayName"], LOGO + "rugby/teams/500/%s.png" % i, colour]
        else:
            u = UNION.get(i, [x.get("abbreviation", ""), x.get("color", "")])
            # (ESPN has no crest for a few of the smaller sides: their flags)
            logo = "countries/500/%s.png" % u[0].lower() if i in "7 27 33 289211 289243 289267 289268 289324".split() else "rugby/teams/500/%s.png" % i
            book.teams[i] = [u[0], u[2] if len(u) > 2 else x["displayName"], u[-1] if len(u) > 2 else x["displayName"], LOGO + logo, u[1]]
    s = e.get("season") or {}
    round_ = "" if book.lg == "superrugby" else comp or ("Finals" if "final" in s.get("slug", "") else "Round %s" % (e.get("week") or {}).get("number", ""))
    book.games.append([e["id"], e["date"], int(e["date"][:4]) if comp else s.get("year") or int(e["date"][:4]), side["home"]["team"]["id"], side["away"]["team"]["id"], num(side["home"].get("score")), num(side["away"].get("score")), round_, rows, 1 if c.get("neutralSite") else 0])
    book.have.add(e["id"])


def wanted(e):
    """a union match worth having: Leagues.rugbyDay's rule"""
    ids = [t["team"]["id"] for t in e["competitions"][0]["competitors"]]
    return any(i in TOP for i in ids) or all(i in MORE for i in ids)


def over(e):
    t = e["status"]["type"]
    return t.get("completed") and not re.search("POSTPONED|CANCEL|ABANDON", t.get("name", "").upper())


def espn_board(book, path, when, comp, saved=None):
    """a competition's year (or days) of finished matches that aren't in the book yet"""
    d = saved if saved is not None else get(ESPN + "%s/scoreboard?dates=%s&limit=400" % (path, when), UA)
    if d is None: sys.exit("ESPN's %s results couldn't be read" % book.lg)
    return [(e, comp, path) for e in d.get("events", []) if over(e) and e["id"] not in book.have and (not comp or wanted(e))]


def espn_add(book, todo, folder=None):
    def page(w):
        f = folder and os.path.join(folder, w[0]["id"] + ".json.gz")
        if f and os.path.exists(f): return json.load(gzip.open(f))
        d = get(ESPN + "%s/summary?event=%s" % (w[2], w[0]["id"]), UA); time.sleep(.3)
        if f and d:
            os.makedirs(folder, exist_ok=True)
            with gzip.open(f, "wt", encoding="utf-8") as z: json.dump({k: d[k] for k in ("header", "rosters", "gameInfo") if k in d}, z)
        return d
    todo.sort(key=lambda w: w[0]["date"])
    with ThreadPoolExecutor(2) as ex:
        for w, d in zip(todo, ex.map(page, todo)):
            espn_game(book, w[0], w[1], espn_rows(book, d, book.lg in ("rugby", "superrugby")) if d and d.get("rosters") else [])
    return len(todo)


def rounds(book):
    """Super Rugby's rounds, which ESPN doesn't number: a new one after a gap of two days and a half. Once a season's over it finishes on a final, and the
    weekends before it are the finals too, for as long as they have fewer games than the one before"""
    for year in {g[2] for g in book.games}:
        weeks, last = [], None
        for g in sorted((g for g in book.games if g[2] == year), key=lambda g: g[1]):
            t = datetime.datetime.fromisoformat(g[1].replace("Z", "+00:00"))
            if last is None or t - last > datetime.timedelta(days=2.5): weeks.append([])
            weeks[-1].append(g); last = t
        done = len(weeks) > 12 and len(weeks[-1]) == 1
        for i, w in enumerate(weeks):
            left = len(weeks) - 1 - i
            for g in w: g[7] = ("Final" if left == 0 else "Semi-final" if left == 1 else "Quarter-final") if done and (left < 2 or left == 2 and len(w) <= 4 and len(weeks[-2]) == 2) else "Round %d" % (i + 1)


# ---- Champion Data's: the NRLW and the league internationals ----
def kind(c):
    """Leagues.cdKind"""
    n = c["name"].lower()
    if c.get("regulationPeriods") != 2 or c.get("regulationPeriodLength") != 2400: return None
    if "nrlw" in n or "origin" in n and "wom" in n: return "nrlw"
    return "rlint" if "wom" not in n and "club" not in n and re.search(r"pacific|world cup|four nations|\btests?\b", n) else None


def round_of(name, m):
    n, f = name.lower(), m.get("finalCode")
    if "origin" in n: return "Origin"
    if "nrlw" not in n: return "Pacific Bowl" if "bowl" in n else "Pacific Championships" if "pacific" in n else "World Cup" if "world cup" in n else "Test match"
    return "Grand final" if f == "GRAND" else "Finals" if m.get("matchType") == "F" else "Round %d" % (m.get("roundNumber") or 0)


def cd_team(lg, m, side):
    name, nick, code = m[side + "SquadName"], m.get(side + "SquadNickname", ""), m.get(side + "SquadCode", "")
    if lg == "nrlw":
        c = next((v for k, v in CLUBS.items() if k in (name + " " + nick).lower()), None)
        i, look = next(((i, x.split(":")[1]) for i, x in NRL.items() if x.split(":")[0] == c), ("", ""))
        logo = LOGO + "rugby/teams/500/%s.png" % i if i else ""
        if c in ("NSW", "QLD"): return [c, {"NSW": "NSW Blues", "QLD": "QLD Maroons"}[c], c, logo, look]
        return [c or code, name, nick or name, logo, look]
    return ["COK" if code == "COOK" else code, name, name, LOGO + "countries/500/%s.png" % FLAGS[code] if code in FLAGS else "", RL.get(code, "")]


def cd_rows(book, d, home, at):
    s = d["matchStats"]
    who = {p["playerId"]: (p["firstname"] + " " + p["surname"]).strip() for p in s["playerInfo"]["player"]}
    out = []
    for team in dict.fromkeys(p["squadId"] for p in s["playerStats"]["player"]):
        men, spot, taken = [p for p in s["playerStats"]["player"] if p["squadId"] == team], {}, set()
        for again in (0, 1):
            for p in men:
                if p["playerId"] in spot: continue
                for i, (word, code) in enumerate(SLOTS):
                    if i not in taken and word == p["position"] and (again or i == p["jumperNumber"] - 1):
                        taken.add(i); spot[p["playerId"]] = code; break
        for p in men:
            pid, started = str(p["playerId"]), p["playerId"] in spot
            st = {k: num(p.get(w)) for w, k in CD_KEYS.items()}
            if not started and not (num(p.get("possessions")) + num(p.get("tackles")) + num(p.get("missedTackles"))) and not sum(st.values()): continue
            st["PTS"] = max(st["P"], 4 * st["TRY"] + 2 * (st["CG"] + st["PG"]) + st["DG"])
            n = who.get(p["playerId"], "")
            if not n: continue
            book.man(pid, n, initial(n), spot.get(p["playerId"], "INT"), p["jumperNumber"], started, at)
            out.append([pid, 1 if team == home else 0, int(started)] + [st[k] for k in COLS])
    return out


def cd_add(book, comp, m, d):
    for side in ("home", "away"): book.teams[str(m[side + "SquadId"])] = cd_team(book.lg, m, side)
    i, at = str(m["matchId"]), m["utcStartTime"]
    home = m["homeSquadId"]
    # (a result that came from elsewhere first gives way to the match itself)
    book.games = [g for g in book.games if g[8] or (g[3], g[4], g[1][:10]) != (str(home), str(m["awaySquadId"]), at[:10])]
    # (the scores from the match itself, and its season from the day it was played)
    score = {home: num(m.get("homeSquadScore")), m["awaySquadId"]: num(m.get("awaySquadScore"))}
    book.games.append([i, at[:16] + "Z", int(at[:4]), str(home), str(m["awaySquadId"]), score[home], score[m["awaySquadId"]], round_of(comp["name"], m), cd_rows(book, d, home, at) if d else [], 0])
    book.have.add(i)


def cd_all(book, data, first=None):
    """what's saved (first None), or what's finished since on Champion Data's own pages"""
    n = 0
    root = os.path.join(data, "cd") if data else None
    comps = json.load(open(os.path.join(root, "comps.json"))) if root else (get(CD + "competitions.json", OWN) or {}).get("competitionDetails", {}).get("competition")
    if not comps: sys.exit("Champion Data's list couldn't be read")
    for c in comps:
        if kind(c) != book.lg or first and c["season"] < first: continue
        if root:
            f = os.path.join(root, str(c["id"]), "fixture.json.gz")
            if not os.path.exists(f): continue
            fx = json.load(gzip.open(f))
        else:
            time.sleep(1); fx = get(CD + "%d/fixture.json" % c["id"], OWN)
        ms = ((fx or {}).get("fixture") or {}).get("match") or []
        for m in ms if isinstance(ms, list) else [ms]:
            if m.get("matchStatus") != "complete" or str(m["matchId"]) in book.have: continue
            if root:
                f = os.path.join(root, str(c["id"]), "%s.json.gz" % m["matchId"]); d = json.load(gzip.open(f)) if os.path.exists(f) else None
            else:
                time.sleep(1); d = get(CD + "%d/%s.json" % (c["id"], m["matchId"]), OWN)
            cd_add(book, c, m, d if d and "matchStats" in d else None); n += 1
    return n


# ---- results alone: Fixture Download's files and TheSportsDB's rounds ----
FD, TS = "https://fixturedownload.com/feed/json/", "https://www.thesportsdb.com/api/v1/json/123/"
# the AFLW's clubs are the AFL's, so they have ESPN's numbers, codes and crests for them
AFL = {n: x.split(":") for n, x in (y.split("=") for y in "Adelaide Crows=15:ADEL:Crows:002a6f:afl/500/adel.png|Brisbane Lions=11:BL:Lions:6d144a:afl/500/bl.png|Carlton=9:CARL:Carlton:0d0e5f:afl/500/carl.png|Collingwood=17:COLL:Collingwood:222222:afl/500/coll.png|Essendon=16:ESS:Essendon:b93535:afl/500/ess.png|Fremantle=1:FRE:Fremantle:5d368f:afl/500/fre.png|GWS GIANTS=8:GWS:GWS Giants:F07947:afl/500/gws.png|Geelong Cats=14:GEEL:Geelong:173246:afl/500/geel.png|Gold Coast SUNS=10:SUNS:Gold Coast:b1212b:afl/500/suns.png|Hawthorn=13:HAW:Hawthorn:462d22:afl/500/haw.png|Melbourne=2:MELB:Melbourne:00274d:afl/500/melb.png|North Melbourne=5:NMFC:North Melb:124cb1:afl/500/nmfc.png|Port Adelaide=7:PORT:Port Adelaide:2498a5:afl/500/port.png|Richmond=12:RICH:Richmond:e6b843:afl/500/rich.png|St Kilda=18:STK:St Kilda:b12526:afl/500/stk.png|Sydney Swans=4:SYD:Sydney:b61300:afl/500/syd.png|West Coast Eagles=3:WCE:West Coast:24275a:afl/500/wce.png|Western Bulldogs=6:WB:Bulldogs:25269f:afl/500/wb.png".split("|"))}
# the Super League's clubs as people know them, by TheSportsDB's id
SL = {x.split(":")[0]: x.split(":")[1:] for x in "135219:WAK:Wakefield Trinity:Wakefield:c8102e|135215:HKR:Hull KR:Hull KR:c8102e|135220:WAR:Warrington Wolves:Warrington:1f5fb5|135212:CAT:Catalans Dragons:Catalans:c8102e|135214:HFC:Hull FC:Hull FC:3a3f46|135222:WIG:Wigan Warriors:Wigan:b3122b|135217:SAL:Salford Red Devils:Salford:c8102e|135216:LEE:Leeds Rhinos:Leeds:1f4fa8|135211:CAS:Castleford Tigers:Castleford:f39200|135218:STH:St Helens:St Helens:d8232a|137396:LEI:Leigh Leopards:Leigh:d2202f|135213:HUD:Huddersfield Giants:Huddersfield:7b1e3a|137398:BRA:Bradford Bulls:Bradford:b5121b|137541:YOR:York Knights:York:f2a900|137395:TOU:Toulouse Olympique:Toulouse:3b7dd8|136790:LON:London Broncos:London:26307c".split("|")}
# the national sides Champion Data has numbers for, by the name the others give them
INT = {n: (i, c) for i, c, n in (x.split(":") for x in "301:AUS:Australia|303:NZL:New Zealand|304:PNG:Papua New Guinea|306:FRA:France|307:TON:Tonga|308:FIJ:Fiji|309:SAM:Samoa|7205:COK:Cook Islands|338:ENG:England|8316:LEB:Lebanon|310:IRE:Ireland|311:SCO:Scotland|312:WAL:Wales|7204:ITA:Italy|305:USA:USA".split("|"))}
# England v Australia, 2025: in none of the files, so by hand (skysports.com, rugby-league.com)
ASHES = [("2025-10-25T13:30Z", 6, 26), ("2025-11-01T14:30Z", 4, 14), ("2025-11-08T14:30Z", 8, 30)]


def put(book, i, at, season, home, away, hs, as_, round_, neutral=0):
    """a result with no players; one the book has with players in it stays as it is"""
    if i in book.have: return 0
    if any(g[3] == home and g[4] == away and g[1][:10] == at[:10] for g in book.games): return 0
    book.games.append([i, at[:16].replace(" ", "T") + "Z", season, home, away, hs, as_, round_, [], neutral]); book.have.add(i)
    return 1


def nation(book, name):
    n = re.sub(r"\s+(Rugby League|XIII)$", "", name)
    i, code = INT.get(n, ("", ""))
    if i: book.teams.setdefault(i, [code, n, n, LOGO + "countries/500/%s.png" % FLAGS[code] if code in FLAGS else "", RL.get(code, "")])
    return i


def ints(book, year):
    """the league internationals of a year that Champion Data hasn't got"""
    n = 0
    if year == 2025:
        for k, (at, hs, as_) in enumerate(ASHES): n += put(book, "ashes25-%d" % (k + 1), at, 2025, nation(book, "England"), nation(book, "Australia"), hs, as_, "Ashes")
    if year != 2026:
        for lg, name in ((5807, "Pacific Championships"), (5808, "Pacific Bowl")):
            for r in (1, 2, 3, 200):
                for e in ts_round(lg, r, year):
                    h, a = nation(book, e["strHomeTeam"]), nation(book, e["strAwayTeam"])
                    if h and a and e.get("intHomeScore") is not None: n += put(book, "ts" + e["idEvent"], e["dateEvent"] + "T" + (e.get("strTime") or "12:00"), year, h, a, num(e["intHomeScore"]), num(e["intAwayScore"]), name)
    if year == 2026:
        for m in fd_season("rugby-league-world-cup-2026"):
            h, a = nation(book, m["HomeTeam"]), nation(book, m["AwayTeam"])
            if h and a and m.get("HomeTeamScore") is not None: n += put(book, "fd-rlwc26-%d" % m["MatchNumber"], m["DateUtc"], 2026, h, a, m["HomeTeamScore"], m["AwayTeamScore"], "World Cup", 1 if "301" not in (h, a) else 0)
    return n


def fd_season(key):
    d = get(FD + key, OWN); time.sleep(1.5)
    return d if isinstance(d, list) else []


def ts_round(lg, r, season):
    d = get(TS + "eventsround.php?id=%d&r=%d&s=%s" % (lg, r, season), OWN); time.sleep(3)
    return (d or {}).get("events") or []


def aflw(book, years):
    """each season in one file: the last nine games are its finals"""
    n, nxt = 0, []
    for y in years:
        ms = sorted(fd_season("aflw-%d" % y), key=lambda m: m["DateUtc"])
        for k, m in enumerate(ms):
            # (it had North Melbourne down as the Kangaroos)
            hn, an = (x.replace("Kangaroos", "North Melbourne") for x in (m["HomeTeam"], m["AwayTeam"])); h, a = AFL.get(hn), AFL.get(an)
            if not h or not a: continue
            for t, name in ((h, hn), (a, an)): book.teams[t[0]] = [t[1], name, t[2], LOGO + t[4], t[3]]
            r = "Round %d" % m["RoundNumber"] if len(ms) < 100 or k < len(ms) - 9 else "Grand final" if k == len(ms) - 1 else "Finals"
            i = "%d%03d" % (y, m["MatchNumber"])
            if m.get("HomeTeamScore") is None: nxt.append([i, m["DateUtc"][:16].replace(" ", "T") + "Z", y, h[0], a[0], r, m.get("Location") or ""])
            else: n += put(book, i, m["DateUtc"], y, h[0], a[0], m["HomeTeamScore"], m["AwayTeamScore"], r)
    book.next = nxt
    return n


# TheSportsDB's numbers for the weeks after the last round
SL_FINALS = {160: "Play-offs", 125: "Play-offs", 150: "Semi-final", 200: "Grand final"}


def superleague(book, season, rounds):
    n = 0
    for r in rounds:
        for e in ts_round(4415, r, season):
            ids = []
            for side in ("Home", "Away"):
                i = str(e["id%sTeam" % side]); c = SL.get(i) or [e["str%sTeam" % side][:3].upper(), e["str%sTeam" % side], e["str%sTeam" % side], ""]
                book.teams[i] = [c[0], c[1], c[2], (e.get("str%sTeamBadge" % side) or "") + "/small", c[3]]; ids.append(i)
            at, name, i = e["dateEvent"] + "T" + (e.get("strTime") or "19:00")[:5] + "Z", SL_FINALS.get(r, "Round %d" % r), str(e["idEvent"])
            if e.get("strPostponed") == "yes": continue
            # (some of last year's are still down as not started, with the score there)
            old = at < (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=4)).strftime("%Y-%m-%dT%H:%MZ")
            if e.get("intHomeScore") is None or e.get("strStatus") not in ("FT", "AET", "AOT", "Match Finished") and not old:
                if at > datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"): book.next = [x for x in book.next if x[0] != i] + [[i, at, season, ids[0], ids[1], name, e.get("strVenue") or ""]]
                continue
            book.next = [x for x in book.next if x[0] != i]
            n += put(book, i, at, season, ids[0], ids[1], num(e["intHomeScore"]), num(e["intAwayScore"]), name)
    return n


def sl_due(book):
    """the rounds worth asking about: ones with a match that should be over, the next two, and round 1 when a season isn't up yet"""
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    back = {v: k for k, v in SL_FINALS.items() if k != 125}
    of = lambda x: back.get(x[5]) or num(x[5].replace("Round ", ""))
    late = sorted({(x[2], of(x)) for x in book.next if x[1] <= now}); soon = sorted({(x[1], x[2], of(x)) for x in book.next if x[1] > now})[:8]
    out = late + sorted({(y, r) for _, y, r in soon})[:2]
    if not book.next:
        y, m = int(now[:4]), int(now[5:7])
        last = max((g[2] for g in book.games), default=y)
        rounds = {num(g[7].replace("Round ", "")) for g in book.games if g[2] == y and g[7].startswith("Round ")}
        # between seasons: is the next one's first round up; in one: the round after the last there is, and the finals
        out = [(last + 1, 1)] if m in (10, 11, 12) or y > last else [(y, r) for r in ([max(rounds) + 1] if rounds and max(rounds) < 27 else [160, 150, 200])]
    return out


def build(data, only):
    year, out = datetime.date.today().year, []
    if "nrl" in only:
        b = Book("nrl"); todo = []
        for y in (year - 1, year):
            f = os.path.join(data, "nrl", "nrl%d.json" % y)
            todo += espn_board(b, "rugby-league/3", str(y), "", json.load(open(f)) if os.path.exists(f) else None)
        espn_add(b, todo, os.path.join(data, "nrl", "sum")); out.append(b.doc(2))
    for lg in ("nrlw", "rlint"):
        if lg not in only: continue
        b = Book(lg); cd_all(b, data)
        if lg == "rlint": ints(b, 2025); ints(b, 2026)
        out.append(b.doc())
    if "aflw" in only: b = Book("aflw"); aflw(b, (year - 2, year - 1, year)); out.append(b.doc())
    if "superleague" in only:
        b = Book("superleague")
        for y in (year - 1, year): superleague(b, y, list(range(1, 28)) + [160, 125, 150, 200])
        out.append(b.doc())
    if "rugby" in only:
        b = Book("rugby"); todo = []
        for f in sorted(glob.glob(os.path.join(data, "rugby", "sb", "*.json.gz"))):
            comp = os.path.basename(f).split("-")[0]; todo += espn_board(b, "rugby/" + comp, "", COMPS[comp], json.load(gzip.open(f)))
        todo = list({w[0]["id"]: w for w in todo}.values())
        espn_add(b, todo, os.path.join(data, "rugby", "sum")); out.append(b.doc())
    if "superrugby" in only:
        b = Book("superrugby"); todo = []
        for y in (year - 1, year):
            f = os.path.join(data, "superrugby", "sb", "%d.json.gz" % y)
            todo += espn_board(b, SUPER, str(y), "", json.load(gzip.open(f)) if os.path.exists(f) else None)
        espn_add(b, todo, os.path.join(data, "superrugby", "sum")); rounds(b); out.append(b.doc(2))
    return out


def refresh(folder, lg, now):
    """one league's file with what has finished since it was made, or None when nothing has"""
    was = json.load(open(os.path.join(folder, lg + ".json"), encoding="utf-8"))
    b, n, coming = Book(lg, was), 0, sorted(was.get("next", []))
    if lg == "nrl": n = espn_add(b, espn_board(b, "rugby-league/3", str(now.year), ""))
    elif lg == "rugby":
        todo, missed = [], []
        for comp, name in COMPS.items():
            # (8.6.34: one competition being down at ESPN's end, as the Nations Championship was on 23 December, doesn't stop the rest)
            try: todo += espn_board(b, "rugby/" + comp, str(now.year), name)
            except SystemExit: missed.append(name)
            time.sleep(.5)
        if len(missed) == len(COMPS): sys.exit("ESPN's rugby results couldn't be read")
        if missed: print("rugby: not read this time: " + ", ".join(missed))
        n = espn_add(b, list({w[0]["id"]: w for w in todo}.values()))
    elif lg == "superrugby":
        # (February to June: there's nothing to ask after the rest of the year)
        if 2 <= now.month <= 7: n = espn_add(b, espn_board(b, SUPER, str(now.year), ""))
        if n: rounds(b)
    elif lg == "aflw": n = aflw(b, (now.year, now.year + 1))
    elif lg == "superleague":
        for y, r in sl_due(b): n += superleague(b, y, [r])
    else:
        n = cd_all(b, None, now.year)
        # (the Pacific championships are played in October and November)
        if lg == "rlint" and now.month in (10, 11): n += ints(b, now.year)
    print("%s: %d new" % (lg, n))
    # (a fixture that has moved, or a new season's, counts too)
    return b.doc(2 if lg in ("nrl", "superrugby") else None) if n or lg in ALONE and sorted(b.next) != coming else None


def update(folder):
    """the site's job: every file, one league at a time, so one source being down doesn't stop the others"""
    out, down, now = [], [], datetime.datetime.now(datetime.timezone.utc).date()
    for lg in ("nrl", "nrlw", "rlint", "rugby", "superrugby") + ALONE:
        # (a new one's file goes out with the release it's in)
        if not os.path.exists(os.path.join(folder, lg + ".json")): continue
        try: d = refresh(folder, lg, now)
        except (SystemExit, Exception) as e: print("%s: %s" % (lg, e)); down.append(lg); continue
        if d: out.append(d)
    return out, down


def save(folder, doc):
    if len(doc["games"]) < 10 or not doc["names"] and doc["lg"] not in ALONE: sys.exit("%s doesn't look right: %d games" % (doc["lg"], len(doc["games"])))
    p = os.path.join(folder, doc["lg"] + ".json")
    with open(p + ".tmp", "w", encoding="utf-8") as f: json.dump(doc, f, separators=(",", ":"), ensure_ascii=False)
    os.replace(p + ".tmp", p)
    print("%s: %d games %s to %s, %d sides, %d players, %d KB" % (doc["lg"], len(doc["games"]), doc["games"][0][1][:10], doc["to"], len(doc["teams"]), len(doc["names"]), os.path.getsize(p) / 1024))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--data", default=os.environ.get("DATA", "/home/claude/bt")); ap.add_argument("--update", action="store_true")
    ap.add_argument("--only", default="nrl,nrlw,rlint,aflw,superleague,rugby,superrugby", help="the leagues to build"); o = ap.parse_args()
    os.makedirs(o.out, exist_ok=True)
    docs, down = update(o.out) if o.update else (build(o.data, o.only.split(",")), [])
    for doc in docs: save(o.out, doc)
    if down: sys.exit("couldn't be read this time: " + ", ".join(down))


if __name__ == "__main__": main()
