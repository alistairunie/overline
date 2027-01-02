"""Two things made from the same read of each finished game.

1. Where it all happens, for the maps on a player's card, his page in Teams and a game's Maps tab. From ESPN's play by play: every shot in the NBA, the WNBA,
   the NHL (8.6.35), the NBL and soccer (8.6.38) by its place, and the NFL's throws (8.6.35) and runs (8.6.38) by the side and depth it says in words. From its
   scorecards: the eight parts of the ground a batter's runs go to, in the Big Bash and the internationals (8.6.38).
2. Every player's games this season with his numbers (form/), so a phone doesn't fetch a game log for each player: opening one NBA game used to read 25 of
   them, and the 100% list 81. The NBA, the WNBA, the NHL and the NFL.

    python3 tools/data/shots_seed.py OUT_DIR --data /home/claude/pbp            (whole, from saved summaries: <league>/<game>.json.gz and ids.json)
    python3 tools/data/shots_seed.py OUT_DIR --update                           (the site's job: only the games since, each read once)

    shots/<league>.json        {"v": 1, "s": season, "to": last day in it, "z": how many zones, "lg": {"n", "a"}, "t": {team: {"n": games, "o": [a, m], "d": [a, m]}}, "w": {player: [teams]}}:
                               attempts and makes by zone, a team's own ("o") and what it gives up ("d"), and the league's ("lg", both sides of every game).
                               The NFL's are targets, catches, yards and touchdowns by cell, so "o" and "d" have four lists, and its runs are beside them: "ra" in "lg",
                               "ro" and "rd" in a team: carries, yards and touchdowns by lane. Soccer's are shots, on target and goals. Cricket's are scoring shots,
                               runs, fours and sixes, the zones from the batter's leg side round (so a left-hander's go with a right-hander's), "n" is innings,
                               and "p" beside "t" is the season before, the same way. "w" has the men who've played for more than one side.
                               8.6.51, for a game's Overview: beside "o" and "d" a team has "ho" and "hd", how its shots came about and how the ones it gave up did (HOW kinds: how_ball,
                               how_ice, how_pitch), [attempts by kind, points or goals by kind], with the league's in "lg"'s "h". "b" and "v" are its own numbers and what it's given up,
                               [games, sums...] in the order "bc" has their names (SIDE). The NFL has no "ho": its cells and lanes say it already.
    shots/<league>/<team>.json {"v": 1, "to", "n", "p": {player: [name, shots]}}, in soccer [name, shots, the shots he set up] (8.6.60: "-" for a game from before they were kept), in basketball [name, shots, how] (a digit a shot, with the same "!"s), in the NFL [name, catches, throws, runs] and in cricket [name, shots, "L" or "R"]
    shots/<league>-done.json   the games that are in them, for the job only

   A soccer side plays in several competitions and a man's map is all of them, so its players are in shots/soccer/<team>.json whatever the game, and "w" and the
   sides' own leagues ("l") in shots/soccer.json. shots/eng.1.json and the rest have each competition's own games by zone and nothing else.

    form/<league>.json         {"v": 1, "at": the day it was last looked at, "to": last day in it, "s": season, "sn": what it's called, "t": {team: "player,player"}}
    form/<league>/<team>.json  {"v": 1, "to", "c": {kind: its columns}, "g": ["game,start,other side,@ or v"], "p": {player: "kind|game num num;game num num"}}:
                               a player's games are in the file of the side he last played for, newest first, whoever he played them for. The columns are
                               the names the app has for them (Form.NAMES), and a row can stop short of the last ones when they're nought.
                               "ab" is its short name, "l" its last three games and "m" who was in them, for who's likely to play (Likely.side):
                               "l": [[game, the other side's name, "player flags num num;..."]] in the box score's order, flags 1 started, 2 didn't play,
                               4 played, and the numbers LAST has; "m": {player: "name|short name|shirt|position"}.
                               "s" is every game of the side's own, newest first: "game,start,for,against" (Insights.side's last ten and rest).
    form/<league>-done.json    the games that are in them, for the job only

A player's shots are one string, so many letters a shot (STEP), with "!" before each game he played. (Each letter is a number and 35.) What they stand for is in
enc_* here and shotsOf in the page; zone_* here and shotZone in the page have to say the same, and so does Espn.mapOf, which reads the game that's open.
"""
import argparse, datetime, glob, gzip, json, math, os, re, time, urllib.request

UA = "LivePropTracker/4.2.1 (personal use)"
# the soccer competitions ESPN gives a shot's place in. (Not in Leagues One and Two, the second divisions, Scotland, Belgium, Turkey, Saudi Arabia, Greece, Austria, Denmark, Norway,
# Sweden, Japan, India, the DFB-Pokal, the Coupe de France or the A-League Women. A cup's early rounds and small friendlies come without them too, and are passed over.)
SOCCER = ("eng.1 eng.2 esp.1 ita.1 ger.1 fra.1 aus.1 ned.1 por.1 mex.1 usa.1 usa.nwsl bra.1 arg.1 chn.1 uefa.champions uefa.europa uefa.europa.conf "
          "eng.fa eng.league_cup esp.copa_del_rey ita.coppa_italia conmebol.libertadores concacaf.champions").split()
