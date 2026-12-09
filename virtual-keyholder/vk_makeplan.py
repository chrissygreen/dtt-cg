"""Build a secret, randomised night plan for vk_night.py.

    python3 vk_makeplan.py OUTDIR --start 20:00 --bed 22:05-22:20 --sessions 3-6
        [--punishment] [--pass-adj N] [--seal] [--lockin] [--cruel]
        [--twists 6-8] [--hands] [--window]

Writes OUTDIR/s1.json.. (planner.py), OUTDIR/standby.json and OUTDIR/plan.json.
Prints only "plan written": the number, styles, lengths and times of the
sessions are never shown (the trainee asked not to know them).

Shape: each session a different style where possible; length bands short
(6-10 min), medium (12-22) or long (28-35), at least one short and one long
when they fit; irregular gaps of 4-25 min; heads-up of 3, 1 or 0 minutes
(at least one 0, never the first). Everything ends five minutes before
bedtime.
"""
import argparse
import datetime as dt
import json
import os
import random
import secrets
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STYLES = ["ladder", "sprint", "grind", "holds", "chaos", "pyramid", "mixed"]
BANDS = {"short": "6-10", "medium": "12-22", "long": "28-35"}


def hm(s):
    return dt.datetime.combine(dt.date.today(), dt.time(*map(int, s.split(":"))))


def rng(s):
    lo, hi = s.split("-")
    return lo, hi


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("outdir")
    ap.add_argument("--start", default="20:00")
    ap.add_argument("--bed", default="22:05-22:20", help="bedtime range HH:MM-HH:MM")
    ap.add_argument("--sessions", default="3-6")
    ap.add_argument("--punishment", action="store_true")
    ap.add_argument("--pass-adj", type=int, default=0)
    ap.add_argument("--seal", action="store_true")
    ap.add_argument("--lockin", action="store_true")
    ap.add_argument("--cruel", action="store_true")
    ap.add_argument("--twists", default="6-8")
    ap.add_argument("--hands", action="store_true", help="one session trained with wrists tied behind")
    ap.add_argument("--window", action="store_true", help="one session with curtains open in the dark")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    r = random.Random(secrets.randbits(32))
    b0, b1 = (hm(x) for x in a.bed.split("-"))
    bed = b0 + dt.timedelta(minutes=r.randint(0, max(0, int((b1 - b0).total_seconds() // 60))))
    n_lo, n_hi = map(int, a.sessions.split("-"))
    best = None
    for _ in range(60):
        n = r.randint(n_lo, n_hi)
        styles = r.sample(STYLES, min(n, len(STYLES))) + r.choices(STYLES, k=max(0, n - len(STYLES)))
        bands = [r.choice(list(BANDS)) for _ in range(n)]
        if n >= 2 and ("short" not in bands or "long" not in bands):
            continue
        sess, cur = [], hm(a.start)
        for i in range(n):
            f = os.path.join(a.outdir, f"s{i + 1}.json")
            cmd = [sys.executable, os.path.join(HERE, "planner.py"), f, "--style", styles[i],
                   "--minutes", BANDS[bands[i]], "--pass-adj", str(a.pass_adj)]
            if a.punishment:
                cmd.append("--punishment")
            subprocess.run(cmd, capture_output=True, check=True, cwd=HERE)
            sec = json.load(open(f + ".meta.json"))["planned_seconds"]
            warn = 3 if i == 0 else r.choice([3, 1, 0])
            end = cur + dt.timedelta(seconds=sec + 180)
            sess.append({"at": cur.strftime("%H:%M"), "file": f, "warn_min": warn,
                         "window": 15 if i == 0 else 10, "_end": end})
            cur = end + dt.timedelta(minutes=r.randint(4, 25))
        while sess and sess[-1]["_end"] > bed - dt.timedelta(minutes=5):
            sess.pop()
        ok = len(sess) >= n_lo and any(s["warn_min"] == 0 for s in sess[1:])
        if ok:
            best = sess
            break
        if best is None or len(sess) > len(best):
            best = sess
    sess = best
    if len(sess) > 1 and not any(s["warn_min"] == 0 for s in sess[1:]):
        sess[r.randrange(1, len(sess))]["warn_min"] = 0
    for s in sess:
        s.pop("_end")
    standby = os.path.join(a.outdir, "standby.json")
    subprocess.run([sys.executable, os.path.join(HERE, "planner.py"), standby, "--state", "standby"],
                   capture_output=True, check=True, cwd=HERE)
    twists = {}
    heads = [i for i in range(1, len(sess)) if sess[i]["warn_min"] > 0]
    r.shuffle(heads)
    if a.hands and heads:
        twists[f"headsup {heads.pop()}"] = "hands"
    if a.window:
        twists[f"headsup {heads.pop()}" if heads else f"break {r.randint(1, len(sess))}"] = "window"
    lo, hi = map(int, a.twists.split("-"))
    plan = {"sessions": sess, "standby": standby, "bedtime": bed.strftime("%H:%M"),
            "seal": a.seal, "lockin": a.lockin, "cruel": a.cruel, "twists_n": [lo, hi], "twists": twists}
    with open(os.path.join(a.outdir, "plan.json"), "w") as f:
        json.dump(plan, f, indent=1)
    print("plan written")


if __name__ == "__main__":
    main()
