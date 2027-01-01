"""Overline's tennis ratings and draws.

  tennis-ratings.json   every ATP and WTA player who has played lately: a rating from his results since
                        2021, with one for each surface moved more by results on it. The app turns two players' ratings
                        into a match chance (TennisForm.rated) and plays any newer results into them itself.
  tennis-draws.json     the order of the draw for the tournaments on now or about to start, so the app can work out each
                        player's chance of getting through each round.

The results are ESPN's own scoreboards (whole tournaments at a time, both tours), the draw's order is from ESPN's bracket
page, all read with the app's own user agent. The site's job runs "update" twice a day.

Usage: ratings.py full  RESULTS.jsonl OUT_DIR       from results already pulled (pull.py)
       ratings.py update DIR                        brings DIR/tennis-ratings.json up to today and remakes the draws
       ratings.py draw   OUT.json EVENT_ID [TOUR]   one tournament's draw, for a test (154-2026 is the last Australian Open)"""
import gzip, json, os, re, ssl, sys, time, unicodedata, urllib.request
from datetime import date, datetime, timedelta, timezone

UA = "LivePropTracker/4.2.1 (personal use)"
CA = "/root/.ccr/ca-bundle.crt"
ctx = ssl.create_default_context(cafile=CA) if os.path.exists(CA) else ssl.create_default_context()
CFG = {"k": 160.0, "off": 8.0, "shape": 0.38, "w": 0.55, "spill": 0.5, "start": 1500.0, "qstart": 1400.0, "slope": 0.95}
SURF = ("hard", "clay", "grass")
# the majors still to come, for the page before ESPN has them up: first day, last day, the draw, the surface
NEXT = [
    {"id": "154-2027", "name": "Australian Open", "place": "Melbourne Park", "surface": "hard", "land": "aus", "from": "2027-01-17", "to": "2027-01-31", "draw": "2027-01-14"},
]


def nz(s):
    return "".join(c for c in unicodedata.normalize("NFD", (s or "").lower()) if not unicodedata.combining(c))


CLAY = ("barcelona|rome|monte carlo|monte-carlo|hamburg|buenos aires|santiago|estoril|munich|geneva|bastad|gstaad|kitzbuhel|umag|marrakech|houston|cordoba|bucharest|charleston|strasbourg|"
        "rabat|palermo|iasi|bogota|lausanne|budapest|cagliari|marbella|saint-malo|saint malo|valencia|bol,|makarska|contrexeville|banja luka|la bisbal|reus|vic,|bari,|foggia|brescia|grado|"
        "montevideo|cali,|colina|tucuman|sopo|quito|gdynia|dubrovnik|montreux|ljubljana|tolentino|huzhou|istanbul|parma|modena|santa cruz|rio de janeiro").split("|")
GRASS = "hertogenbosch|halle|eastbourne|newport|nottingham|birmingham|bad homburg|berlin|ilkley|gaiba|london".split("|")


def surface(place, month, year):
    """by the city and the month (the sponsors' names change; ESPN gives no surface)"""
    v = nz(place)
    if "mallorca" in v: return "grass" if month in (6, 7) else "clay"
    if any(x in v for x in GRASS): return "grass"
    if "stuttgart" in v: return "grass" if month == 6 else "clay"
    if "paris" in v: return "clay" if month in (5, 6, 7, 8) else "hard"
    if "madrid" in v or "oeiras" in v: return "clay" if month in (4, 5) else "hard"
    if "lyon" in v: return "clay" if month == 5 else "hard"
    if "belgrade" in v or "florence" in v: return "clay" if month < 9 else "hard"
    if "rouen" in v or "linz" in v: return "clay" if month == 4 else "hard"
    if "antalya" in v: return "clay" if month in (3, 4) else "hard"
    if "prague" in v: return "clay" if year == 2024 else "hard"
    if "warsaw" in v: return "clay" if year in (2021, 2022) else "hard"
    return "clay" if any(x in v for x in CLAY) else "hard"


def get(url, tries=3):
    for k in range(tries):
        try:
            r = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(r, timeout=60, context=ctx) as x:
                b = x.read()
                return (gzip.decompress(b) if x.headers.get("Content-Encoding") == "gzip" else b).decode("utf-8", "replace")
        except Exception as e:
            err = e; time.sleep(4)
    raise RuntimeError("%s: %s" % (url[:120], str(err)[:120]))