# a side's own league, before any cup or Europe
HOME = [l for l in SOCCER if re.match(r"[a-z]+\.(\d|nwsl)$", l)]
CRICKET = ("bbl", "test", "odi", "t20i")
PATH = {"nba": "basketball/nba", "wnba": "basketball/wnba", "nbl": "basketball/nbl", "nhl": "hockey/nhl", "nfl": "football/nfl"}
ZONES = {"nba": 10, "wnba": 10, "nbl": 10, "nhl": 7, "nfl": 6}
ZONES.update({l: 8 for l in SOCCER + list(CRICKET)})
LANES = 7   # the NFL's runs
# how many numbers a shot adds to its zone
NUMS = {"nfl": 4}
NUMS.update({l: 3 for l in SOCCER})
NUMS.update({l: 4 for l in CRICKET})
STEP = {l: 3 for l in SOCCER}
STEP.update({l: 1 for l in CRICKET})   # the rest are two
# the months each one plays in, so the job doesn't ask after games in the ones it doesn't
MONTHS = {"nba": (10, 11, 12, 1, 2, 3, 4, 5, 6), "wnba": (5, 6, 7, 8, 9, 10, 11), "nhl": (10, 11, 12, 1, 2, 3, 4, 5, 6), "nfl": (9, 10, 11, 12, 1, 2), "nbl": (9, 10, 11, 12, 1, 2, 3, 4)}
# the three point line and how far out the hoop is, in ESPN's feet. (The NBL's, FIBA's line, fitted to where 13,262 shots of 2026-27 were taken and what they counted for.)
ARC = {"nba": 23.5, "wnba": 22.0, "nbl": 22.2}
HOOP = {"nba": 0.6, "wnba": 0.6, "nbl": 1.0}
ch = lambda n: chr(35 + max(0, min(91, int(n))))


# ---- basketball: x is 0 to 50 across the floor, y from the hoop, which is at 25 and about half a foot ----
def is_three(x, y, lg):
    return abs(x - 25) >= 21.5 if y <= 9 else math.hypot(x - 25, y - HOOP[lg]) >= ARC[lg]


def zone_ball(x, y, lg):
    if is_three(x, y, lg):
        return (5 if x < 25 else 6) if y <= 9 else 7 if x < 16 else 9 if x > 34 else 8
    if math.hypot(x - 25, y - HOOP[lg]) <= 5:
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


# and a run: left end, left tackle, left guard, up the middle, right guard, right tackle, right end
RUN_AT = ["left end", "left tackle", "left guard", "up the middle", "right guard", "right tackle", "right end"]


def enc_run(lane, td, yards): return ch(lane * 2 + (1 if td else 0)) + ch(max(-10, min(80, yards)) + 10)


# ---- soccer: x is how far up the pitch, 100 at the goal he's shooting at, and y runs from his right to his left ----
def snap_pitch(x, y): return round((max(50, min(100, x)) - 50) * 1.8) / 1.8 + 50, round(max(0, min(100, y)) * 0.9) / 0.9


def zone_pitch(x, y, pen):
    """The six yard box, the middle of the box, its left and right, outside it (the middle, left, right), and a penalty. Cut where ESPN's words for 9,811 shots change over."""
    if pen: return 7
    w = abs(y - 50)
    if x >= 83.5 and w <= 29.5:
        return (0 if x >= 94.3 else 1) if w <= 13 else 2 if y > 50 else 3
    return 4 if w <= 18 else 5 if y > 50 else 6


def enc_pitch(x, y, how, head):
    """how: 0 wide or off the frame, 1 blocked, 2 saved, 3 a goal, 4 a penalty put wide, 5 one that went in, 6 one that was saved."""
    return ch(round((x - 50) * 1.8)) + ch(round(y * 0.9)) + ch(how + (7 if head else 0))


# ---- cricket: ESPN's eight parts of the ground go round from a right-hander's fine leg to his third man, whoever's batting ----
def enc_hit(zone, runs): return ch(zone * 8 + max(0, min(7, runs)))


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


# How a shot came about (8.6.51, for a game's Overview). ESPN has a word for each one ("Pullup Jump Shot", "Cutting Layup Shot") and the clock says which were on the
# break. Pick and roll by name is only in the NBA's own tracking, which can't be used with betting: what comes off one is here, the pull-ups and drives of the man with
# the ball and the rolls to the hoop.
HOW = {"nba": 7, "wnba": 7, "nbl": 7, "nhl": 6}
HOW.update({l: 8 for l in SOCCER})
BREAK = 7   # seconds after a steal or a defensive rebound


def how_ball(ty, text, quick, again):
    """0 spot-up, 1 pull-up, 2 drive, 3 cut or roll, 4 post-up, 5 on the break, 6 putback."""
    t = (ty + " " + text).lower()
    if "putback" in t or "tip shot" in t or "tip dunk" in t or "tip layup" in t or "tip in" in t or again:
        return 6
    if quick:
        return 5
    if ty == "Shot":   # the NBL's word for a man going to the hoop (half of them are from inside four feet)
        return 2
    if "cutting" in t or "alley" in t:
        return 3
    if "pullup" in t or "step back" in t:
        return 1
    if "driving" in t or "floating" in t or "running" in t:
        return 2
    if "turnaround" in t or "fade" in t or "hook" in t:
        return 4
    return 3 if "layup" in t or "dunk" in t or "finger roll" in t else 0


def secs(v):
    """What's left on the clock, in seconds: "5:32", or "32.1" inside the last minute."""
    try:
        a = str(v).split(":")
        return float(a[0]) * 60 + float(a[1]) if len(a) > 1 else float(a[0])
    except ValueError:
        return 0.0


