"""Overline's BBL research data (8.5.14), built from Cricsheet's ball-by-ball T20 data (cricsheet.org, ODC-BY).

  venues   BBL grounds, men's BBL 2022/23 on: first-innings totals (innings that ran their course: 20 overs or all
           out), runs in each over against the whole BBL, overs 1-6, 7-15 and 16-20, the score at 6, 10 and 15 overs,
           bat first or chase (decided matches, no DLS or ties), and the toss
  players  everyone in a BBL squad (BBL 2024/25 on, and the squads on ESPN's coming BBL games): his last 40 T20
           batting innings and last 40 bowling innings in the men's leagues here and T20 internationals
  mu       batter v bowler, those players, every delivery since 1 Jul 2022 (6 balls or more kept)

Usage: build.py <raw dir> <people.csv> <espn squads json or -> <out.json> [--keep <last out.json>]

<raw dir> has a folder for each of Cricsheet's league downloads (bbl_male_json and so on, unzipped) and, from the daily
run, "recent" (recently_added_7_male_json unzipped), whose matches are sorted into the leagues by their event. --keep
takes in last time's players too, so nobody drops out on a day ESPN's squads can't be read."""
import csv, glob, json, os, re, sys
from collections import defaultdict, Counter
from datetime import date

RAW, PEOPLE, SQUADS, OUT = sys.argv[1:5]
KEEP_FROM = sys.argv[sys.argv.index("--keep") + 1] if "--keep" in sys.argv else None
COMPS = {"bbl_male_json": "BBL", "ipl_male_json": "IPL", "hnd_male_json": "Hundred", "sat_male_json": "SA20", "ilt_male_json": "ILT20",
         "bpl_male_json": "BPL", "ntb_male_json": "Blast", "etpl_male_json": "ETPL", "t20s_male_json": "T20I"}
# the daily download's matches, by their event (and a T20 between two countries is a T20 international)
EVENTS = {"Big Bash League": "BBL", "Indian Premier League": "IPL", "The Hundred Men's Competition": "Hundred", "SA20": "SA20",
          "International League T20": "ILT20", "Bangladesh Premier League": "BPL", "Vitality Blast": "Blast", "NatWest T20 Blast": "Blast",
          "Vitality Blast Men": "Blast", "European T20 Premier League": "ETPL"}
def comp_of(i):
    c = EVENTS.get((i.get("event") or {}).get("name", ""))
    if c: return c
    return "T20I" if i.get("team_type") == "international" and i.get("match_type") == "T20" else None
VENUE_FROM = "2022/23"
LOG_FROM, MU_FROM = "2023-07-01", "2022-07-01"
KEEP = 40
BOWLER_OUTS = {"bowled", "caught", "lbw", "stumped", "caught and bowled", "hit wicket"}

# Cricsheet id -> cricinfo id (ESPN's cricket ids are cricinfo's)
ci = {}
for row in csv.DictReader(open(PEOPLE, encoding="utf-8")):
    for k in ("key_cricinfo", "key_cricinfo_2", "key_cricinfo_3"):
        if row[k]:
            ci.setdefault(row["identifier"], row[k])

# grounds: Cricsheet's names (with or without the city) and ESPN's to one name each
GROUNDS = [
    ("Sydney Cricket Ground", ["Sydney Cricket Ground", "SCG"]),
    ("Sydney Showground Stadium", ["Sydney Showground Stadium", "Sydney Showground", "ENGIE Stadium", "Sydney Showground Stadium, Blacktown", "Spotless Stadium", "GIANTS Stadium"]),
    ("Melbourne Cricket Ground", ["Melbourne Cricket Ground", "MCG"]),
    ("Docklands Stadium", ["Docklands Stadium", "Marvel Stadium", "Etihad Stadium"]),
    ("Junction Oval", ["Junction Oval", "CitiPower Centre", "Junction Oval, Melbourne"]),
    ("Adelaide Oval", ["Adelaide Oval"]),
    ("Karen Rolton Oval", ["Karen Rolton Oval"]),
    ("Perth Stadium", ["Perth Stadium", "Optus Stadium"]),
    ("W.A.C.A. Ground", ["W.A.C.A. Ground", "WACA Ground", "WACA"]),
    ("Brisbane Cricket Ground", ["Brisbane Cricket Ground", "Brisbane Cricket Ground, Woolloongabba", "The Gabba", "Gabba"]),
    ("Carrara Oval", ["Carrara Oval", "Metricon Stadium", "Heritage Bank Stadium", "People First Stadium", "Carrara"]),
    ("Bellerive Oval", ["Bellerive Oval", "Blundstone Arena", "Ninja Stadium", "Bellerive Oval, Hobart"]),
    ("Manuka Oval", ["Manuka Oval"]),
    ("University of Tasmania Stadium", ["University of Tasmania Stadium", "Aurora Stadium", "York Park", "UTAS Stadium"]),
    ("Kardinia Park", ["Kardinia Park", "Simonds Stadium", "GMHBA Stadium"]),
    ("Coffs Harbour International Stadium", ["Coffs Harbour International Stadium", "International Sports Stadium", "C.ex Coffs International Stadium"]),
    ("North Sydney Oval", ["North Sydney Oval"]),
    ("Cazaly's Stadium", ["Cazaly's Stadium", "Cazalys Stadium", "Cazaly's Stadium, Cairns"]),
    ("Lavington Sports Oval", ["Lavington Sports Oval", "Lavington Sports Ground"]),
]
def norm(s):
    s = (s or "").lower().replace("&", "and")
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s
ALIAS = {}
for name, al in GROUNDS:
    for a in al + [name]:
        ALIAS[norm(a)] = name
