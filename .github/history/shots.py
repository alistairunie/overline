"""Two things made from the same read of each finished game (8.6.35), for the NBA, the WNBA, the NHL and the NFL.

1. Where every shot's taken from, for the shot maps on a player's card: the NBA, the WNBA and the NHL from the places ESPN gives in its play by play, and
   the NFL's throws from the side and depth it says in words.
2. Every player's games this season with his numbers (form/), so a phone doesn't fetch a game log for each player: opening one NBA game used to read 25 of
   them, and the 100% list 81.

    python3 tools/data/shots_seed.py OUT_DIR --data /home/claude/pbp            (whole, from saved summaries: <league>/<game>.json.gz and ids.json)
    python3 tools/data/shots_seed.py OUT_DIR --update                           (the site's job: only the games since, each read once)

    shots/<league>.json        {"v": 1, "s": season, "to": last day in it, "z": how many zones, "lg": {"n", "a"}, "t": {team: {"n": games, "o": [a, m], "d": [a, m]}}, "w": {player: [teams]}}:
                               attempts and makes by zone, a team's own ("o") and what it gives up ("d"), and the league's ("lg", both sides of every game).
                               The NFL's are targets, catches, yards and touchdowns by cell, so "o" and "d" have four lists. "w" has
                               the men who've played for more than one side.
    shots/<league>/<team>.json {"v": 1, "to", "n", "p": {player: [name, shots]}}, and in the NFL [name, catches, throws]
    shots/<league>-done.json   the games that are in them, for the job only

    form/<league>.json         {"v": 1, "at": the day it was last looked at, "to": last day in it, "s": season, "sn": what it's called, "t": {team: "player,player"}}
    form/<league>/<team>.json  {"v": 1, "to", "c": {kind: its columns}, "g": ["game,start,other side,@ or v"], "p": {player: "kind|game num num;game num num"}}:
                               a player's games are in the file of the side he last played for, newest first, whoever he played them for. The columns are
                               the names the app has for them (Form.NAMES), and a row can stop short of the last ones when they're nought.
                               "ab" is its short name, "l" its last three games and "m" who was in them, for who's likely to play (Likely.side):
                               "l": [[game, the other side's name, "player flags num num;..."]] in the box score's order, flags 1 started, 2 didn't play,
                               4 played, and the numbers LAST has; "m": {player: "name|short name|shirt|position"}.
                               "s" is every game of the side's own, newest first: "game,start,for,against" (Insights.side's last ten and rest).
    form/<league>-done.json    the games that are in them, for the job only

A player's shots are one string, two letters a shot, with "!" before each game he played. (Each letter is a number and 35.) What they stand for is in enc_* here
and shotsOf in the page; zone_* here and shotZone in the page have to say the same.
"""
import argparse, datetime, glob, gzip, json, math, os, re, time, urllib.request

UA = "LivePropTracker/4.2.1 (personal use)"
PATH = {"nba": "basketball/nba", "wnba": "basketball/wnba", "nhl": "hockey/nhl", "nfl": "football/nfl"}
ZONES = {"nba": 10, "wnba": 10, "nhl": 7, "nfl": 6}
# the months each one plays in, so the job doesn't ask after games in the ones it doesn't
MONTHS = {"nba": (10, 11, 12, 1, 2, 3, 4, 5, 6), "wnba": (5, 6, 7, 8, 9, 10, 11), "nhl": (10, 11, 12, 1, 2, 3, 4, 5, 6), "nfl": (9, 10, 11, 12, 1, 2)}
ARC = {"nba": 23.5, "wnba": 22.0}
ch = lambda n: chr(35 + max(0, min(91, int(n))))


# ---- basketball: x is 0 to 50 across the floor, y from the hoop, which is at 25 and about half a foot ----
def is_three(x, y, lg):
    return abs(x - 25) >= 21.5 if y <= 9 else math.hypot(x - 25, y - 0.6) >= ARC[lg]


def zone_ball(x, y, lg):
    if is_three(x, y, lg):
        return (5 if x < 25 else 6) if y <= 9 else 7 if x < 16 else 9 if x > 34 else 8
    if math.hypot(x - 25, y - 0.6) <= 5:
        return 0
    if abs(x - 25) <= 8 and y <= 14:
        return 1
    return 2 if x < 17 else 4 if x > 33 else 3