def both(d):
    """everything on that day. ESPN's list of the lot has the United Cup and the other team events in it, which neither tour's own list does; the two tours' where that one doesn't come"""
    u = "https://site.api.espn.com/apis/site/v2/sports/tennis/%s/scoreboard?dates=" + d.strftime("%Y%m%d")
    try:
        b = json.loads(get(u % "all"))
        if b.get("events"): return [b]
    except Exception as e: print("the list of everything didn't come:", str(e)[:100])
    out = []
    for tour in ("atp", "wta"): out.append(json.loads(get(u % tour))); time.sleep(0.5)
    return out


def whose(slug, comp, women):
    """"atp" or "wta": by the list it's on, or by who's playing in a team event, where the men's and the women's singles are in with the mixed doubles. None for doubles"""
    if slug in ("mens-singles", "womens-singles"): return "wta" if slug[0] == "w" else "atp"
    ids = [str(c.get("id") or "") for c in comp.get("competitors", [])]
    if not slug.startswith("mixed") or len(ids) != 2 or not all(i.isdigit() for i in ids): return None
    return "wta" if any(i in women for i in ids) else "atp"


def results(board, women=()):
    """a scoreboard's finished singles matches, as the ratings want them: (day, id, tour, winner, loser, their names, surface, games won and lost, best of five, retired, qualifying)"""
    out = []
    for e in board.get("events", []):
        major = any(k in (e.get("name") or "") for k in ("Australian Open", "Roland Garros", "French Open", "Wimbledon", "US Open"))
        for g in e.get("groupings", []):
            slug = (g.get("grouping") or {}).get("slug", "")
            for c in g.get("competitions", []):
                tour = whose(slug, c, women)
                if not tour: continue
                st = (c.get("status") or {}).get("type") or {}
                if st.get("name") not in ("STATUS_FINAL", "STATUS_RETIRED") or len(c.get("competitors", [])) != 2: continue
                a, b = c["competitors"]
                if bool(a.get("winner")) == bool(b.get("winner")): continue
                w, x = (a, b) if a.get("winner") else (b, a)
                if not str(w.get("id", "")).isdigit() or not str(x.get("id", "")).isdigit(): continue
                games = [sum(int(s.get("value") or 0) for s in p.get("linescores", [])) for p in (w, x)]
                d = (c.get("date") or "")[:16]
                q = "ualif" in ((c.get("round") or {}).get("displayName") or "")
                place = (c.get("venue") or {}).get("fullName") or (e.get("venue") or {}).get("displayName") or ""
                out.append((d, str(c["id"]), tour, str(w["id"]), str(x["id"]), (w.get("athlete") or {}).get("displayName") or "", (x.get("athlete") or {}).get("displayName") or "",
                            surface(place, int(d[5:7]), int(d[:4])), games[0], games[1], tour == "atp" and major and not q, st["name"] == "STATUS_RETIRED", q))
    return out


def set_to_five(p):
    lo, hi = 0.0, 1.0
    for _ in range(30):
        s = (lo + hi) / 2
        if s * s * (3 - 2 * s) < p: lo = s
        else: hi = s
    s = (lo + hi) / 2
    return s ** 3 * (10 - 15 * s + 6 * s * s)


def chance(diff, five=False):
    p = 1 / (1 + 10 ** (-diff / 400.0))
    return set_to_five(p) if five else p


