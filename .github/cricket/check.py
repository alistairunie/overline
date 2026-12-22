"""Whether a new file should replace the site's: exit 0 to commit it, 1 when nothing's changed, 2 when it looks wrong.
The Teams tab's (hist/test.json and the others, 8.6.27) have results and no grounds, so they're looked at their own way."""
import json, os, sys
new = json.load(open(sys.argv[2], encoding="utf-8"))
old = json.load(open(sys.argv[1], encoding="utf-8")) if os.path.exists(sys.argv[1]) else {}
if "log" in new:
    if new.get("v") != 1 or len(new.get("players", {})) < 150 or len(new.get("games", [])) < 100 or len(new.get("bat", {})) < 10 or not new.get("to"):
        print("doesn't look right:", len(new.get("players", {})), "players,", len(new.get("games", [])), "matches"); sys.exit(2)
    if old.get("to") and new["to"] < old["to"]:
        print("older than what's there:", new["to"], "<", old["to"]); sys.exit(2)
    # (where the two years start moves on a day at a time: only a new match, or somebody dropping out, is worth a commit)
    same = lambda d: {k: v for k, v in d.items() if k not in ("since", "bat", "bowl")}
    if same(old) == same(new): print("no change, still to", new["to"]); sys.exit(1)
    print("to", new["to"], "|", len(new["players"]), "players |", len(new["games"]), "matches"); sys.exit(0)
if new.get("v") != 1 or len(new.get("players", {})) < 100 or len(new.get("venues", {})) < 10 or not new.get("through"):
    print("doesn't look right:", len(new.get("players", {})), "players,", len(new.get("venues", {})), "grounds"); sys.exit(2)
if old.get("through") and new["through"] < old["through"]:
    print("older than what's there:", new["through"], "<", old["through"]); sys.exit(2)
strip = lambda d: {k: v for k, v in d.items() if k != "built"}
if strip(old) == strip(new):
    print("no change, still to", new["through"]); sys.exit(1)
print("to", new["through"], "|", len(new["players"]), "players |", len(new["venues"]), "grounds"); sys.exit(0)
