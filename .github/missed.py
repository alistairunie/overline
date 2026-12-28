"""How many runs in a row each part of a job has missed, so a job goes red only when it matters.

    python3 -I .github/missed.py COUNTS.json part=outcome ...

Each part reads somebody else's site, and what's on ours stays as it was when it can't be read. One run like that isn't news: they were busy, and the next run, half a day on, gets it
(all five failures from 19 to 28 December 2026 were that, and GitHub emailed about each). Three in a row is. COUNTS.json has how many each has missed since it last worked and goes in
with the job's own files. An outcome is GitHub's word for the step (steps.<id>.outcome): success, failure, cancelled or skipped, or a few with commas between them for a part that takes
more than one step. Skipped changes nothing. It warns about the ones missed, and gives the job "out" (GITHUB_OUTPUT) with the ones that have been out too long, or nothing."""
import json, os, sys

MOST = 3


def count(was, parts):
    now = dict(was)
    for name, how in parts:
        said = how.split(",")
        if "failure" in said or "cancelled" in said: now[name] = now.get(name, 0) + 1
        elif "success" in said: now.pop(name, None)
    return now


def main(path, *parts):
    parts = [p.split("=", 1) for p in parts]
    try: was = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError): was = {}
    now = count(was, parts); tried = {n for n, how in parts if "failure" in how or "cancelled" in how}
    if now != was:
        with open(path, "w", encoding="utf-8") as f: json.dump(now, f, separators=(",", ":"), sort_keys=True)
    out = sorted(n for n in now if now[n] >= MOST)
    for n in sorted(tried): print("::warning title=%s wasn't read::What's on the site stays as it was. %d in a row" % (n, now[n]))
    say = ", ".join("%s hasn't been read %d times running" % (n, now[n]) for n in out if n in tried)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f: f.write("out=%s\n" % say)
    print(say or ("all read" if not tried else "nothing's been out long enough to go red"))


if __name__ == "__main__": main(*sys.argv[1:])