def play(book, m):
    """one result into the ratings. book: {(tour, id): [name, overall, hard, clay, grass, n, n hard, n clay, n grass, last day, for six matches after a long time out how many he's had since (0 otherwise), and his last match: the court (1 hard, 2 clay, 3 grass), how many games, 1 if he had to stop hurt]}"""
    d, mid, tour, w, x, wn, xn, surf, gw, gl, five, ret, q = m
    s = SURF.index(surf); P = []
    for pid, nm in ((w, wn), (x, xn)):
        r = book.get((tour, pid))
        if r is None: r = book[(tour, pid)] = [nm] + [CFG["qstart"] if q else CFG["start"]] * 4 + [0, 0, 0, 0, "", 0, 0, 0, 0]
        if nm: r[0] = nm
        P.append(r)
    a, b = P
    po, ps = chance(a[1] - b[1], five), chance(a[2 + s] - b[2 + s], five)
    # a one-sided win counts for more, by the share of the games
    much = 0.8 if ret else (gw / (gw + gl)) / 0.6 if gw + gl > 0 else 1.0
    for r, sign in ((a, 1), (b, -1)):
        k = CFG["k"] / (r[5] + CFG["off"]) ** CFG["shape"]; ks = CFG["k"] / (r[6 + s] + CFG["off"]) ** CFG["shape"]
        after = CFG["spill"] * CFG["k"] / (r[5] + 1 + CFG["off"]) ** CFG["shape"] * (1 - po) * much
        r[1] += sign * k * (1 - po) * much
        r[2 + s] += sign * ks * (1 - ps) * much
        for o in range(3):
            if o != s: r[2 + o] += sign * after
        # (150 days or more out: 1 Jan 2027, tools/backtest/tennis-2027-01-01. The app takes something off him till he's had six)
        out = (date.fromisoformat(d[:10]) - date.fromisoformat(r[9])).days if r[9] else 0
        back = 1 if out >= 150 else r[10] + 1 if len(r) > 10 and 0 < r[10] < 6 else 0
        r[5] += 1; r[6 + s] += 1; r[9] = d[:10]
        # (and his last match, which the app takes something off him for: TennisForm.lastOne)
        r[10:] = [back, s + 1, gw + gl, 1 if ret and sign < 0 else 0]


