"""Overline's internationals data, built from Cricsheet's
ball-by-ball data (cricsheet.org, Open Data Commons Attribution Licence). Three files, one a format, so a phone only
reads the one it needs:

  cricket-test.json   Tests: each player's last 12 first innings (runs, balls, fours, sixes, out) and last 12 opposition
                      first innings bowled in (balls, runs, wickets)
  cricket-odi.json    one-day internationals, the same for the match
  cricket-t20i.json   T20 internationals, the same

  players  everyone who has played that format for one of the 12 full member countries in the last two years, by ESPN's
           player id (it's Cricinfo's)
  venues   grounds with 3 or more matches since 2015: the average of each innings, the highest and lowest first
           innings, and how the side batting first went

The players' part is in cricket-bbl.json's layout, so CricketData.games reads both.

And for the Teams tab (8.6.27), hist-test.json, hist-odi.json and hist-t20i.json, which the site has as hist/<format>.json:
each side's results for four years, its players over the last two (batting and bowling added up) and each of their last 20
matches. Full names are ESPN's, from its team sheets (a few dozen reads the first time, then only matches with someone
new); HIST is the folder with the files the site has now, for the names they already have.

Usage: this script, then <raw dir with tests_male_json, odis_male_json, t20s_male_json, recent> <people.csv> <out dir> [HIST]"""
import csv, glob, json, os, re, sys, time, urllib.request
from collections import defaultdict
from datetime import date, timedelta

RAW, PEOPLE, OUT = sys.argv[1:4]
KEEP = 12
FULL = {"Australia": "AUS", "England": "ENG", "India": "IND", "New Zealand": "NZ", "South Africa": "SA", "Pakistan": "PAK", "Sri Lanka": "SL",
        "West Indies": "WI", "Bangladesh": "BAN", "Afghanistan": "AFG", "Ireland": "IRE", "Zimbabwe": "ZIM"}
FORMATS = {"test": ("tests_male_json", {"Test"}, "Test"), "odi": ("odis_male_json", {"ODI"}, "ODI"), "t20i": ("t20s_male_json", {"T20", "IT20"}, "T20I")}
BOWLER_OUTS = {"bowled", "caught", "lbw", "stumped", "caught and bowled", "hit wicket"}
D0 = date(2020, 1, 1)
# grounds ESPN has under another name now (renamed, or spelt its own way): one ground's history under one name
SAME = {
    "Andhra Cricket Association-Visakhapatnam District Cricket Association Stadium, Visakhapatnam": "Dr. Y.S. Rajasekhara Reddy ACA-VDCA Cricket Stadium, Visakhapatnam",
    "Cazalys Stadium, Cairns": "Cazaly's Stadium, Cairns",
    "Clontarf Cricket Club Ground, Dublin": "Castle Avenue, Dublin",
    "Darren Sammy National Cricket Stadium, Gros Islet, St Lucia": "Daren Sammy National Cricket Stadium, Gros Islet, St Lucia",
    "Feroz Shah Kotla, Delhi": "Arun Jaitley Stadium, Delhi",
    "JB Marks Oval, Potchefstroom": "Senwes Park, Potchefstroom",
    "Khan Shaheb Osman Ali Stadium, Fatullah": "Shaheed Ria Gope Stadium, Fatullah",
    "Malahide Cricket Ground, Dublin": "The Village, Malahide, Dublin",
    "Marrara Cricket Ground, Darwin": "Marrara Stadium, Darwin",
    "Metricon Stadium, Carrara": "Carrara Oval",
    "National Bank Cricket Arena, Karachi": "National Stadium, Karachi",
    "P Saravanamuttu Stadium, Colombo": "P Sara Oval, Colombo",
    "People First Stadium, Carrara": "Carrara Oval",
    "Punjab Cricket Association IS Bindra Stadium, Mohali, Chandigarh": "I.S. Bindra Punjab Cricket Association Stadium",
    "Queenstown Events Centre": "John Davies Oval, Queenstown",
    "Saurashtra Cricket Association Stadium, Rajkot": "Niranjan Shah Stadium, Rajkot",
    "Sheikh Zayed Stadium, Abu Dhabi": "Zayed Cricket Stadium, Abu Dhabi",
    "Sky Stadium, Wellington": "Hnry Stadium, Wellington",
    "The County Ground, Chelmsford": "County Ground, Chelmsford",
    "The County Ground, Taunton": "The Cooper Associates County Ground, Taunton",
    "The Oval": "Kennington Oval, London",
    "WACA, Perth": "W.A.C.A. Ground, Perth",
    "Wanderers Stadium, Johannesburg": "The Wanderers Stadium, Johannesburg",
    "Westpac Stadium, Wellington": "Hnry Stadium, Wellington",
    "Zahur Ahmed Chowdhury Stadium, Chattogram": "Bir Sreshtho Flight Lieutenant Matiur Rahman Stadium, Chattogram",
    "Zahur Ahmed Chowdhury Stadium, Chittagong": "Bir Sreshtho Flight Lieutenant Matiur Rahman Stadium, Chattogram",
}