def hows(d):
    """[how, for each play in the game that's a shot, None for the rest]."""
    out, live, own, per = [], None, None, None
    sides = [str(c["team"]["id"]) for c in d["header"]["competitions"][0]["competitors"]]
    for p in d.get("plays", []):
        ty, text, team, at = p["type"]["text"], p.get("text") or "", str((p.get("team") or {}).get("id") or ""), secs((p.get("clock") or {}).get("displayValue"))
        low, who = ty.lower(), p.get("participants") or []
        man = str(who[0]["athlete"]["id"]) if who else ""
        if p["period"]["number"] != per:
            per, live, own = p["period"]["number"], None, None
        how = None
        if p.get("shootingPlay") and "Free Throw" not in ty:
            quick = live is not None and live[0] == team and 0 <= live[1] - at <= BREAK
            again = own is not None and own[0] == team and own[2] == man and 0 <= own[1] - at <= 2.5 and p.get("pointsAttempted") != 3 and "three point" not in text
            how, live, own = how_ball(ty, text, quick, again), None, None
        elif "defensive rebound" in low:
            live, own = (team, at), None
        elif "offensive rebound" in low:
            live, own = None, (team, at, man)
        elif "steal" in text.lower():
            live, own = (next((t for t in sides if t != team), ""), at), None
        elif any(w in low for w in ("turnover", "bad pass", "lost ball", "free throw", "timeout", "foul", "violation", "travel", "end")):
            live, own = None, None
        out.append(how)
    return out


def read_ball(d, lg):
    men, out, came = played(d, lg), {}, hows(d)
    for p, how in zip(d.get("plays", []), came):
        c, who = p.get("coordinate") or {}, p.get("participants") or []
        x, y = c.get("x"), c.get("y")
        # (the NBL's dunks come without a place, and some of its layups: they're at the hoop)
        if lg == "nbl" and (x is None or abs(x) > 200) and p["type"]["text"] in ("Dunk", "Layup"):
            x, y = 25, 1
        if not p.get("shootingPlay") or "Free Throw" in p["type"]["text"] or not who or x is None or abs(x) > 200 or y is None or abs(y) > 200 or p["period"]["number"] < 1:
            continue
        # (the NBA has a missed heave at the end of a quarter down to the team, not to him, so his box score hasn't got it: Espn.mapFloor)
        if lg == "nba" and "Heave" in p["type"]["text"] and not p.get("scoringPlay"):
            continue
        team, pid = str(p["team"]["id"]), str(who[0]["athlete"]["id"])
        three = p.get("pointsAttempted") == 3 or "three point" in p["text"]
        x, y = place_ball(x, y, three, lg)
        out.setdefault(team, []).append((pid, enc_ball(x, y, p.get("scoringPlay")), zone_ball(x, y, lg), [1, 1 if p.get("scoringPlay") else 0], how, (3 if three else 2) if p.get("scoringPlay") else 0))
    return men, out


def how_ice(p):
    """0 wrist, 1 snap, 2 slap, 3 a tip or a deflection, 4 a backhand, 5 on the power play whatever it was. None into an empty net."""
    t, on = p.get("text") or "", (p.get("strength") or {}).get("text")
    if on == "Empty Net":
        return None
    if on == "Power Play":
        return 5
    for i, w in ((2, r"Slap"), (1, r"Snap"), (3, r"Tip-In|Tip|Deflected|Bat|Poke"), (4, r"Backhand|Wrap-around")):
        if re.search(r"\b(%s)\b" % w, t):
            return i
    return 0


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
            raw.append((team, key, str(who[0]["athlete"]["id"]), c["x"], c["y"], ty == "Goal", how_ice(p)))
    for team, key, pid, x, y, goal, how in raw:
        if end[key] < 0:
            x, y = -x, -y
        x, y = snap_ice(x, y)
        out.setdefault(team, []).append((pid, enc_ice(x, y, goal), zone_ice(x, y), [1, 1 if goal else 0], how, 1 if goal else 0))
    return men, out


# Each side's own numbers out of the game, for how two of them compare (8.6.51): the names go in the file with them.
SIDE = {
    "ball": "PTS,FGM,FGA,3PM,3PA,FTM,FTA,OREB,REB,AST,STL,BLK,TO,PITP,FBP",
    "ice": "G,SOG,PPG,PPO,FOW,HIT,BLK,GV,TK,PIM",
    "nfl": "PTS,YDS,PLAYS,PASS,RUSH,1D,3DM,3DA,RZM,RZA,SACK,SKY,TO,PEN",
    "soc": "G,SH,SOT,POSS,COR,FOUL,YC,RC,SV,PM,PA,XM,XA",
}


def kind_of(lg):
    return "ball" if lg in ("nba", "wnba", "nbl") else "ice" if lg == "nhl" else "nfl" if lg == "nfl" else "soc" if lg in SOCCER else ""


