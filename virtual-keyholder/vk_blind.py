"""Spoken cues for blind (hooded, eye covers on) training (SPEC.md 11h).

The trainee can't see the trainer, and segments follow each other too
quickly to be described in between (trainee, 12 Dec). So blind training is a
BLOCK of single-segment sessions (planner.py --blind-one), run back to back:

  for each session:
    1. write it to the DTT slot, then describe it by voice while the trainer
       still waits on "Not yet": "Next: freeform, two minutes, 95 strokes a
       minute." / "Next: a hold, 45 seconds."
    2. "Take the stroke." The one standby stroke loads the session; the
       standby goes back into the slot a few seconds later, ready for the next.
    3. "Go", a countdown ("Thirty seconds", "Ten") and "Stop".
    4. Wait until the run has uploaded (or a timeout), then "Rest", and on.

    python3 vk_blind.py block S1.json S2.json ... --standby STANDBY.json [--live]
    python3 vk_blind.py block ... --rest 45     # seconds of rest between sessions

Without --live it only prints the timeline. The trainer itself gives no sound
or vibration (trainee, 12 Dec), so these cues are all they have. Timing is
approximate: the trainer grades on its own clock.
"""

import argparse
import datetime as dt
import json
import time

import vk_watch
import xtoys

LOAD_S = 6             # stroke taken -> session loaded on the trainer
GO_S = 4               # then "Go"
WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six"}


def secs_words(s):
    if s % 60 == 0 and s >= 60:
        m = s // 60
        return f"{WORDS.get(m, m)} minute" + ("s" if m > 1 else "")
    return f"{s} seconds"


def describe(seg, last):
    tail = " The last one." if last else ""
    if seg["type"] == "freeform":
        return (f"Next: freeform, {secs_words(seg['duration'] * 60)}, "
                f"{seg['speed']} strokes a minute.{tail} Wait for my word."), seg["duration"] * 60
    if seg["type"] == "endurance":
        return f"Next: a hold, {secs_words(seg['duration'])}. All the way down, and stay.{tail} Wait for my word.", seg["duration"]
    raise SystemExit(f"{seg['type']} can't be followed blind")


def countdown(length):
    """[(offset_s, text)] from "Go"."""
    out = [(0, "Go.")]
    if length >= 90:
        out.append((length // 2, "Halfway."))
    if length >= 45:
        out.append((length - 30, "Thirty seconds."))
    if length >= 20:
        out.append((length - 10, "Ten."))
    out.append((length, "Stop. Breathe."))
    return out


class Out:
    def __init__(self, live):
        self.live = live
        self.t0 = time.monotonic()

    def say(self, text):
        if self.live:
            xtoys.send("speak", True, text=text)
        print(f"{time.monotonic() - self.t0:7.0f}s  {'spoken' if self.live else text}", flush=True)

    def wait(self, s):
        if self.live and s > 0:
            time.sleep(s)
        elif not self.live:
            self.t0 -= s


def finished(since, timeout_s, live):
    """Wait for a non-standby run created after `since` with its segment uploaded."""
    if not live:
        return True
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        runs = vk_watch.new_runs(since) or []
        for r in runs:
            if not vk_watch.is_state_run(r) and len(r.get("TrainerSegment") or []) >= 1:
                return True
        time.sleep(10)
    return False


def block(files, standby, rest, live):
    vk_watch.DRY = not live
    out = Out(live)
    for i, path in enumerate(files):
        with open(path) as f:
            seg = json.load(f)["Segment"]
        if len(seg) != 1:
            raise SystemExit(f"{path}: blind sessions have exactly one segment (planner.py --blind-one)")
        text, length = describe(seg[0], i == len(files) - 1)
        if not vk_watch.write_slot(path, "SESSION"):
            out.say("Wait. The trainer is not ready.")
            return
        out.say(text)
        out.wait(8)
        since = dt.datetime.now(dt.timezone.utc)
        out.say("Take the stroke.")
        out.wait(LOAD_S)
        vk_watch.write_slot(standby, "STANDBY")
        out.wait(GO_S)
        prev = 0
        for off, line in countdown(length):
            out.wait(off - prev)
            prev = off
            out.say(line)
        ok = finished(since, length + 180, live)
        if not ok:
            out.say("I didn't see that one finish. Stop, and wait for me.")
            return
        if i < len(files) - 1:
            out.say("Rest.")
            out.wait(rest)
    out.say("That's the block. Rest.")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("block")
    b.add_argument("sessions", nargs="+")
    b.add_argument("--standby", required=True)
    b.add_argument("--rest", type=int, default=45)
    b.add_argument("--live", action="store_true")
    a = p.parse_args()
    block(a.sessions, a.standby, a.rest, a.live)


if __name__ == "__main__":
    main()
