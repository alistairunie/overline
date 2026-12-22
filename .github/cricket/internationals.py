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
Usage: this script, then <raw dir with tests_male_json, odis_male_json, t20s_male_json, recent> <people.csv> <out dir>"""
import csv, glob, json, os, re, sys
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
    return out


os.makedirs(OUT, exist_ok=True)
for k in FORMATS: build(k)