def numbers(d, lg):
    """{team: [its numbers in SIDE's order]}, or nothing where the box hasn't both sides' in it."""
    k, out, score = kind_of(lg), {}, {}
    if not k:
        return out
    for c in d["header"]["competitions"][0]["competitors"]:
        score[str(c["team"]["id"])] = int(num(c.get("score")) or 0)
    for t in (d.get("boxscore") or {}).get("teams", []):
        v = {x.get("name"): str(x.get("displayValue") or "0") for x in t.get("statistics") or []}
        one = lambda name: num(v.get(name, "0").replace("%", "")) or 0
        two = lambda name: [num(x) or 0 for x in (re.split(r"[-/]", v.get(name, "0-0")) + ["0"])[:2]]
        tid = str(t["team"]["id"])
        if len(v) < 5 or tid not in score:
            continue
        if k == "ball":
            f, m, l = two("fieldGoalsMade-fieldGoalsAttempted"), two("threePointFieldGoalsMade-threePointFieldGoalsAttempted"), two("freeThrowsMade-freeThrowsAttempted")
            # (the NBL has every one of them down again as the team's own, and the two together as the total: 24 for a side that gave it up 12 times)
            his, own = one("turnovers"), one("teamTurnovers")
            row = [score[tid]] + f + m + l + [one("offensiveRebounds"), one("totalRebounds"), one("assists"), one("steals"), one("blocks"),
                                              his if own >= his else his + own, one("pointsInPaint"), one("fastBreakPoints")]
        elif k == "ice":
            row = [score[tid], one("shotsTotal"), one("powerPlayGoals"), one("powerPlayOpportunities"), one("faceoffsWon"), one("hits"), one("blockedShots"), one("giveaways"), one("takeaways"), one("penaltyMinutes")]
        elif k == "nfl":
            third, red, sack = two("thirdDownEff"), two("redZoneAttempts"), two("sacksYardsLost")
            row = [score[tid], one("totalYards"), one("totalOffensivePlays"), one("netPassingYards"), one("rushingYards"), one("firstDowns")] + third + red + sack + [one("turnovers"), two("totalPenaltiesYards")[1]]
        else:
            row = [score[tid], one("totalShots"), one("shotsOnTarget"), one("possessionPct"), one("wonCorners"), one("foulsCommitted"), one("yellowCards"), one("redCards"), one("saves"),
                   one("accuratePasses"), one("totalPasses"), one("accurateCrosses"), one("totalCrosses")]
        out[tid] = row
    return out if len(out) == 2 else {}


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


RUN = re.compile(r"([A-Z][A-Za-z']*\.\s?(?:St\.\s?)?[A-Z][A-Za-z'\-]+(?:\s(?:Jr|Sr|II|III|IV)\.?)?) (?:scrambles )?(%s)\b" % "|".join(RUN_AT))


def read_throws(d, lg):
    """The throws by team, and the runs in "runs": {team: [(who, letters, lane, [carries, yards, touchdowns])]}."""
    men, out, runs = played(d, lg), {}, {}
    out["runs"] = runs
    for dr in (d.get("drives") or {}).get("previous", []):
        for p in dr.get("plays", []):
            t, ty = p.get("text") or "", (p.get("type") or {}).get("text") or ""
            if "No Play" in t or ty == "Penalty" and "enforced" in t and "No Play" in t:
                continue
            team = str((((p.get("start") or {}).get("team")) or {}).get("id") or (dr.get("team") or {}).get("id") or "")
            if team not in men:
                continue
            m = THROW.search(t)
            if not m:
                # (what stood, where a run was looked at again)
                t = t.split("REVERSED.")[-1] if "REVERSED." in t and RUN.search(t.split("REVERSED.")[-1]) else t
                m = RUN.search(t)
                if m:
                    y, lane = re.search(r" for (-?\d+) yards?", t[m.end():]), RUN_AT.index(m.group(2))
                    yards, td = int(y.group(1)) if y else 0, "TOUCHDOWN" in t and "Fumble" not in ty and "Penalty" not in ty
                    runs.setdefault(team, []).append((match_man(m.group(1), men[team]), enc_run(lane, td, yards), lane, [1, yards, 1 if td else 0]))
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


def how_pitch(t, pen):
    """0 open play in the box, 1 a cross, 2 a through ball, 3 from outside the box, 4 a fast break, 5 a corner, 6 a free kick, 7 a penalty."""
    if pen:
        return 7
    if "from a direct free kick" in t or "following a set piece situation" in t:
        return 6
    if "following a corner" in t:
        return 5
    if "following a fast break" in t:
        return 4
    if "with a through ball" in t:
        return 2
    if "with a cross" in t:
        return 1
    return 3 if "outside the box" in t or "more than" in t or " yards" in t else 0


# who the words say set a shot up: "Assisted by Bruno Guimaraes with a cross following a corner."
SET_UP = re.compile(r"Assisted by ([^.]+?)(?: with an? | following an? | from an? |\.|$)")


def read_pitch(d, lg):
    """Every shot but the own goals, and under "setups" the ones each man set up for somebody else, in the same letters (8.6.60). A play has names and no numbers, so who it was is looked up
    on his side's team sheet."""
    men, ids, side, out, sets = {}, {}, {}, {}, {}
    for r in d.get("rosters", []):
        t = str(r["team"]["id"])
        side[r["team"].get("displayName")] = t
        for a in r.get("roster", []):
            p = a["athlete"]
            ids.setdefault(t, {})[p.get("displayName")] = str(p.get("id"))
            on = a.get("subbedIn")
            if a.get("starter") or (on.get("didSub") if isinstance(on, dict) else on):
                men.setdefault(t, {})[str(p.get("id"))] = p.get("displayName")
    for c in d.get("commentary", []):
        p = c.get("play") or {}
        ty, x, y = (p.get("type") or {}).get("text") or "", p.get("fieldPositionX"), p.get("fieldPositionY")
        team = side.get((p.get("team") or {}).get("displayName"))
        if x is None or y is None or not team or not ty.startswith(("Shot", "Goal", "Penalty")):
            continue
        pen, goal = ty.startswith("Penalty"), ty.startswith("Goal") or ty == "Penalty - Scored"
        how = (5 if goal else 6 if ty == "Penalty - Saved" else 4) if pen else 3 if goal else 2 if ty == "Shot On Target" else 1 if ty == "Shot Blocked" else 0
        on = goal or how in (2, 6)
        who = [w["athlete"].get("displayName") for w in p.get("participants") or [] if w.get("athlete")]
        x, y = snap_pitch(x, y)
        said = c.get("text") or p.get("text") or ""
        out.setdefault(team, []).append((ids[team].get(who[0]) if who else None, enc_pitch(x, y, how, " header " in said), zone_pitch(x, y, pen),
                                         [1, 1 if on else 0, 1 if goal else 0], how_pitch(said, pen), 1 if goal else 0))
        by = None if pen else SET_UP.search(said)
        by = ids[team].get(by.group(1).strip()) or (ids[team].get(who[1]) if len(who) > 1 else None) if by else None
        if by:
            sets.setdefault(team, {})[by] = sets.get(team, {}).get(by, "") + enc_pitch(x, y, how, " header " in said)
    if out:
        out["setups"] = sets
    return men, out