def place_ball(x, y, three, lg):
    """ESPN's places are to the foot, so one on the line can say the wrong side of it: it's moved a foot at a time to the side it was."""
    x, y = max(0, min(50, int(x))), max(-5, min(40, int(y)))
    for _ in range(6):
        if is_three(x, y, lg) == three:
            break
        if y <= 9:
            x += (1 if x > 25 else -1) if three else (-1 if x > 25 else 1)
        else:
            y += 1 if three else -1
        x, y = max(0, min(50, x)), max(-5, min(40, y))
    return x, y


def enc_ball(x, y, made): return ch(x) + ch(y + 5 + (46 if made else 0))


# ---- hockey: the end he's shooting at is always the right: x to 100 with the net at 89, y 42 either side ----
def zone_ice(x, y):
    if x < 25: return 6
    if x >= 79 and abs(y) <= 9: return 0
    if x < 54: return 4 if y >= 0 else 5
    if x < 79 and abs(y) <= 14: return 1
    return 2 if y > 0 else 3


def snap_ice(x, y):
    """The place the letters can say, so the zone counted is the zone that'll be drawn."""
    return round(max(0, min(100, x)) * 0.9) / 0.9, round((max(-42, min(42, y)) + 42) / 2) * 2 - 42


def enc_ice(x, y, goal): return ch(round(x * 0.9)) + ch(round((y + 42) / 2) + (45 if goal else 0))


# ---- football: short or deep, left, middle or right ----
def enc_throw(cell, how, yards): return ch(cell * 4 + how) + ch(max(-10, min(80, yards)) + 10)


def stars(d):
    """An All-Star game: its sides are called Team Somebody."""
    return any((t["team"].get("displayName") or "").lower().startswith("team ") for t in d["header"]["competitions"][0]["competitors"])


def parts(d):
    c = d["header"]["competitions"][0]
    side = {t["homeAway"]: str(t["team"]["id"]) for t in c["competitors"]}
    return c, side["home"], side["away"]


def played(d, lg):
    """{team: {player: name}} for everybody who got on."""
    out = {}
    for t in (d.get("boxscore") or {}).get("players", []):
        here = out.setdefault(str(t["team"]["id"]), {})
        for s in t.get("statistics", []):
            # (his minutes say whether he got on, wherever ESPN has them on the row: the NHL's rows start with blocked shots)
            on = next((i for i, l in enumerate(s.get("labels") or s.get("names") or []) if l in ("MIN", "TOI")), None)
            for a in s.get("athletes", []):
                p, v = a["athlete"], a.get("stats") or []
                if lg == "nfl" or v and not a.get("didNotPlay") and (on is None or on < len(v) and v[on] not in ("", "0", "0:00", "--")):
                    here[str(p["id"])] = p["displayName"]
    return out


def read_ball(d, lg):
    men, out = played(d, lg), {}
    for p in d.get("plays", []):
        c, who = p.get("coordinate") or {}, p.get("participants") or []
        x, y = c.get("x"), c.get("y")
        if not p.get("shootingPlay") or "Free Throw" in p["type"]["text"] or not who or x is None or abs(x) > 200 or y is None or abs(y) > 200 or p["period"]["number"] < 1:
            continue
        team, pid = str(p["team"]["id"]), str(who[0]["athlete"]["id"])
        x, y = place_ball(x, y, p.get("pointsAttempted") == 3 or "three point" in p["text"], lg)
        out.setdefault(team, []).append((pid, enc_ball(x, y, p.get("scoringPlay")), zone_ball(x, y, lg), [1, 1 if p.get("scoringPlay") else 0]))
    return men, out


def read_ice(d, lg):
    men, out, end, raw = played(d, lg), {}, {}, []
    for p in d.get("plays", []):
        c, ty = p.get("coordinate") or {}, p["type"]["text"]
        if ty not in ("Shot", "Goal", "Missed") or c.get("x") is None or c.get("y") is None or not p.get("team") or p["period"]["number"] > 4:
            continue
        team, key = str(p["team"]["id"]), (str(p["team"]["id"]), p["period"]["number"])
        end[key] = end.get(key, 0) + c["x"]
        who = [w for w in p.get("participants") or [] if w.get("type") in ("shooter", "scorer", None)] or p.get("participants") or []
        if ty != "Missed" and who:
            raw.append((team, key, str(who[0]["athlete"]["id"]), c["x"], c["y"], ty == "Goal"))
    for team, key, pid, x, y, goal in raw:
        if end[key] < 0:
            x, y = -x, -y
        x, y = snap_ice(x, y)
        out.setdefault(team, []).append((pid, enc_ice(x, y, goal), zone_ice(x, y), [1, 1 if goal else 0]))
    return men, out