def ground(v):
    """Cricsheet's venue, with or without ", City", as one name."""
    if not v: return ""
    for cand in (v, v.split(",")[0]):
        g = ALIAS.get(norm(cand))
        if g: return g
    return v.split(",")[0].strip()

def season_key(s):  # "2022/23" or 2023 -> comparable
    s = str(s); return s

matches, seen_ids = [], set()
# the daily download first: a match in it and in a league's (older) download is the same match, and its copy is newer
for comp_dir, comp in [("recent", None)] + list(COMPS.items()):
    for f in sorted(glob.glob(os.path.join(RAW, comp_dir, "*.json"))):
        mid = os.path.basename(f)
        if mid in seen_ids: continue
        try: d = json.load(open(f, encoding="utf-8"))
        except Exception: continue
        i = d.get("info", {})
        c = comp or comp_of(i)
        # men's T20s (the Hundred is 100 balls a side: kept, and marked by its competition)
        if not c or i.get("gender") != "male" or (c != "Hundred" and i.get("match_type") not in ("T20", "IT20")): continue
        seen_ids.add(mid)
        matches.append((i.get("dates", [""])[0], c, mid, d))
matches.sort(key=lambda m: m[0])
through = max(m[0] for m in matches if m[1] == "BBL")

# ---------------------------------------------------------------------------------------------------- venues (BBL)
def first_innings(d):
    inns = [x for x in d.get("innings", []) if not x.get("super_over")]
    return inns
lg = {"over": [[0, 0] for _ in range(20)], "fi": [], "at": {6: [], 10: [], 15: []}, "ph": {"1-6": [0, 0], "7-15": [0, 0], "16-20": [0, 0]}, "chase": [0, 0], "toss": [0, 0, 0], "seasons": set()}
venues = defaultdict(lambda: {"over": [[0, 0] for _ in range(20)], "fi": [], "at": {6: [], 10: [], 15: []}, "ph": {"1-6": [0, 0], "7-15": [0, 0], "16-20": [0, 0]},
                              "chase": [0, 0], "toss": [0, 0, 0], "names": set(), "seasons": set(), "dropped": 0, "last": ""})
for dt, comp, fn, d in matches:
    i = d["info"]
    if comp != "BBL" or str(i.get("season", "")) < VENUE_FROM: continue
    g = ground(i.get("venue", "")); V = venues[g]; V["names"].add(i.get("venue", "")); V["seasons"].add(str(i.get("season"))); lg["seasons"].add(str(i.get("season")))
    V["last"] = max(V["last"], dt)
    inns = first_innings(d)
    out = i.get("outcome", {})
    reduced = (i.get("overs", 20) or 20) < 20 or "method" in out
    if inns:
        f1 = inns[0]; runs = 0; wk = 0; overs_bowled = 0; per = [None] * 20; cum = {}
        for o in f1.get("overs", []):
            k = o["over"]
            r = sum(x["runs"]["total"] for x in o["deliveries"])
            wk += sum(len(x.get("wickets", [])) for x in o["deliveries"])
            if k < 20: per[k] = r
            runs += r; overs_bowled = k + 1; cum[k + 1] = runs
        full = (overs_bowled >= 20 or wk >= 10) and not reduced
        if full:
            V["fi"].append(runs); lg["fi"].append(runs)
            for k in range(20):
                if per[k] is not None:
                    for T in (V, lg):
                        T["over"][k][0] += per[k]; T["over"][k][1] += 1
                        ph = "1-6" if k < 6 else "7-15" if k < 15 else "16-20"
                        T["ph"][ph][0] += per[k]; T["ph"][ph][1] += 1
            for at in (6, 10, 15):
                if at in cum:
                    V["at"][at].append(cum[at]); lg["at"][at].append(cum[at])
        else:
            V["dropped"] += 1
    w = out.get("winner")
    if w and "method" not in out and len(inns) >= 2 and not out.get("eliminator"):
        bat_first = inns[0]["team"]
        for T in (V, lg):
            T["chase"][0 if w == bat_first else 1] += 1
        t = i.get("toss", {})
        if t.get("winner"):
            for T in (V, lg):
                T["toss"][0] += 1; T["toss"][1] += 1 if t["winner"] == w else 0; T["toss"][2] += 1 if t.get("decision") == "field" else 0