def ground(v):
    """a ground's name as ESPN has it: the part before the comma, or all of it where that alone could be two grounds"""
    v = SAME.get(v or "", v or "")
    first = v.split(",")[0].strip()
    return v if first in ("County Ground", "National Stadium") else first


SINCE = (date.today() - timedelta(days=730)).isoformat()
ci = {}
for row in csv.DictReader(open(PEOPLE, encoding="utf-8")):
    for k in ("key_cricinfo", "key_cricinfo_2", "key_cricinfo_3"):
        if row[k]: ci.setdefault(row["identifier"], row[k])


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower().replace("&", "and")).strip()


def dnum(s):
    y, m, d = map(int, s.split("-")); return (date(y, m, d) - D0).days


def read(folder, types):
    seen, out = set(), []
    for where in ("recent", folder):
        for f in sorted(glob.glob(os.path.join(RAW, where, "*.json"))):
            mid = os.path.basename(f)
            if mid in seen: continue
            try: d = json.load(open(f, encoding="utf-8"))
            except Exception: continue
            i = d.get("info", {})
            if i.get("gender") != "male" or i.get("team_type") != "international" or i.get("match_type") not in types: continue
            if not all(t in FULL for t in i.get("teams", [])): continue
            seen.add(mid); out.append((i.get("dates", [""])[0], mid, d))
    return sorted(out, key=lambda m: (m[0], m[1]))


def innings(inn):
    """one innings: {batter: [runs, balls, 4s, 6s, out]} in batting order, {bowler: [balls, conceded, wickets, dots]}, total, wickets"""
    b, order, bw, total, down = {}, [], {}, 0, 0
    def seen(nm):
        if nm not in b: b[nm] = [0, 0, 0, 0, 0]; order.append(nm)
    for o in inn.get("overs", []):
        for x in o["deliveries"]:
            bt, bl, ns = x["batter"], x["bowler"], x.get("non_striker")
            seen(bt)
            if ns: seen(ns)
            ex, rb = x.get("extras", {}), x["runs"]["batter"]
            wide, nb = "wides" in ex, "noballs" in ex
            total += x["runs"]["total"]
            if not wide: b[bt][1] += 1
            b[bt][0] += rb
            if rb == 4 and not x["runs"].get("non_boundary"): b[bt][2] += 1
            if rb == 6: b[bt][3] += 1
            w = bw.setdefault(bl, [0, 0, 0, 0])
            if not wide and not nb: w[0] += 1
            w[1] += rb + ex.get("wides", 0) + ex.get("noballs", 0)
            if not wide and not nb and rb == 0 and not ex.get("byes") and not ex.get("legbyes"): w[3] += 1
            for wk in x.get("wickets", []):
                po = wk.get("player_out")
                if po:
                    seen(po)
                    if wk.get("kind") not in ("retired hurt", "retired not out"): b[po][4] = 1; down += 1
                if wk.get("kind") in BOWLER_OUTS: w[2] += 1
    return b, order, bw, total, down


