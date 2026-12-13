#!/usr/bin/env python3
"""E-stim sequences: random runs of profile segments, never one lonely pulse.

Each sequence chains XToys profiles back to back. A new action replaces the
one that is playing (every profile starts by stopping the others), so any
profile can be cut to any length and nothing is ever stopped in between.
Segments are random in kind, order, length and level; the same kind never
plays twice running, and a short tap-and-silence sometimes breaks the run so
the next part can't be timed.

Palettes:
  training   during a session: 50% maximum (gag reflex, balance in heels)
  tease      breaks after good work: rising edges, glows, waves
  torment    breaks and punishments: thrust, stutter, corrections, fast beats
  mixed      breaks: mostly torment with teasing in between

    python3 vk_stim.py run torment --seconds 300 [--live]
    python3 vk_stim.py punish --minutes 5 [--live]     # torment, ends on thrust
    python3 vk_stim.py plan mixed --seconds 120        # print a plan only

Every level stays at or above 44% where it is meant to be felt (the trainee
feels nothing below about 40%) and at or below 85% (50% in training).
Punishment output has no evening allowance (8 Dec); its time is still logged.
"""
import argparse
import datetime as dt
import random
import time

import xtoys

PUNISH_MAX_S = None      # no evening allowance (trainee's decision, 8 Dec); 85% and the 50% training cap stay
TORMENT_KINDS = {"thrust", "irritant", "correction", "jolt", "fast_beat"}

# kind: (weight, min s, max s) per palette
PALETTES = {
    "training": {"beat": (4, 25, 60), "insistent": (3, 20, 50), "bursts": (3, 30, 60), "tap": (1, 4, 10)},
    "tease": {"edge": (3, 25, 60), "glow": (3, 20, 45), "waves": (3, 20, 45), "treat": (2, 20, 40), "tap": (1, 4, 10)},
    "torment": {"thrust": (5, 25, 70), "irritant": (3, 15, 40), "correction": (2, 8, 24), "fast_beat": (2, 15, 30),
                "jolt": (1, 4, 4), "tap": (1, 3, 8)},
    "mixed": {"thrust": (4, 25, 60), "irritant": (2, 15, 35), "correction": (1, 8, 16), "edge": (2, 25, 50),
              "waves": (2, 20, 40), "insistent": (2, 20, 40), "tap": (1, 4, 10)},
}


def payload(kind, d, r):
    """The webhook payload for one segment of d seconds, and the seconds it really lasts."""
    if kind == "thrust":
        return {"action": "thrust", "p1": max(10, d)}, d
    if kind == "irritant":
        return {"action": "irritant", "p1": max(10, d)}, d
    if kind == "correction":
        return {"action": "correction"}, 8
    if kind == "jolt":
        return {"action": "jolt"}, 4
    if kind == "fast_beat":
        return {"action": "metronome_insistent", "p1": r.randint(125, 140), "p3": 1}, d
    if kind == "beat":
        return {"action": "metronome", "p1": r.randint(90, 130), "p3": 1 + d // 60}, d
    if kind == "insistent":
        return {"action": "metronome_insistent", "p1": r.randint(100, 135), "p3": 1 + d // 60}, d
    if kind == "bursts":
        return {"action": "distraction", "p1": 1 + d // 60}, d
    if kind == "edge":
        return {"action": "edge"}, d                  # cut off part-way up a ramp: never the same point
    if kind == "glow":
        return {"action": "glow", "p1": r.randint(88, 99)}, d
    if kind == "waves":
        return {"action": "bedtime", "p1": 1 + d // 60}, d
    if kind == "treat":
        return {"action": "treat"}, d
    if kind == "tap":                                 # double tap, then silence
        return {"action": "reminder"}, d
    raise ValueError(kind)


def plan(palette, seconds, r, end_on=None):
    kinds = PALETTES[palette]
    segs, t, last = [], 0, None
    while t < seconds - 8:
        k = r.choices(list(kinds), [w for w, _, _ in kinds.values()])[0]
        if k == last or (k == "tap" and not segs):
            continue
        _, lo, hi = kinds[k]
        d = min(r.randint(lo, hi), max(4, seconds - t))
        if k == "correction":
            for _ in range(max(1, d // 8)):
                segs.append(("correction", 8))
            t += 8 * max(1, d // 8)
        else:
            segs.append((k, d))
            t += d
        last = k
    if end_on:
        segs.append((end_on, 30))
    return segs


def punish_used(state):
    today = dt.date.today().isoformat()
    return state.get("punish_s", 0) if state.get("punish_day") == today else 0


def torment_left():
    if PUNISH_MAX_S is None:
        return float("inf")
    return PUNISH_MAX_S - punish_used(xtoys.load_state())


def add_torment(seconds):
    state = xtoys.load_state()
    state.update(punish_day=dt.date.today().isoformat(), punish_s=punish_used(state) + seconds,
                 last_punish_ts=time.time())
    xtoys.save_state(state)


def run(palette, seconds, live, r=None, end_on=None, say=None, halt=None, post=None):
    """Play a sequence. say(i) may return text to speak between segments;
    halt() returning True ends it at once (the next profile takes over).
    Torment beyond the evening's allowance is swapped for the palette's other
    kinds. Returns the seconds played."""
    r = r or random.Random()
    post = post or xtoys.post
    left = torment_left() if live else float("inf")
    segs, t = [], 0
    for k, d in plan(palette, seconds, r, end_on):
        if k in TORMENT_KINDS:
            if t + d > left:
                continue
            t += d
        segs.append((k, d))
    played = 0
    for i, (k, d) in enumerate(segs):
        if halt and halt():
            break
        p, secs = payload(k, d, r)
        post(p, live)
        text = say(i) if say else None
        if text:
            time.sleep(3 if live else 0)
            post({"action": "speak", "text": text}, live)
            secs -= 3
        end = time.time() + max(0, secs)
        while live and time.time() < end and not (halt and halt()):
            time.sleep(min(1, end - time.time()))
        played += d
        if live and k in TORMENT_KINDS:
            add_torment(d)
    return played


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "plan"):
        s = sub.add_parser(name)
        s.add_argument("palette", choices=list(PALETTES))
        s.add_argument("--seconds", type=int, default=120)
        s.add_argument("--live", action="store_true")
    pp = sub.add_parser("punish")
    pp.add_argument("--minutes", type=float, default=5)
    pp.add_argument("--live", action="store_true")
    a = ap.parse_args()
    if a.cmd == "plan":
        print(plan(a.palette, a.seconds, random.Random()))
    elif a.cmd == "run":
        run(a.palette, a.seconds, a.live)
    else:
        lines = ["Madame Aleksandra closes the basement door. The prefect chooses. It does not stop.",
                 "Again. You thought that was the end.", "The prefect hasn't finished with you.",
                 "Hold still. Heels together.", "Not yet. Not nearly.",
                 "Madame Aleksandra says the basement girls learn faster this way."]
        r = random.Random()
        first, rest = lines[0], lines[1:]
        r.shuffle(rest)
        say = lambda i: first if i == 0 else (rest.pop() if rest and r.random() < 0.4 else None)
        run("torment", int(a.minutes * 60) - 30, a.live, r, end_on="thrust", say=say)
        xtoys.post({"action": "speak", "text": "Enough. The prefect writes it down."}, a.live)


if __name__ == "__main__":
    main()