def q(xs, p):
    xs = sorted(xs)
    if not xs: return None
    k = (len(xs) - 1) * p; f = int(k); c = min(f + 1, len(xs) - 1)
    return round(xs[f] + (xs[c] - xs[f]) * (k - f), 1)
def prof(T):
    o = {"n": len(T["fi"]), "fi": {"med": q(T["fi"], .5), "p25": q(T["fi"], .25), "p75": q(T["fi"], .75), "mean": round(sum(T["fi"]) / len(T["fi"]), 1) if T["fi"] else None,
                                   "lo": min(T["fi"]) if T["fi"] else None, "hi": max(T["fi"]) if T["fi"] else None},
         "over": [round(a / b, 2) if b else None for a, b in T["over"]], "over_n": [b for a, b in T["over"]],
         "ph": {k: (round(a / b, 2) if b else None) for k, (a, b) in T["ph"].items()},
         "at": {str(k): (round(sum(v) / len(v), 1) if v else None) for k, v in T["at"].items()},
         "chase": {"bat": T["chase"][0], "chase": T["chase"][1]}, "toss": {"n": T["toss"][0], "won": T["toss"][1], "field": T["toss"][2]},
         "seasons": sorted(T["seasons"])}
    return o
V_OUT = {}
for g, V in venues.items():
    p = prof(V); p["scores"] = sorted(V["fi"]); p["names"] = sorted(V["names"]); p["dropped"] = V["dropped"]; p["last"] = V["last"]
    al = [a for n, als in GROUNDS if n == g for a in als]
    p["aliases"] = sorted(set(al + [g]))
    V_OUT[g] = p
LEAGUE = prof(lg)

# ---------------------------------------------------------------------------------------------------- players
squad_ids = set()
if SQUADS != "-" and os.path.exists(SQUADS):
    for x in json.load(open(SQUADS)): squad_ids.add(str(x))
bbl_recent = set()
for dt, comp, fn, d in matches:
    if comp == "BBL" and str(d["info"].get("season", "")) >= "2024/25":
        for team, ps in d["info"].get("players", {}).items():
            for nm in ps:
                pid = d["info"]["registry"]["people"].get(nm)
                if pid and pid in ci: bbl_recent.add(ci[pid])
kept = set()
if KEEP_FROM and os.path.exists(KEEP_FROM):
    try: kept = set(json.load(open(KEEP_FROM, encoding="utf-8")).get("players", {}).keys())
    except Exception: kept = set()
want = bbl_recent | squad_ids | kept
venue_codes = {}
def vcode(v):
    g = ground(v)
    if g not in venue_codes: venue_codes[g] = len(venue_codes)
    return venue_codes[g]
COMP_CODES = {c: k for k, c in enumerate(["BBL", "IPL", "Hundred", "SA20", "ILT20", "BPL", "Blast", "ETPL", "T20I"])}
# the sides, as short as the app shows them: the BBL's as ESPN has them, the rest by their initials
BBL_ABBR = {"Adelaide Strikers": "AS", "Brisbane Heat": "BH", "Hobart Hurricanes": "HH", "Melbourne Renegades": "MR", "Melbourne Stars": "MS",
            "Perth Scorchers": "PS", "Sydney Sixers": "SS", "Sydney Thunder": "ST"}
team_codes = {}
def short(t):
    if t in BBL_ABBR: return BBL_ABBR[t]
    w = [x for x in re.split(r"[^A-Za-z]+", t) if x]
    return "".join(x[0] for x in w).upper() if len(w) > 1 else t[:3].upper()
def tcode(t):
    if t not in team_codes: team_codes[t] = len(team_codes)
    return team_codes[t]