def build(key):
    folder, types, comp = FORMATS[key]
    ms = read(folder, types)
    bat, bowl, names, last, venues, vcodes = defaultdict(list), defaultdict(list), {}, {}, {}, {}
    abbr = sorted(set(FULL.values())); tcode = {t: k for k, t in enumerate(abbr)}
    for dt, mid, d in ms:
        i = d["info"]; reg = i.get("registry", {}).get("people", {}); teams = i["teams"]
        v = ground(i.get("venue"))
        for t in teams:
            for nm in i.get("players", {}).get(t, []):
                c = ci.get(reg.get(nm))
                if c: last[c] = dt; names[c] = nm
        inns = [x for x in d.get("innings", []) if not x.get("super_over")]
        done, order_tot = set(), []
        for inn in inns:
            team = inn["team"]; b, order, bw, total, down = innings(inn)
            order_tot.append((team, total, down, bool(inn.get("declared"))))
            # a Test counts the first innings of each side only: that's what the bookies' runs and wickets markets are
            if team in done: continue
            done.add(team)
            if dt < "2020-01-01": continue
            vc = vcodes.setdefault(v, len(vcodes)); dn = dnum(dt)
            other = [t for t in teams if t != team][0]
            top = max((x[0] for x in b.values()), default=0); tops = sum(1 for x in b.values() if x[0] == top)
            for pos, nm in enumerate(order, 1):
                c = ci.get(reg.get(nm))
                if not c: continue
                r, bf, f4, s6, out = b[nm]
                bat[c].append([dn, 0, vc, pos, r, bf, f4, s6, out, (1 if tops == 1 else round(1 / tops, 2)) if r == top and top > 0 else 0, tcode[FULL[other]]])
            for nm, (balls, rc, wk, dots) in bw.items():
                c = ci.get(reg.get(nm))
                if c and (balls or rc): bowl[c].append([dn, 0, vc, balls, rc, wk, dots, tcode[FULL[team]]])
        if dt >= "2015-01-01" and order_tot:
            V = venues.setdefault(v, {"n": 0, "inn": [[], [], [], []], "first": [0, 0, 0], "names": set()})
            out = i.get("outcome", {}); full = "method" not in out and (key == "test" or len(order_tot) >= 2)
            V["names"].update((i.get("venue") or "", SAME.get(i.get("venue") or "", "")))
            if out.get("result") == "no result" or not full: continue
            V["n"] += 1
            for k, (team, total, down, dec) in enumerate(order_tot[:4]):
                # a chase or a last innings that ran out of time says nothing about the ground
                if key == "test" and k == 3 and down < 10 and "winner" not in out: continue
                V["inn"][k].append(total)
            w = out.get("winner")
            V["first"][0 if w == order_tot[0][0] else 1 if w else 2] += 1
    P = {}
    for c, dt in last.items():
        if dt < SINCE or not (bat.get(c) or bowl.get(c)): continue
        P[c] = {"n": names[c], "bat": sorted(bat[c])[-KEEP:], "bowl": sorted(bowl[c])[-KEEP:]}
    V_OUT = {}
    for v, x in venues.items():
        if x["n"] < 3: continue
        av = [round(sum(t) / len(t)) if len(t) >= 2 else None for t in x["inn"]]
        V_OUT[v] = {"n": x["n"], "avg": av[:4 if key == "test" else 2], "hi": max(x["inn"][0]), "lo": min(x["inn"][0]), "first": x["first"], "names": sorted(n for n in x["names"] if n)}
    every = [t for x in venues.values() for t in x["inn"][0]]
    out = {"v": 1, "built": date.today().isoformat(), "through": ms[-1][0], "source": "Cricsheet (cricsheet.org), ball by ball, under the Open Data Commons Attribution Licence",
           "comps": [comp], "d0": "2020-01-01", "venue_codes": [g for g, k in sorted(vcodes.items(), key=lambda kv: kv[1])], "teams": abbr,
           "avg": round(sum(every) / len(every)), "venues": V_OUT, "players": P}
    p = os.path.join(OUT, "cricket-%s.json" % key)
    json.dump(out, open(p, "w"), separators=(",", ":"))
    print(key, len(ms), "matches through", ms[-1][0], "|", len(P), "players |", len(V_OUT), "grounds | first innings average", out["avg"], "|", os.path.getsize(p) // 1000, "KB")
    return ms


# ---- the Teams tab's history (8.6.27) ----
HIST = sys.argv[4] if len(sys.argv) > 4 else ""
# ESPN's ids for the sides (they're Cricinfo's)
SIDE = {"England": "1", "Australia": "2", "South Africa": "3", "West Indies": "4", "New Zealand": "5", "India": "6", "Pakistan": "7", "Sri Lanka": "8", "Zimbabwe": "9", "Bangladesh": "25", "Ireland": "29", "Afghanistan": "40"}
FULL_NAMES, LOOKED = {}, set()


def espn_names(mid):
    """{player: full name} from ESPN's sheet for a match (any series' address answers for any match)"""
    try:
        r = urllib.request.Request("https://site.api.espn.com/apis/site/v2/sports/cricket/8044/summary?event=" + mid, headers={"User-Agent": "LivePropTracker/4.2.1 (personal use)"})
        with urllib.request.urlopen(r, timeout=30) as x: d = json.load(x)
    except Exception:
        return {}
    return {str(p["athlete"]["id"]): p["athlete"].get("displayName") or "" for t in d.get("rosters") or [] for p in t.get("roster", []) if (p.get("athlete") or {}).get("id")}


def host_of(ms):
    """{ground: the country it's in}, from every tour's name ("India tour of New Zealand")"""
    n = defaultdict(lambda: defaultdict(int))
    for dt, mid, d in ms:
        m = re.search(r" tour of (.+)$", (d["info"].get("event") or {}).get("name", ""))
        if m: n[ground(d["info"].get("venue"))][m.group(1).strip()] += 1
    return {g: max(c, key=c.get) for g, c in n.items()}


def history(key, ms, hosts):
    today = date.today()
    four, two = [(today - timedelta(days=n)).isoformat() for n in (1461, 731)]
    G, log, table, side, seen_in = [], defaultdict(list), defaultdict(lambda: {"bat": [0] * 9, "bowl": [0] * 6}), {}, defaultdict(list)
    for dt, mid, d in ms:
        if dt < four: continue
        mid = mid.split(".")[0]
        i = d["info"]; reg = i.get("registry", {}).get("people", {}); teams = i["teams"]; o = i.get("outcome", {})
        host = hosts.get(ground(i.get("venue")), "")
        a, b = (teams[1], teams[0]) if host == teams[1] else (teams[0], teams[1])
        # (an innings he had no part in is a "-", so "- & 5" is the second one)
        said, bat, bowl = {a: [], b: []}, {}, {}
        for inn in d.get("innings", []):
            if inn.get("super_over"): continue
            team = inn["team"]; bb, order, bw, total, down = innings(inn); at = len(said[team])
            said[team].append("%d%s%s" % (total, "" if down >= 10 else "/%d" % down, "d" if inn.get("declared") else ""))
            for nm in order:
                r, bf, f4, s6, out = bb[nm]; x = bat.setdefault(nm, [0, 0, 0, 0, 0, []]); x[5] += ["-"] * (at - len(x[5])); x[0] += r; x[1] += bf; x[2] += f4; x[3] += s6; x[4] += out; x[5].append("%d%s" % (r, "" if out else "*"))
            for nm, (balls, rc, wk, dots) in bw.items():
                x = bowl.setdefault(nm, [0, 0, 0, 0, []]); x[4] += ["-"] * (at - len(x[4])); x[0] += balls; x[1] += rc; x[2] += wk; x[3] += dots; x[4].append("%d/%d" % (wk, rc))
        w, by = o.get("winner"), o.get("by") or {}
        how = "an innings and %d runs" % by["runs"] if "innings" in by and "runs" in by else "%d run%s" % (by["runs"], "" if by["runs"] == 1 else "s") if "runs" in by else "%d wicket%s" % (by["wickets"], "" if by["wickets"] == 1 else "s") if "wickets" in by else ""
        if o.get("eliminator"): w, how = o["eliminator"], "super over"
        if o.get("method") and how: how += " (%s)" % ("DLS" if o["method"] == "D/L" else o["method"])
        res = SIDE[w] if w else {"draw": "D", "tie": "T"}.get(o.get("result"), "N")
        at = len(G)
        G.append([mid, dt, SIDE[a], SIDE[b], 1 if host == a else 0, (i.get("city") or ground(i.get("venue"))), " & ".join(said[a]), " & ".join(said[b]), res, how])
        for t in teams:
            for nm in i.get("players", {}).get(t, []):
                c = ci.get(reg.get(nm))
                if not c: continue
                side[c] = (dt, SIDE[t], nm); seen_in[c].append(mid)
                x, y = bat.get(nm), bowl.get(nm)
                row = [at] + (x[:5] if x else [-1, 0, 0, 0, 0]) + ([y[2], y[1], y[0]] if y and (y[0] or y[1]) else [-1, 0, 0])
                if key == "test": row += [" & ".join(x[5]) if x else "", " & ".join(y[4]) if y else ""]
                log[c].append(row)
                if dt < two: continue
                T = table[(SIDE[t], c)]
                if x:
                    q = T["bat"]; had = [int(z.rstrip("*")) for z in x[5] if z != "-"]
                    q[0] += len(had); q[1] += x[0]; q[2] += x[1]; q[3] += x[4]; q[4] += x[2]; q[5] += x[3]
                    q[6] = max(q[6], max(had)); q[7] += sum(50 <= z < 100 for z in had); q[8] += sum(z >= 100 for z in had)
                if y and (y[0] or y[1]):
                    q = T["bowl"]; had = [int(z.split("/")[0]) for z in y[4] if z != "-"]; q[0] += len(had); q[1] += y[0]; q[2] += y[1]; q[3] += y[2]; q[4] += y[3]; q[5] = max(q[5], max(had))
    now = {c for c, (dt, t, nm) in side.items() if dt >= two}
    # full names: the ones the site has, then ESPN's sheets, newest match first, only where somebody's still on initials
    try:
        had = json.load(open(os.path.join(HIST, key + ".json"), encoding="utf-8"))["players"]
        FULL_NAMES.update({c: v[0] for c, v in had.items() if v[3:] == [1]}); LOOKED.update(c for c, v in had.items() if v[3:] == [2])
    except Exception: pass
    reads = 0
    for c in sorted(now, key=lambda c: side[c][0], reverse=True):
        if c in FULL_NAMES or c in LOOKED or reads >= 70: continue
        got = espn_names(seen_in[c][-1]); reads += 1; time.sleep(0.35)
        FULL_NAMES.update({k: v for k, v in got.items() if v})
        if got and c not in FULL_NAMES: LOOKED.add(c)
    # [name, short name, side, 1 for a full name or 2 for one ESPN hasn't got under his id]
    def named(c):
        full = FULL_NAMES.get(c); n = full or side[c][2]
        return [n, n if " " not in n else n.split(" ")[0][0] + ". " + n.split(" ", 1)[1] if full else n, side[c][1]] + ([1] if full else [2] if c in LOOKED else [])
    out = {"v": 1, "lg": key, "to": ms[-1][0], "since": two, "source": "Cricsheet (cricsheet.org), under the Open Data Commons Attribution Licence",
           "teams": {i: [FULL[n], n] for n, i in SIDE.items()}, "games": G, "players": {c: named(c) for c in now},
           "bat": {t: [[c] + table[(t, c)]["bat"] for (s2, c) in table if s2 == t and table[(t, c)]["bat"][0]] for t in SIDE.values()},
           "bowl": {t: [[c] + table[(t, c)]["bowl"] for (s2, c) in table if s2 == t and table[(t, c)]["bowl"][0]] for t in SIDE.values()},
           "log": {c: log[c][-20:] for c in now}}
    p = os.path.join(OUT, "hist-%s.json" % key)
    json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("hist-%s: %d matches, %d players (%d on initials), %d sheets read, %d KB" % (key, len(G), len(now), sum(c not in FULL_NAMES for c in now), reads, os.path.getsize(p) // 1000))


os.makedirs(OUT, exist_ok=True)
MS = {k: build(k) for k in FORMATS}
HOSTS = host_of([m for ms in MS.values() for m in ms])
for k in FORMATS: history(k, MS[k], HOSTS)