def short_key(name):
    w = [x for x in re.sub(r"[^A-Za-z' .\-]", "", name).split() if x.lower().strip(".") not in ("jr", "sr", "ii", "iii", "iv", "v")]
    return (w[0].replace(".", "").lower(), " ".join(w[1:]).lower().replace(".", "")) if len(w) > 1 else ("", name.lower())


def match_man(said, men):
    """The man a play means by "J.Smith-Njigba" among his side's. "Jo.Smith" has more of the first name where two share the rest."""
    m = re.match(r"([A-Za-z']+)\.\s?(.+)$", said)
    if not m:
        return None
    first, last = m.group(1).lower(), m.group(2).strip().lower().replace(".", "")
    hit = [i for i, n in men.items() if short_key(n)[1] == last and short_key(n)[0].startswith(first)]
    hit = hit or [i for i, n in men.items() if short_key(n)[1] == last and short_key(n)[0][:1] == first[:1]]
    # (known by another name, "Z.Knight" for Bam Knight: he's the one with the surname, where there's only one)
    hit = hit or [i for i, n in men.items() if short_key(n)[1].split(" ")[-1] == last.split(" ")[-1]]
    return hit[0] if len(hit) == 1 else None


THROW = re.compile(r"([A-Z][A-Za-z']*\.\s?(?:St\.\s?)?[A-Z][A-Za-z'\-]+(?:\s(?:Jr|Sr|II|III|IV)\.?)?) pass (incomplete )?(short|deep) (left|middle|right)(?: (?:intended for|to) ([A-Z][A-Za-z']*\.\s?(?:St\.\s?)?[A-Z][A-Za-z'\-]+))?")


def read_throws(d, lg):
    men, out = played(d, lg), {}
    for dr in (d.get("drives") or {}).get("previous", []):
        for p in dr.get("plays", []):
            t, ty = p.get("text") or "", (p.get("type") or {}).get("text") or ""
            if "No Play" in t or ty == "Penalty" and "enforced" in t and "No Play" in t:
                continue
            m = THROW.search(t)
            team = str((((p.get("start") or {}).get("team")) or {}).get("id") or (dr.get("team") or {}).get("id") or "")
            if not m or team not in men:
                continue
            by, to = match_man(m.group(1), men[team]), match_man(m.group(5), men[team]) if m.group(5) else None
            cell = (3 if m.group(3) == "deep" else 0) + ("left", "middle", "right").index(m.group(4))
            picked, caught = "INTERCEPTED" in t.upper(), not m.group(2) and "INTERCEPTED" not in t.upper()
            y = re.search(r" for (-?\d+) yards?", t)
            yards = int(y.group(1)) if caught and y else 0
            td = caught and ("TOUCHDOWN" in t.upper() or ty == "Passing Touchdown") and "REVERSED" not in t.upper()
            how = 3 if picked else 2 if td else 1 if caught else 0
            out.setdefault(team, []).append((to, enc_throw(cell, how, yards), cell, [1, 1 if caught else 0, yards, 1 if td else 0], by))
    return men, out


# ---- his games, with his numbers ----
COLS = {"nba": {"b": "MIN,PTS,REB,AST,STL,BLK,TO,PF,FGM,FGA,3PM,3PA,FTM,FTA"},
        "nhl": {"s": "G,A,SOG,PIM,PM,TOI,BS,HT", "g": "SV,SA,GA,TOI,PIM"},
        "nfl": {"q": "CMP,PASS_ATT,PASS_YDS,PASS_TD,INT,RUSH_ATT,RUSH_YDS,RUSH_TD,LONG_RUSH", "o": "REC,TGT,REC_YDS,REC_TD,LONG_REC,RUSH_ATT,RUSH_YDS,RUSH_TD,LONG_RUSH,KR_TD,PR_TD",
                "k": "KICK_PTS,FGM", "d": "TACKLES,SACKS,INT"}}