D0 = date(2020, 1, 1)
def dnum(s): y, m, dd = map(int, s.split("-")); return (date(y, m, dd) - D0).days
bat = defaultdict(list); bowl = defaultdict(list); names = {}
mu = defaultdict(lambda: [0, 0, 0, 0, 0, 0])  # balls, runs, outs, 4s, 6s, dots
for dt, comp, fn, d in matches:
    if dt < MU_FROM: continue
    i = d["info"]; reg = i.get("registry", {}).get("people", {})
    cid = {nm: ci.get(reg.get(nm)) for nm in reg}
    for nm, c in cid.items():
        if c in want: names.setdefault(c, nm)
    vc = vcode(i.get("venue", ""))
    hundred = comp == "Hundred"
    for inn in d.get("innings", []):
        if inn.get("super_over"): continue
        team = inn["team"]
        b = {}; order = []; bw = {}
        def seen(nm):
            if nm not in b:
                b[nm] = [0, 0, 0, 0, 0]; order.append(nm)  # runs, balls, 4s, 6s, out
        for o in inn.get("overs", []):
            for x in o["deliveries"]:
                bt, bl, ns = x["batter"], x["bowler"], x.get("non_striker")
                seen(bt)
                if ns: seen(ns)
                ex = x.get("extras", {}); rb = x["runs"]["batter"]
                wide = "wides" in ex; nb = "noballs" in ex
                if not wide:
                    b[bt][1] += 1
                b[bt][0] += rb
                if rb == 4 and not x["runs"].get("non_boundary"): b[bt][2] += 1
                if rb == 6: b[bt][3] += 1
                W = bw.setdefault(bl, [0, 0, 0, 0])  # balls, runs conceded, wickets, dots
                legal = not wide and not nb
                if legal: W[0] += 1
                W[1] += rb + ex.get("wides", 0) + ex.get("noballs", 0)
                if legal and rb == 0 and not ex.get("byes") and not ex.get("legbyes"): W[3] += 1
                for wk in x.get("wickets", []):
                    po = wk.get("player_out")
                    if po in b: b[po][4] = 1
                    elif po: seen(po); b[po][4] = 1
                    if wk.get("kind") in BOWLER_OUTS: W[2] += 1
                # batter v bowler
                cb, cw = cid.get(bt), cid.get(bl)
                if cb in want and cw in want and not wide:
                    m = mu[(cb, cw)]; m[0] += 1; m[1] += rb; m[3] += 1 if rb == 4 and not x["runs"].get("non_boundary") else 0; m[4] += 1 if rb == 6 else 0; m[5] += 1 if rb == 0 else 0
                    for wk in x.get("wickets", []):
                        if wk.get("player_out") == bt and wk.get("kind") in BOWLER_OUTS: m[2] += 1
        if dt < LOG_FROM: continue
        dn = dnum(dt); cc = COMP_CODES[comp]
        other = [t for t in i.get("teams", []) if t != team]
        opp_bat = tcode(other[0] if other else "")      # the side he batted against
        opp_bowl = tcode(team)                          # the side he bowled at
        top = max((v[0] for v in b.values()), default=0)
        tops = sum(1 for v in b.values() if v[0] == top)
        for pos, nm in enumerate(order, 1):
            c = cid.get(nm)
            if c not in want: continue
            r, bf, f4, s6, out = b[nm]
            # his side's top scorer: 1, or 0.5 when level with another (the bookies' dead heat)
            tb = (1 if tops == 1 else round(1 / tops, 2)) if r == top and top > 0 else 0
            bat[c].append([dn, cc, vc, pos, r, bf, f4, s6, out, tb, opp_bat])
        for nm, (balls, rc, wk, dots) in bw.items():
            c = cid.get(nm)
            if c not in want or balls == 0 and rc == 0: continue
            bowl[c].append([dn, cc, vc, balls, rc, wk, dots, opp_bowl])
P = {}
for c in want:
    if c not in names: continue
    P[c] = {"n": names[c], "bat": sorted(bat[c])[-KEEP:], "bowl": sorted(bowl[c])[-KEEP:]}
MU = defaultdict(dict)
for (cb, cw), m in mu.items():
    if m[0] >= 6: MU[cb][cw] = m
out = {"v": 1, "built": date.today().isoformat(), "through": through, "source": "Cricsheet (cricsheet.org), ball by ball, under the Open Data Commons Attribution Licence",
       "comps": [k for k, v in sorted(COMP_CODES.items(), key=lambda kv: kv[1])], "d0": "2020-01-01", "venue_from": VENUE_FROM,
       "venue_codes": [g for g, k in sorted(venue_codes.items(), key=lambda kv: kv[1])],
       "teams": [short(t) for t, k in sorted(team_codes.items(), key=lambda kv: kv[1])],
       "team_names": [t for t, k in sorted(team_codes.items(), key=lambda kv: kv[1])],
       "league": LEAGUE, "venues": V_OUT, "players": P, "mu": MU}
json.dump(out, open(OUT, "w"), separators=(",", ":"))
print("through", through, "| venues", len(V_OUT), "| players", len(P), "(squads", len(squad_ids), "bbl recent", len(bbl_recent), "kept", len(kept), ") | matchup pairs", sum(len(v) for v in MU.values()),
      "| size", os.path.getsize(OUT))