def read_ground(d, lg):
    """{side: [each innings: {player: (name, hand, letters, [zone, runs]...)}]}"""
    out = {}
    for r in d.get("rosters", []):
        t = str(r["team"]["id"])
        for a in r.get("roster", []):
            p = a["athlete"]
            hand = next((x.get("shortDescription", "")[:1].upper() for x in p.get("style") or [] if x.get("type") == "batting"), "")
            for per in a.get("linescores") or []:
                for ls in per.get("linescores") or []:
                    st = ls.get("statistics") or {}
                    faced = next((x.get("value") for c in st.get("categories") or [] for x in c.get("stats") or [] if x.get("name") == "ballsFaced"), 0)
                    if not faced or hand not in ("L", "R"):
                        continue
                    hits = []
                    for z, part in enumerate((st.get("batting") or {}).get("wagonZone") or []):
                        for v, n in enumerate(part.get("runsSummary") or []):
                            hits += [(z if hand == "R" else 7 - z, v)] * (int(n) if v else 0)
                    out.setdefault(t, {}).setdefault(per.get("period"), {})[str(p["id"])] = (p.get("displayName"), hand, "".join(enc_hit(*h) for h in hits), hits)
    return out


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


READ = {"nba": read_ball, "wnba": read_ball, "nbl": read_ball, "nhl": read_ice, "nfl": read_throws}
READ.update({l: read_pitch for l in SOCCER})


def put(path, o):
    open(path, "w", encoding="utf-8").write(json.dumps(o, separators=(",", ":"), ensure_ascii=False))


def had(path):
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else None


class Squads:
    """The soccer sides' players, whichever competition a game was in: shots/soccer/<team>.json, shots/soccer.json and shots/soccer-done.json."""
    def __init__(self, out):
        self.dir, self.teams = os.path.join(out, "shots", "soccer"), {}
        os.makedirs(self.dir, exist_ok=True)
        self.head = had(self.dir + ".json") or {"v": 1, "to": "", "w": {}, "l": {}}
        self.at = (had(self.dir + "-done.json") or {"p": {}})["p"]
        self.new = 0

    def team(self, t):
        if t not in self.teams:
            self.teams[t] = had(os.path.join(self.dir, t + ".json")) or {"v": 1, "to": "", "s": 0, "n": 0, "p": {}}
        return self.teams[t]

    def add(self, lg, year, day, t, men, got, sets):
        home = self.head["l"].get(t)
        if lg in HOME:
            self.head["l"][t] = lg
        elif not home and not lg.startswith(("uefa.", "conmebol.", "concacaf.")):
            return   # a small club in a cup: there's nowhere in the app its players have a page
        T, ours = self.team(t), not lg.startswith(("conmebol.", "concacaf."))   # (those two go by the calendar year, whatever the clubs' own leagues do)
        if ours and year > T["s"]:   # its new season starts it again
            for p in T["p"]:
                if t in self.at.get(p, []):
                    self.at[p].remove(t)
                    self.seen(p)
            T = self.teams[t] = {"v": 1, "to": "", "s": year, "n": 0, "p": {}}
        elif ours and year < T["s"]:
            return
        T["n"], T["to"] = T["n"] + 1, max(T["to"], day)
        for pid, name in men.items():
            row = T["p"].setdefault(pid, [name, ""])
            row[0] = name
            # (and the shots he set up, a game at a time as his own are. A file from before they were kept has none for the games in it: "-" says so)
            if len(row) < 3:
                row.append("!-" * row[1].count("!"))
            row[1] += "!" + got.get(pid, "")
            row[2] += "!" + sets.get(pid, "")
            if t not in self.at.setdefault(pid, []):
                self.at[pid].append(t)
                self.seen(pid)
        self.head["to"] = max(self.head["to"], day)
        self.new += 1

    def seen(self, pid):
        """A man who's been at two clubs this season has shots in both their files."""
        if len(self.at[pid]) > 1:
            self.head["w"][pid] = list(self.at[pid])
        else:
            self.head["w"].pop(pid, None)
        if not self.at[pid]:
            del self.at[pid]

    def save(self):
        put(self.dir + ".json", self.head)
        put(self.dir + "-done.json", {"p": self.at})
        for t, o in self.teams.items():
            put(os.path.join(self.dir, t + ".json"), o)