COLS["wnba"] = COLS["nba"]
# the NFL's positions by ESPN's numbers for them: quarterback; receiver, tight end, back and fullback; kicker; and the defence. The rest (the line, the punter,
# the long snapper) aren't kept: nobody has a line on one, and ESPN has no log of them.
KIND = {"8": "q", "1": "o", "7": "o", "9": "o", "10": "o", "22": "k", "12": "d", "29": "d", "30": "d", "31": "d", "32": "d", "35": "d", "36": "d", "37": "d"}
# and what each is called
CALLED = {"1": "WR", "4": "C", "7": "TE", "8": "QB", "9": "RB", "10": "FB", "12": "NT", "22": "PK", "23": "P", "29": "CB", "30": "LB", "31": "DE", "32": "DT", "35": "DB", "36": "S",
          "37": "DL", "45": "OL", "46": "OT", "73": "G", "78": "LS"}


# the numbers of a side's last three games that say how much a man was used
LAST = {"nba": ["minutes"], "wnba": ["minutes"], "nhl": ["TOI", "SA"], "nfl": ["PASS_ATT", "RUSH_ATT", "TGT", "FGA", "XPA", "TACKLES"]}


def num(v):
    try:
        f = float(str(v).replace("+", ""))
    except ValueError:
        return 0
    return int(f) if f == int(f) else f


def half(v, n):
    """Either side of "6-15" or "23/36"."""
    p = re.split(r"[-/]", str(v))
    return num(p[n]) if len(p) > n else 0


def clock(v):
    m = re.match(r"(\d+):(\d+)$", str(v))
    return num(round(int(m.group(1)) + int(m.group(2)) / 60, 2)) if m else 0


def lines(d, lg, squads=None):
    """{team: {player: (kind, [numbers])}} for one game. squads is the NFL's: {team: {player: (position, didn't play)}}."""
    out = {}
    for t in (d.get("boxscore") or {}).get("players", []):
        here, box = out.setdefault(str(t["team"]["id"]), {}), {}
        for s in t.get("statistics", []):
            keys = s.get("keys") or []
            for a in s.get("athletes", []):
                v = a.get("stats") or []
                if v and not a.get("didNotPlay"):
                    box.setdefault(str(a["athlete"]["id"]), {})[s.get("name") or "all"] = dict(zip(keys, v))
        if lg in ("nba", "wnba"):
            for pid, g in box.items():
                r = g["all"]
                fg, th, ft = r.get("fieldGoalsMade-fieldGoalsAttempted"), r.get("threePointFieldGoalsMade-threePointFieldGoalsAttempted"), r.get("freeThrowsMade-freeThrowsAttempted")
                row = [num(r.get(k)) for k in ("minutes", "points", "rebounds", "assists", "steals", "blocks", "turnovers", "fouls")]
                if row[0] > 0:
                    here[pid] = ("b", row + [half(fg, 0), half(fg, 1), half(th, 0), half(th, 1), half(ft, 0), half(ft, 1)])
        elif lg == "nhl":
            for pid, g in box.items():
                r = g.get("goalies")
                if r:
                    if clock(r.get("timeOnIce")) > 0:
                        here[pid] = ("g", [num(r.get("saves")), num(r.get("shotsAgainst")), num(r.get("goalsAgainst")), clock(r.get("timeOnIce")), num(r.get("penaltyMinutes"))])
                    continue
                r = g.get("forwards") or g.get("defenses") or g.get("skaters") or {}
                if clock(r.get("timeOnIce")) > 0:
                    here[pid] = ("s", [num(r.get(k)) for k in ("goals", "assists", "shotsTotal", "penaltyMinutes", "plusMinus")] + [clock(r["timeOnIce"]), num(r.get("blockedShots")), num(r.get("hits"))])
        else:
            squad = (squads or {}).get(str(t["team"]["id"]), {})
            for pid in set(box) | {p for p, x in squad.items() if not x[1]}:
                g, pos = box.get(pid, {}), squad.get(pid, ("", 0))[0]
                pa, ru, re_, ki, de, pi = (g.get(k) or {} for k in ("passing", "rushing", "receiving", "kicking", "defensive", "interceptions"))
                kr, pr = g.get("kickReturns") or {}, g.get("puntReturns") or {}
                # (no position, or an unknown one: by what he did)
                kind = KIND.get(pos, "") if pos not in ("", "0") else "q" if pa else "k" if ki else "o" if ru or re_ else "d" if de or pi else ""
                if not kind and pos not in ("", "0"):
                    continue
                rush = [num(ru.get(k)) for k in ("rushingAttempts", "rushingYards", "rushingTouchdowns", "longRushing")]
                if kind == "q":
                    ca = pa.get("completions/passingAttempts", "0/0")
                    row = [half(ca, 0), half(ca, 1)] + [num(pa.get(k)) for k in ("passingYards", "passingTouchdowns", "interceptions")] + rush
                elif kind == "o":
                    row = [num(re_.get(k)) for k in ("receptions", "receivingTargets", "receivingYards", "receivingTouchdowns", "longReception")] + rush
                    row += [num(kr.get("kickReturnTouchdowns")), num(pr.get("puntReturnTouchdowns"))]
                elif kind == "k":
                    row = [num(ki.get("totalKickingPoints")), half(ki.get("fieldGoalsMade/fieldGoalAttempts", "0/0"), 0)]
                else:
                    row = [num(de.get("totalTackles")), num(de.get("sacks")), num(pi.get("interceptions"))]
                # (a man in the game who never had the ball has noughts in ESPN's log of him, and isn't in its box score at all: he's in with them here too)
                here[pid] = (kind, row)
    return out