def write(book, through, path, seen):
    # everyone who has played in 13 months, and anyone with a career behind him for three years, so he comes back with it
    keep, back = [(date.fromisoformat(through[:10]) - timedelta(days=n)).isoformat() for n in (400, 1100)]
    out = {"v": 1, "built": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "through": through, "cfg": CFG, "next": [n for n in NEXT if n["to"] >= date.today().isoformat()], "seen": sorted(seen)}
    for tour in ("atp", "wta"):
        out[tour] = {pid: [r[0]] + [round(v, 1) for v in r[1:5]] + r[5:9] + r[9:] for (t, pid), r in book.items() if t == tour and (r[9] >= keep or r[9] >= back and r[5] >= 40)}
    if min(len(out["atp"]), len(out["wta"])) < 300: raise SystemExit("too few players: %d men, %d women" % (len(out["atp"]), len(out["wta"])))
    json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("%s: %d men, %d women, results to %s, %d KB" % (path, len(out["atp"]), len(out["wta"]), through, os.path.getsize(path) // 1000))


def once(ms):
    """ESPN has some matches up twice under two numbers, 1,675 of them in 2021 and 2022: the same two with the same games inside half a day is one"""
    had, out = {}, []
    for m in ms:
        k, t = (m[2], m[3], m[4], m[8], m[9]), datetime.fromisoformat(m[0][:16])
        if k in had and t - had[k] < timedelta(hours=14): continue
        had[k] = t; out.append(m)
    if len(out) < len(ms): print(len(ms) - len(out), "were up twice")
    return out


def full(src, out_dir):
    ms = []
    for l in open(src, encoding="utf-8"):
        r = json.loads(l)
        if r["st"] not in ("STATUS_FINAL", "STATUS_RETIRED"): continue
        a, b = r["p"]
        if a[3] == b[3] or not a[0].isdigit() or not b[0].isdigit(): continue
        w, x = (a, b) if a[3] else (b, a)
        major = any(k in (r["e"] or "") for k in ("Australian Open", "Roland Garros", "French Open", "Wimbledon", "US Open")); q = "ualif" in (r["r"] or "")
        ms.append((r["d"], r["id"], r["t"], w[0], x[0], w[1], x[1], surface(r["v"], int(r["d"][5:7]), int(r["d"][:4])), sum(s[0] for s in w[4]), sum(s[0] for s in x[4]), r["t"] == "atp" and major and not q, r["st"] == "STATUS_RETIRED", q))
    ms.sort(key=lambda m: (m[0], m[1])); book = {}; through = ms[-1][0]
    for m in once(ms): play(book, m)
    # the last fortnight's matches by their ids, so an update never counts one twice
    write(book, through, os.path.join(out_dir, "tennis-ratings.json"), {m[1] for m in ms if m[0][:10] >= (date.fromisoformat(through[:10]) - timedelta(days=16)).isoformat()})


def update(folder):
    path = os.path.join(folder, "tennis-ratings.json"); had = json.load(open(path, encoding="utf-8"))
    book = {(t, pid): list(r) for t in ("atp", "wta") for pid, r in had[t].items()}
    seen, through = set(had.get("seen", [])), had["through"]; since = date.fromisoformat(through[:10])
    day, today, new, there, boards, days = since - timedelta(days=2), datetime.now(timezone.utc).date(), {}, {}, [], []
    while day < today: days.append(day); day += timedelta(days=6)
    for d in days + [today]:
        for b in both(d):
            if d == today: boards.append(b)
            for m in results(b, had["wta"]):
                there[m[1]] = m[0]
                if m[1] not in seen and m[0][:10] >= (since - timedelta(days=3)).isoformat(): new[m[1]] = m
            time.sleep(0.5)
    ms = once(sorted(new.values(), key=lambda m: (m[0], m[1])))
    for m in ms: play(book, m)
    print(len(ms), "new results")
    if ms or had.get("next") != [n for n in NEXT if n["to"] >= date.today().isoformat()]:
        through = max([through] + [m[0] for m in ms]); cut = (date.fromisoformat(through[:10]) - timedelta(days=16)).isoformat()
        # the last fortnight's matches by their ids, so none is counted twice, here or in the app
        write(book, through, path, {i for i, d in there.items() if d[:10] >= cut})
    draws(boards, os.path.join(folder, "tennis-draws.json"))


def bracket(url):
    """the draw's first round in order: [[player, seed], [player, seed]] a match, from ESPN's bracket page"""
    m = re.search(r"window\['__espnfitt__'\]\s*=\s*(\{.*?\});</script>", get(url), re.S)
    b = json.loads(m.group(1))["page"]["content"]["bracket"] if m else {}
    first = [x for x in b.get("matchups", []) if x.get("roundId") == 1]
    if not first: return []
    size = max(x["bracketLocation"] for x in first); out = [None] * size
    for x in first:
        def side(k):
            c = x.get(k) or {}
            return [str(c.get("id") or ""), c.get("name") or "TBD", str(c.get("seed") or "")]
        out[x["bracketLocation"] - 1] = [side("competitorOne"), side("competitorTwo")]
    return out


def draws(boards, path):
    out = {"v": 1, "built": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "events": {}}
    for b in boards:
        for e in b.get("events", []):
            slugs = {(g.get("grouping") or {}).get("slug") for g in e.get("groupings", [])}
            for t, slug, kind in (("atp", "mens-singles", 1), ("wta", "womens-singles", 2)):
                if slug not in slugs or t in out["events"].get(e["id"], {}): continue
                link = next((l["href"] for l in e.get("links", []) if "bracket" in l.get("rel", [])), "")
                if not link: continue
                try: d = bracket(re.sub(r"/type/\d+", "/type/%d" % kind, link))
                except Exception as x: print("no draw for", e["id"], t, str(x)[:100]); continue
                if d: out["events"].setdefault(e["id"], {})[t] = d
                time.sleep(1)
    had = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    if had.get("events") != out["events"]: json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("%s: %s" % (path, {k: {t: len(d) for t, d in v.items()} for k, v in out["events"].items()}))


if __name__ == "__main__":
    how = sys.argv[1]
    if how == "full": full(sys.argv[2], sys.argv[3])
    elif how == "update": update(sys.argv[2])
    elif how == "draw":
        num, year = sys.argv[3].split("-"); o = {"v": 1, "built": "", "events": {sys.argv[3]: {}}}
        for t, kind in (("atp", 1), ("wta", 2)):
            o["events"][sys.argv[3]][t] = bracket("https://www.espn.com/tennis/bracket/_/year/%s/tournamentId/%s/type/%d" % (year, num, kind)); time.sleep(1)
        json.dump(o, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":")); print({t: len(d) for t, d in o["events"][sys.argv[3]].items()})