class Book:
    def __init__(self, out, lg, squads=None):
        self.out, self.lg, self.teams, self.squads = out, lg, {}, squads
        os.makedirs(os.path.join(out, "shots", "soccer" if squads else lg), exist_ok=True)
        self.head = had(self.path("%s.json" % lg)) or {"v": 1, "s": 0, "to": "", "z": ZONES[lg], "lg": {}, "t": {}}
        was = had(self.path("%s-done.json" % lg)) or {"g": [], "p": {}}
        self.done, self.at = set(was["g"]), was.get("p", {})
        self.new = 0

    def path(self, f): return os.path.join(self.out, "shots", f)

    def team(self, t):
        if t not in self.teams:
            self.teams[t] = had(self.path("%s/%s.json" % (self.lg, t))) or {"v": 1, "to": "", "n": 0, "p": {}}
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
            for f in glob.glob(self.path("%s/*.json" % self.lg)) if not self.squads else []:
                os.remove(f)
        elif year < self.head["s"]:
            return False
        men, shots = READ[self.lg](d, self.lg)
        runs, sets = shots.pop("runs", {}), shots.pop("setups", {})
        if not shots:
            return False
        nfl = self.lg == "nfl"
        day, k, n = c["date"][:10], NUMS.get(self.lg, 2), ZONES[self.lg]
        blank, lanes = lambda: [[0] * n for _ in range(k)], lambda: [[0] * LANES for _ in range(3)]
        lg = self.head["lg"] or {"n": 0, "a": blank()}
        fresh = lambda: {"n": 0, "o": blank(), "d": blank()}
        nh, box = HOW.get(self.lg, 0), numbers(d, self.lg)
        came = lambda: [[0] * nh for _ in range(2)]
        if box:
            self.head["bc"] = SIDE[kind_of(self.lg)]
        for t, o in ((home, away), (away, home)):
            here, them = self.head["t"].setdefault(t, fresh()), self.head["t"].setdefault(o, fresh())
            here["n"] += 1
            if box:   # its own numbers in "b" and what it gave up in "v", with how many games they're out of
                for name, of in (("b", t), ("v", o)):
                    had = here.get(name) or [0] * (len(box[of]) + 1)
                    here[name] = [round(a + b, 1) for a, b in zip(had, [1] + box[of])]
            lg["n"] += 1
            got, threw, ran, how = {}, {}, {}, {}
            for s in shots.get(t, []):
                if nh and s[4] is not None:
                    for row, name in ((here, "ho"), (them, "hd"), (lg, "h")):
                        if name not in row:
                            row[name] = came()
                        row[name][0][s[4]] += 1
                        row[name][1][s[4]] += s[5]
                    if s[0]:
                        how[s[0]] = how.get(s[0], "") + str(s[4])
                for i in range(k):
                    here["o"][i][s[2]] += s[3][i]
                    them["d"][i][s[2]] += s[3][i]
                    lg["a"][i][s[2]] += s[3][i]
                if s[0]:
                    got[s[0]] = got.get(s[0], "") + s[1]
                if nfl and s[4]:
                    threw[s[4]] = threw.get(s[4], "") + s[1]
            for s in runs.get(t, []):
                for i in range(3):
                    here.setdefault("ro", lanes())[i][s[2]] += s[3][i]
                    them.setdefault("rd", lanes())[i][s[2]] += s[3][i]
                    lg.setdefault("ra", lanes())[i][s[2]] += s[3][i]
                if s[0]:
                    ran[s[0]] = ran.get(s[0], "") + s[1]
            if self.squads:
                self.squads.add(self.lg, year, day, t, men.get(t, {}), got, sets.get(t, {}))
                continue
            T = self.team(t)
            T["n"], T["to"] = T["n"] + 1, max(T["to"], day)
            for pid, name in men.get(t, {}).items():
                if nfl and pid not in got and pid not in threw and pid not in ran:
                    continue
                row = T["p"].setdefault(pid, [name, ""] if not nfl else [name, "", ""])
                # (a man who's been at two clubs has shots in both their files)
                if t not in self.at.setdefault(pid, []):
                    self.at[pid].append(t)
                    if len(self.at[pid]) > 1:
                        self.head.setdefault("w", {})[pid] = list(self.at[pid])
                row[0] = name
                if not nfl or pid in got:
                    row[1] += "!" + got.get(pid, "")
                if kind_of(self.lg) == "ball":   # (how each of them came about, a digit a shot, game by game as they are)
                    if len(row) < 3:
                        row.append("!" * (row[1].count("!") - 1))
                    row[2] += "!" + how.get(pid, "")
                if nfl and pid in threw:
                    row[2] += "!" + threw[pid]
                if nfl and pid in ran:
                    if len(row) < 4:
                        row.append("")
                    row[3] += "!" + ran[pid]
        self.head["lg"], self.head["to"] = lg, max(self.head["to"], day)
        self.done.add(gid)
        self.new += 1
        return True

    def save(self):
        put(self.path("%s.json" % self.lg), self.head)
        put(self.path("%s-done.json" % self.lg), {"g": sorted(self.done)} if self.squads else {"g": sorted(self.done), "p": self.at})
        for t, o in self.teams.items():
            put(self.path("%s/%s.json" % (self.lg, t)), o)


KEEP = 40   # a batter's innings: his last so many