def sheet(d, lg, squads=None):
    """{team: {player: [flags, numbers, name, short name, shirt, position]}}: a game's box score as the app reads it (Espn.parseBasketball, parseHockey, parseFootball)."""
    out = {}
    for t in (d.get("boxscore") or {}).get("players", []):
        here = out.setdefault(str(t["team"]["id"]), {})
        for s in t.get("statistics", []):
            for a in s.get("athletes", []):
                p, v = a["athlete"], a.get("stats") or []
                pid = str(p.get("id") or "")
                if not pid:
                    continue
                pos = (p.get("position") or {}).get("abbreviation") or ("G" if s.get("name") == "goalies" else CALLED.get(((squads or {}).get(str(t["team"]["id"]), {}).get(pid) or [""])[0], ""))
                m = here.setdefault(pid, [0, [0] * len(LAST[lg]), p.get("displayName") or "", p.get("shortName") or "", str(p.get("jersey") or ""), pos])
                r = dict(zip(s.get("keys") or [], v))
                if lg in ("nba", "wnba"):
                    m[0], m[1] = (1 if a.get("starter") else 0) | (2 if a.get("didNotPlay") else 4), [num(r.get("minutes"))]
                elif lg == "nhl":
                    r = dict(zip(s.get("labels") or [], v))
                    m[1] = [clock(r["TOI"]) if "TOI" in r else m[1][0], num(r["SA"]) if "SA" in r else m[1][1]]
                    m[0] = (1 if a.get("starter") else 0) | (4 if m[1][0] > 0 or m[1][1] > 0 else 0)
                else:
                    m[0] = 4
                    for i, (group, key, half_) in enumerate((("passing", "completions/passingAttempts", 1), ("rushing", "rushingAttempts", None), ("receiving", "receivingTargets", None),
                                                             ("kicking", "fieldGoalsMade/fieldGoalAttempts", 1), ("kicking", "extraPointsMade/extraPointAttempts", 1), ("defensive", "totalTackles", None))):
                        if s.get("name") == group and key in r:
                            m[1][i] = num(r[key]) if half_ is None else half(r[key], half_)
    return out


