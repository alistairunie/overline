"""Whether the new cricket-bbl.json should replace the old: exit 0 to commit it, 1 when nothing's changed, 2 when it looks wrong."""
import json, os, sys
new = json.load(open(sys.argv[2], encoding="utf-8"))
old = json.load(open(sys.argv[1], encoding="utf-8")) if os.path.exists(sys.argv[1]) else {}
if new.get("v") != 1 or len(new.get("players", {})) < 100 or len(new.get("venues", {})) < 10 or not new.get("through"):
    print("doesn't look right:", len(new.get("players", {})), "players,", len(new.get("venues", {})), "grounds"); sys.exit(2)
if old.get("through") and new["through"] < old["through"]:
    print("older than what's there:", new["through"], "<", old["through"]); sys.exit(2)
strip = lambda d: {k: v for k, v in d.items() if k != "built"}
if strip(old) == strip(new):
    print("no change, still to", new["through"]); sys.exit(1)
print("to", new["through"], "|", len(new["players"]), "players |", len(new["venues"]), "grounds"); sys.exit(0)