class Ground(Book):
    """Cricket: this season and the one before, as a batter has only so many innings in one. The Big Bash's season is the year it starts in, the internationals' the year."""
    def add(self, d):
        gid = str(d["header"]["id"])
        c, home, away = parts(d)
        if gid in self.done or c["status"]["type"].get("state") != "post":
            return False
        day = c["date"][:10]
        year = int(day[:4]) - (1 if self.lg == "bbl" and int(day[5:7]) < 7 else 0)
        if year > self.head["s"]:
            self.head = {"v": 1, "s": year, "to": self.head["to"], "z": ZONES[self.lg], "lg": {}, "t": {}, "p": {"lg": self.head["lg"], "t": self.head["t"]} if self.head["s"] == year - 1 else {"lg": {}, "t": {}}, "w": self.head.get("w", {})}
        elif year < self.head["s"]:
            return False
        bats = read_ground(d, self.lg)
        if not bats:
            return False
        blank = lambda: [[0] * ZONES[self.lg] for _ in range(4)]
        fresh = lambda: {"n": 0, "o": blank(), "d": blank()}
        lg = self.head["lg"] or {"n": 0, "a": blank()}
        for t, o in ((home, away), (away, home)):
            here, them, T = self.head["t"].setdefault(t, fresh()), self.head["t"].setdefault(o, fresh()), self.team(t)
            T["n"], T["to"] = T["n"] + 1, max(T["to"], day)
            for per in sorted(bats.get(t, {})):
                them["n"] += 1   # (a side's "n" is the innings it's bowled in, what it gives up is out of those)
                lg["n"] += 1
                for pid, (name, hand, letters, hits) in bats[t][per].items():
                    for z, v in hits:
                        for i, x in enumerate((1, v, 1 if v == 4 else 0, 1 if v == 6 else 0)):
                            here["o"][i][z] += x
                            them["d"][i][z] += x
                            lg["a"][i][z] += x
                    row = T["p"].setdefault(pid, [name, "", hand])
                    row[0], row[2] = name, hand
                    row[1] = "!" + "!".join((row[1] + "!" + letters).split("!")[1:][-KEEP:])
                    if t not in self.at.setdefault(pid, []):
                        self.at[pid].append(t)
                        if len(self.at[pid]) > 1:
                            self.head.setdefault("w", {})[pid] = list(self.at[pid])
        self.head["lg"], self.head["to"] = lg, max(self.head["to"], day)
        self.done.add(gid)
        self.new += 1
        return True


def get(url, tries=3):
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
                return json.load(r)
        except Exception as e:
            last = e
            if n + 1 < tries:
                time.sleep(2 + 4 * n)
    raise last


SITE = "https://site.api.espn.com/apis/site/v2/sports/"
utc = lambda: datetime.datetime.now(datetime.timezone.utc)


def update(book, form, days):
    base = SITE + PATH[book.lg]
    to = book.head["to"] and datetime.date.fromisoformat(book.head["to"])
    today = utc().date()
    day = max(to - datetime.timedelta(days=2), today - datetime.timedelta(days=days)) if to else today - datetime.timedelta(days=days)
    while day <= today:
        for e in get(base + "/scoreboard?limit=200&dates=" + day.strftime("%Y%m%d")).get("events", []):
            gid = str(e["id"])
            if not e["status"]["type"].get("completed") or (e.get("season") or {}).get("type") not in (2, 3, 5) or gid in book.done and (not form or gid in form.done):
                continue
            if ((e["competitions"][0].get("type") or {}).get("abbreviation") or "").upper() == "ALLSTAR":
                continue
            time.sleep(0.6)
            d = get(base + "/summary?event=" + gid)
            if stars(d):
                continue
            shot = gid not in book.done and book.add(d)
            c, home, away = parts(d)
            if form and gid not in form.done and not form.add(d, squads_of(gid, (home, away)) if book.lg == "nfl" and c["status"]["type"].get("completed") else None) or not shot and gid not in book.done:
                print("  nothing read from", book.lg, gid)
        day += datetime.timedelta(days=1)
        time.sleep(0.3)


# ESPN's own number for each competition, which is how a game says whose it is on the page with all of them
SOCCER_ID = {"700": "eng.1", "3914": "eng.2", "740": "esp.1", "730": "ita.1", "720": "ger.1", "710": "fra.1", "3906": "aus.1", "725": "ned.1", "715": "por.1", "760": "mex.1", "770": "usa.1", "8301": "usa.nwsl", "630": "bra.1", "745": "arg.1", "8376": "chn.1", "775": "uefa.champions", "776": "uefa.europa",
             "20296": "uefa.europa.conf", "3918": "eng.fa", "3920": "eng.league_cup", "3951": "esp.copa_del_rey", "3956": "ita.coppa_italia", "783": "conmebol.libertadores", "5699": "concacaf.champions"}


def late(start, hours):
    return utc() - datetime.datetime.fromisoformat(start.replace("Z", "+00:00")) > datetime.timedelta(hours=hours)


def update_soccer(books, days):
    """A day at a time, every competition on one page of ESPN's."""
    today, read, none = utc().date(), 0, 0
    for back in range(days, -1, -1):
        day = today - datetime.timedelta(days=back)
        for e in get(SITE + "soccer/all/scoreboard?limit=600&dates=" + day.strftime("%Y%m%d")).get("events", []):
            m = re.search(r"~l:(\d+)~", e.get("uid") or "")
            lg, gid = SOCCER_ID.get(m.group(1) if m else ""), str(e["id"])
            if not lg or not e["status"]["type"].get("completed") or gid in books[lg].done:
                continue
            time.sleep(0.6)
            try:
                d = get(SITE + "soccer/%s/summary?event=%s" % (lg, gid))
            except Exception as x:   # (one that won't come is asked for again on the next run)
                print("  no", lg, gid, str(x)[:60])
                continue
            read += 1
            if not books[lg].add(d):
                none += 1
                if late(e["date"], 30):   # it isn't coming with places: a cup's early round, mostly
                    books[lg].done.add(gid)
                    books[lg].new += 1
        time.sleep(0.3)
    print("soccer: %d games read, %d of them without a place in them" % (read, none))