class Games:
    """Every player's games this season, kept in the file of the side he last played for."""
    def __init__(self, out, lg):
        self.out, self.lg, self.teams = out, lg, {}
        os.makedirs(os.path.join(out, "form", lg), exist_ok=True)
        self.head = self.load("%s.json" % lg) or {"v": 1, "at": "", "to": "", "s": 0, "sn": "", "t": {}}
        self.done = set((self.load("%s-done.json" % lg) or {"g": []})["g"])
        self.where = {p: t for t, l in self.head["t"].items() for p in l.split(",") if p}
        self.new = 0

    def path(self, f): return os.path.join(self.out, "form", f)

    def load(self, f):
        return json.load(open(self.path(f), encoding="utf-8")) if os.path.exists(self.path(f)) else None

    def team(self, t):
        if t not in self.teams:
            f = self.load("%s/%s.json" % (self.lg, t)) or {"to": "", "g": [], "p": {}, "l": [], "m": {}, "s": [], "ab": ""}
            rows = {}
            for pid, s in f["p"].items():
                kind, l = s.split("|")
                rows[pid] = [kind, [r.split(" ") for r in l.split(";") if r]]
                rows[pid][1] = [[f["g"][int(r[0])]] + r[1:] for r in rows[pid][1]]
            men = {p: x.split("|") for p, x in f["m"].items()}
            self.teams[t] = {"to": f["to"], "p": rows, "ab": f["ab"], "l": [[f["g"][x[0]], x[1], x[2]] for x in f["l"]], "m": men, "s": f["s"]}
        return self.teams[t]

    def add(self, d, squads=None):
        gid = str(d["header"]["id"])
        c, home, away = parts(d)
        if gid in self.done or not c["status"]["type"].get("completed"):
            return False
        year = d["header"]["season"]["year"]
        if year > self.head["s"]:   # a new season starts it again
            name = "%d-%02d" % (year - 1, year % 100) if self.lg in ("nba", "nhl") else str(year)
            self.head, self.done, self.teams, self.where = {"v": 1, "at": "", "to": "", "s": year, "sn": name, "t": {}}, set(), {}, {}
            for f in glob.glob(self.path("%s/*.json" % self.lg)):
                os.remove(f)
        elif year < self.head["s"]:
            return False
        got, code = lines(d, self.lg, squads), {str(t["team"]["id"]): t["team"].get("abbreviation", "") for t in c["competitors"]}
        score = {str(t["team"]["id"]): num(t.get("score")) for t in c["competitors"]}
        named, box = {str(t["team"]["id"]): t["team"].get("displayName") or "" for t in c["competitors"]}, sheet(d, self.lg, squads)
        if not any(got.values()):
            return False
        # (at a neutral ground nobody's away: ESPN's logs say so too)
        for t, o, at in ((home, away, "v"), (away, home, "v" if c.get("neutralSite") else "@")):
            game, T = "%s,%s,%s,%s" % (gid, c["date"], code.get(o, ""), at), self.team(t)
            T["to"], T["ab"] = max(T["to"], c["date"][:10]), code.get(t, "")
            T["s"] = sorted(T["s"] + ["%s,%s,%s,%s" % (gid, c["date"], score.get(t, 0), score.get(o, 0))], key=lambda x: (x.split(",")[1], x), reverse=True)
            if box.get(t):
                clean = lambda x: re.sub(r"[|;]", " ", str(x))
                T["m"].update({p: [clean(x) for x in r[2:]] for p, r in box[t].items()})
                T["l"] = sorted(T["l"] + [[game, named.get(o, ""), ";".join(" ".join(str(x) for x in [p, r[0]] + r[1]) for p, r in box[t].items())]], key=lambda x: (x[0].split(",")[1], x[0]), reverse=True)[:3]
                here = {r.split(" ")[0] for x in T["l"] for r in x[2].split(";")}
                T["m"] = {p: x for p, x in T["m"].items() if p in here}
            for pid, r in got.get(t, {}).items():
                was = self.where.get(pid)
                if not r[0]:   # (in the game with no position and nothing against his name: only if he's known)
                    if was is None:
                        continue
                    k = self.team(was)["p"][pid][0]
                    r = (k, [0] * len(COLS[self.lg][k].split(",")))
                if was and was != t:
                    T["p"][pid] = self.team(was)["p"].pop(pid)
                self.where[pid] = t
                his = T["p"].setdefault(pid, [r[0], []])
                if his[0] != r[0]:
                    # (moved position: his old games are put in the new one's columns, by name)
                    old, new = COLS[self.lg][his[0]].split(","), COLS[self.lg][r[0]].split(",")
                    his[1] = [[g[0]] + [g[1 + old.index(k)] if k in old and old.index(k) + 1 < len(g) else "0" for k in new] for g in his[1]]
                    his[0] = r[0]
                row = [str(x) for x in r[1]]
                while len(row) > 9 and self.lg == "nfl" and row[-1] == "0":
                    row.pop()
                his[1].append([game] + row)
        self.head["to"] = max(self.head["to"], c["date"][:10])
        self.done.add(gid)
        self.new += 1
        return True

    def save(self, day):
        w = lambda f, o: open(self.path(f), "w", encoding="utf-8").write(json.dumps(o, separators=(",", ":"), ensure_ascii=False))
        self.head["at"] = day
        by = {}
        for p, t in self.where.items():
            by.setdefault(t, []).append(p)
        self.head["t"] = {t: ",".join(sorted(l, key=int)) for t, l in sorted(by.items(), key=lambda x: int(x[0]))}
        w("%s.json" % self.lg, self.head)
        if self.new:
            w("%s-done.json" % self.lg, {"g": sorted(self.done)})
        for t, T in self.teams.items():
            games = sorted({r[0] for x in T["p"].values() for r in x[1]} | {x[0] for x in T["l"]}, key=lambda g: (g.split(",")[1], g), reverse=True)
            at = {g: i for i, g in enumerate(games)}
            men = {p: x[0] + "|" + ";".join(" ".join([str(at[r[0]])] + r[1:]) for r in sorted(x[1], key=lambda r: at[r[0]])) for p, x in sorted(T["p"].items(), key=lambda x: int(x[0]))}
            w("%s/%s.json" % (self.lg, t), {"v": 1, "to": T["to"], "ab": T["ab"], "c": COLS[self.lg], "g": games, "p": men,
                                                        "l": [[at[x[0]], x[1], x[2]] for x in T["l"]], "m": {p: "|".join(x) for p, x in sorted(T["m"].items(), key=lambda x: int(x[0]))}, "s": T["s"]})


