"""Spoken cues for a blind (hooded, eye covers on) session (SPEC.md 11h).

The trainee can't see the trainer, so Madame Orla calls each segment as it
comes: freeform with its time and strokes per minute, holds with their time,
then countdowns and "stop". Only planner.py --blind sessions (freeform and
endurance) are supported. The timeline runs from the moment this starts: the
first line asks for the standby stroke, then segment one follows a few
seconds later. Timing is approximate; the trainer grades on its own clock.

    python3 vk_blind.py SESSION.json            # dry run: print the timeline
    python3 vk_blind.py SESSION.json --live     # speak it through XToys

Lines are spoken one segment at a time, never the plan ahead.
"""

import argparse
import json
import time

import xtoys

STANDBY_S = 8          # the one standby stroke, then the session starts
GAP_S = 10             # between segments (planner OVERHEAD_S is 12)
WORDS = {1: "one", 2: "two"}


def secs_words(s):
    if s % 60 == 0 and s >= 60:
        m = s // 60
        return f"{WORDS.get(m, m)} minute" + ("s" if m > 1 else "")
    return f"{s} seconds"


def timeline(segs):
    """[(offset_s, text)] for the whole session."""
    out, t = [(0, "Take the stroke. Then wait for my word.")], STANDBY_S
    n = len(segs)
    for i, s in enumerate(segs):
        last = " The last one." if i == n - 1 else ""
        if s["type"] == "freeform":
            length = s["duration"] * 60
            out.append((t, f"Freeform.{last} {secs_words(length)}, {s['speed']} strokes a minute. Go."))
        elif s["type"] == "endurance":
            length = s["duration"]
            out.append((t, f"Hold.{last} {secs_words(length)}. Down, and stay."))
        else:
            raise SystemExit(f"segment {i}: {s['type']} can't be followed blind")
        if length >= 45:
            out.append((t + length - 30, "Thirty seconds."))
        if length >= 20:
            out.append((t + length - 10, "Ten."))
        out.append((t + length, "Stop. Breathe." if i < n - 1 else "Stop. Done. Breathe."))
        t += length + GAP_S
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("session")
    p.add_argument("--live", action="store_true")
    a = p.parse_args()
    with open(a.session) as f:
        segs = json.load(f)["Segment"]
    lines = timeline(segs)
    if not a.live:
        for off, text in lines:
            print(f"+{off:4d}s  {text}")
        return
    t0 = time.monotonic()
    for off, text in lines:
        wait = t0 + off - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        xtoys.send("speak", True, text=text)
        print(f"+{off:4d}s  spoken", flush=True)


if __name__ == "__main__":
    main()