# England, Australia, South Africa, West Indies, New Zealand, India, Pakistan, Sri Lanka, Zimbabwe, Bangladesh, Ireland and Afghanistan (Cricket.MEMBERS)
MEMBERS = set("1 2 3 4 5 6 7 8 9 25 29 40".split())


def update_cricket(books, days):
    """The Big Bash's season is one page. The internationals are on a page a day, under whichever day it is where they're played."""
    want, today = {}, utc().date()   # each match, and how many days ago it was last on (a Test is listed for every day of it)
    try:
        for e in get(SITE + "cricket/8044/scoreboard?limit=300&dates=%d" % today.year).get("events", []) + (get(SITE + "cricket/8044/scoreboard?limit=300&dates=%d" % (today.year - 1)).get("events", []) if today.month < 3 else []):
            if e["status"]["type"].get("state") == "post":
                want["bbl", str(e["id"])] = (today - datetime.date.fromisoformat(e["date"][:10])).days
    except Exception as x:
        print("  no Big Bash list", str(x)[:60])
    for back in range(days, -2, -1):
        time.sleep(0.4)
        try:
            h = get("https://site.api.espn.com/apis/v2/scoreboard/header?sport=cricket&region=au&lang=en&dates=" + (today - datetime.timedelta(days=back)).strftime("%Y%m%d"), 2)
        except Exception:   # (ESPN's turns some days away: a match is on more than one run's list)
            continue
        for sp in h.get("sports", []):
            for lg in sp.get("leagues", []):
                for e in lg.get("events", []):
                    kind = {"1": "test", "2": "odi", "3": "t20i"}.get(str((e.get("class") or {}).get("internationalClassId")))
                    if kind and e.get("status") == "post" and {str(t.get("id")) for t in e.get("competitors", [])} <= MEMBERS:
                        want[kind, str(e["id"])] = back
    for (lg, gid), ago in want.items():
        if gid in books[lg].done:
            continue
        time.sleep(0.7)
        try:
            if books[lg].add(get(SITE + "cricket/8044/summary?event=" + gid)):
                continue
            # washed out: nobody batted. Not said till it's two days old, as ESPN's page isn't always whole when a match is over: the job got nobody off India v
            # Sri Lanka's at 7am on 25 December, hours after it finished, and put it down as washed out for good
            if ago >= 2:
                books[lg].done.add(gid)
                books[lg].new += 1
            else:
                print("  nobody's batted yet in", lg, gid)
        except Exception as x:
            print("  no", lg, gid, str(x)[:60])


def saved_squads(data, gid):
    f = os.path.join(data, "nfl-squads", gid + ".json")
    return {t: {p: tuple(x) for p, x in l.items()} for t, l in json.load(open(f)).items()} if os.path.exists(f) else None


def saved(data, ids, *leagues):
    """The games that are here already, oldest first whichever league they're in."""
    for day, gid, lg, i in sorted((i[1], i[0], l, i) for l in leagues for i in ids.get(l, [])):
        f = os.path.join(data, "cricket" if lg in CRICKET else lg, gid + ".json.gz")
        if os.path.exists(f):
            yield lg, i, json.load(gzip.open(f))


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("out")
    a.add_argument("--data")
    a.add_argument("--update", action="store_true")
    a.add_argument("--leagues", default="nba,wnba,nhl,nfl,nbl,soccer,cricket")
    a.add_argument("--days", type=int, default=10)
    q = a.parse_args()
    today = datetime.datetime.now(datetime.timezone.utc)
    ids = json.load(open(os.path.join(q.data, "ids.json"))) if q.data else {}
    for lg in q.leagues.split(","):
        if lg in ("soccer", "cricket"):
            squads = Squads(q.out) if lg == "soccer" else None
            books = {l: Book(q.out, l, squads) for l in SOCCER} if squads else {l: Ground(q.out, l) for l in CRICKET}
            # (whose league each side's in, first: its cup games start before the league does)
            for l, i, d in saved(q.data, ids, *HOME) if q.data and squads else []:
                for t in d["header"]["competitions"][0]["competitors"]:
                    squads.head["l"][str(t["team"]["id"])] = l
            # (every competition's games in the order they were played, so a man's last five are his last five)
            for l, i, d in saved(q.data, ids, *books) if q.data else []:
                books[l].add(d)
            if q.update:
                (update_soccer if squads else update_cricket)(books, min(q.days, 6))
            for l, b in books.items():
                if b.new:
                    b.save()
            if squads and squads.new:
                squads.save()
            print(lg, ", ".join("%s %d (+%d)" % (l, len(b.done), b.new) for l, b in books.items() if b.done))
            continue
        b, f_ = Book(q.out, lg), Games(q.out, lg) if lg in COLS else None
        for _, i, d in saved(q.data, ids, lg) if q.data else []:
            if i[2] in (2, 3, 5) and not stars(d):
                b.add(d)
                if f_:
                    f_.add(d, saved_squads(q.data, i[0]) if lg == "nfl" else None)
        season = today.month in MONTHS[lg]
        if q.update and season:
            update(b, f_, q.days)
        if b.new:
            b.save()
        # (the day it was last looked at goes in, new games or not, so the app knows the file's still being kept up)
        if f_ and (f_.new or season and f_.head["at"] != today.date().isoformat()):
            f_.save(today.date().isoformat())
        print(lg, "%d games added to the shots, " % b.new + ("%d to the last games, %d in them, to %s" % (f_.new, len(f_.done), f_.head["to"]) if f_ else "%d in them, to %s" % (len(b.done), b.head["to"])))