def squads_of(gid, sides):
    """The NFL's: who was in the game, from each side's roster for it: {team: {player: (position, didn't play)}}."""
    out = {}
    for t in sides:
        j = get("https://sports.core.api.espn.com/v2/sports/football/leagues/nfl/events/%s/competitions/%s/competitors/%s/roster?lang=en&region=us" % (gid, gid, t))
        out[t] = {str(e["playerId"]): (re.sub(r".*/positions/(\d+).*", r"\1", (e.get("position") or {}).get("$ref", "")), 1 if e.get("didNotPlay") or e.get("valid") is False else 0)
                  for e in j.get("entries", [])}
        time.sleep(0.3)
    return out


READ = {"nba": read_ball, "wnba": read_ball, "nhl": read_ice, "nfl": read_throws}


class Book:
    def __init__(self, out, lg):
        self.out, self.lg, self.teams = out, lg, {}
        os.makedirs(os.path.join(out, "shots", lg), exist_ok=True)
        self.head = self.load("%s.json" % lg) or {"v": 1, "s": 0, "to": "", "z": ZONES[lg], "lg": {}, "t": {}}
        had = self.load("%s-done.json" % lg) or {"g": [], "p": {}}
        self.done, self.at = set(had["g"]), had["p"]
        self.new = 0

    def path(self, f): return os.path.join(self.out, "shots", f)

    def load(self, f):
        return json.load(open(self.path(f), encoding="utf-8")) if os.path.exists(self.path(f)) else None

    def team(self, t):
        if t not in self.teams:
            self.teams[t] = self.load("%s/%s.json" % (self.lg, t)) or {"v": 1, "to": "", "n": 0, "p": {}}
        return self.teams[t]

    def add(self, d):
        gid = str(d["header"]["id"])
        c, home, away = parts(d)
        if gid in self.done or not c["status"]["type"].get("completed"):
            return False
        year = d["header"]["season"]["year"]
        if year > self.head["s"]:   # a new season starts it again
            self.head = {"v": 1, "s": year, "to": "", "z": ZONES[self.lg], "lg": {}, "t": {}}
            self.done, self.teams, self.at = set(), {}, {}
            for f in glob.glob(self.path("%s/*.json" % self.lg)):
                os.remove(f)
        elif year < self.head["s"]:
            return False
        men, shots = READ[self.lg](d, self.lg)
        if not shots:
            return False
        day, k, n = c["date"][:10], 4 if self.lg == "nfl" else 2, ZONES[self.lg]
        blank = lambda: [[0] * n for _ in range(k)]
        lg = self.head["lg"] or {"n": 0, "a": blank()}
        for t, o in ((home, away), (away, home)):
            here, them = self.head["t"].setdefault(t, {"n": 0, "o": blank(), "d": blank()}), self.head["t"].setdefault(o, {"n": 0, "o": blank(), "d": blank()})
            here["n"] += 1
            lg["n"] += 1
            T = self.team(t)
            T["n"], T["to"] = T["n"] + 1, max(T["to"], day)
            got, threw = {}, {}
            for s in shots.get(t, []):
                for i in range(k):
                    here["o"][i][s[2]] += s[3][i]
                    them["d"][i][s[2]] += s[3][i]
                    lg["a"][i][s[2]] += s[3][i]
                if s[0]:
                    got[s[0]] = got.get(s[0], "") + s[1]
                if len(s) > 4 and s[4]:
                    threw[s[4]] = threw.get(s[4], "") + s[1]
            for pid, name in men.get(t, {}).items():
                if self.lg == "nfl" and pid not in got and pid not in threw:
                    continue
                row = T["p"].setdefault(pid, [name, ""] if self.lg != "nfl" else [name, "", ""])
                # (a man who's been at two clubs has shots in both their files)
                if t not in self.at.setdefault(pid, []):
                    self.at[pid].append(t)
                    if len(self.at[pid]) > 1:
                        self.head.setdefault("w", {})[pid] = list(self.at[pid])
                row[0] = name
                if self.lg != "nfl" or pid in got:
                    row[1] += "!" + got.get(pid, "")
                if self.lg == "nfl" and pid in threw:
                    row[2] += "!" + threw[pid]
        self.head["lg"], self.head["to"] = lg, max(self.head["to"], day)
        self.done.add(gid)
        self.new += 1
        return True

    def save(self):
        w = lambda f, o: open(self.path(f), "w", encoding="utf-8").write(json.dumps(o, separators=(",", ":"), ensure_ascii=False))
        w("%s.json" % self.lg, self.head)
        w("%s-done.json" % self.lg, {"g": sorted(self.done), "p": self.at})
        for t, o in self.teams.items():
            w("%s/%s.json" % (self.lg, t), o)


def get(url):
    for n in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
                return json.load(r)
        except Exception as e:
            last = e
            time.sleep(2 + 4 * n)
    raise last


def update(book, form, days):
    base = "https://site.api.espn.com/apis/site/v2/sports/" + PATH[book.lg]
    to = book.head["to"] and datetime.date.fromisoformat(book.head["to"])
    today = datetime.datetime.now(datetime.timezone.utc).date()
    day = max(to - datetime.timedelta(days=2), today - datetime.timedelta(days=days)) if to else today - datetime.timedelta(days=days)
    while day <= today:
        for e in get(base + "/scoreboard?limit=200&dates=" + day.strftime("%Y%m%d")).get("events", []):
            gid = str(e["id"])
            if not e["status"]["type"].get("completed") or (e.get("season") or {}).get("type") not in (2, 3, 5) or gid in book.done and gid in form.done:
                continue
            if ((e["competitions"][0].get("type") or {}).get("abbreviation") or "").upper() == "ALLSTAR":
                continue
            time.sleep(0.6)
            d = get(base + "/summary?event=" + gid)
            if stars(d):
                continue
            shot = gid not in book.done and book.add(d)
            c, home, away = parts(d)
            if gid not in form.done and not form.add(d, squads_of(gid, (home, away)) if book.lg == "nfl" and c["status"]["type"].get("completed") else None) or not shot and gid not in book.done:
                print("  nothing read from", book.lg, gid)
        day += datetime.timedelta(days=1)
        time.sleep(0.3)


def saved_squads(data, gid):
    f = os.path.join(data, "nfl-squads", gid + ".json")
    return {t: {p: tuple(x) for p, x in l.items()} for t, l in json.load(open(f)).items()} if os.path.exists(f) else None


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("out")
    a.add_argument("--data")
    a.add_argument("--update", action="store_true")
    a.add_argument("--leagues", default="nba,wnba,nhl,nfl")
    a.add_argument("--days", type=int, default=10)
    q = a.parse_args()
    today = datetime.datetime.now(datetime.timezone.utc)
    for lg in q.leagues.split(","):
        b, f_ = Book(q.out, lg), Games(q.out, lg)
        if q.data:
            for i in json.load(open(os.path.join(q.data, "ids.json")))[lg]:
                f = os.path.join(q.data, lg, i[0] + ".json.gz")
                if i[2] in (2, 3, 5) and os.path.exists(f):
                    d = json.load(gzip.open(f))
                    if stars(d):
                        continue
                    b.add(d)
                    f_.add(d, saved_squads(q.data, i[0]) if lg == "nfl" else None)
        season = today.month in MONTHS[lg]
        if q.update and season:
            update(b, f_, q.days)
        if b.new:
            b.save()
        # (the day it was last looked at goes in, new games or not, so the app knows the file's still being kept up)
        if f_.new or season and f_.head["at"] != today.date().isoformat():
            f_.save(today.date().isoformat())
        print(lg, "%d games added to the shots, %d to the last games, %d in them, to %s" % (b.new, f_.new, len(f_.done), f_.head["to"]))
