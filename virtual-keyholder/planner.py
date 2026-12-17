"""Virtual keyholder session planner (v2 rules, see SPEC.md §0).

Writes one DTT template (JSON body for PATCH /api/v1/dtt/templates/{id}) to a
file. Usage:

    python3 planner.py OUT.json [--redemption] [--punishment] [--seed N] [--style S]
    (S: mixed ladder sprint grind holds chaos pyramid; random if omitted)
    [--minutes LO-HI]  session length range, e.g. 6-10 (short) or 28-35 (long)
    python3 planner.py OUT.json --state standby|done
    python3 planner.py OUT.json --quiz [--pass-adj N]      # pop quiz
    python3 planner.py OUT.json --blind [--minutes LO-HI]  # hooded with eye covers on:
    (freeform and holds only, each called out by vk_blind.py)
    python3 planner.py OUT.json --blind-one [--kind freeform|endurance] [--minutes N]
    (one blind segment as a session; a blind block is several, described one by one)
    (--pass-adj N: the keyholder mood's pass-mark adjustment, not on redemptions)

Levels are in template units and are tuned by hand from recent results until
the always-on service exists. Session contents are never printed.
"""

import json
import random
import secrets
import sys

DEPTH = 25  # fixed by decision
LEVELS = {
    "repetition": {"speed": 118, "reps": (60, 90)},
    "bounce": {"speed": 105, "reps": (50, 80)},
    "endurance": {"hold": (60, 120), "rare_hold": (150, 200), "surprise_hold": (240, 300)},
    "freeform": {"rpm": (100, 120), "rare_rpm": (125, 135)},
}
SPEED_MAX = {"bounce": 115, "repetition": 135, "freeform": 138}  # trainer refuses faster (9 Dec)
SEC_PER_REP = {"repetition": 1.8, "bounce": 2.3}
# Freeform: the longer it runs, the slower it must be. The trainee (11 Dec):
# 60 strokes a minute for long stretches, 120 for no more than 2 minutes.
# No upper limit on length (trainee, 12 Dec: 30-minute freeforms are routine,
# 60 minutes has been done); only the pace falls.
FREEFORM_RPM = {1: (100, 125), 2: (95, 120), 3: (80, 95), 4: (70, 85), 5: (65, 75)}
FREEFORM_RPM_LONG = (55, 65)          # 6-30 minutes
FREEFORM_RPM_VERY_LONG = (50, 60)     # over 30 minutes


def freeform_rpm(r, minutes, hard=0):
    lo, hi = FREEFORM_RPM.get(minutes, FREEFORM_RPM_LONG if minutes <= 30 else FREEFORM_RPM_VERY_LONG)
    return min(r.randint(lo, hi) + hard * 3, hi)
OVERHEAD_S = 12
FAIL_TEXTS = ["Not good enough. Again.", "Again. Properly this time.", "Sloppy. Again.",
              "You can do better.", "Focus.", "Disappointing."]
DONE_TEXTS = ["Good. Rest until the next.", "Done. For now.", "Adequate. Rest.", "That will do."]


def seconds(seg):
    t = seg["type"]
    if t in SEC_PER_REP:
        base = LEVELS[t]["speed"]
        return seg["duration"] * SEC_PER_REP[t] * base / max(seg["speed"], 1) + OVERHEAD_S
    if t == "freeform":
        return seg["duration"] * 60 + OVERHEAD_S
    return seg["duration"] + OVERHEAD_S


def segment(r, kind, hard=0, graded=True, pass_mark=None, allow_rare=True):
    lv = LEVELS[kind]
    if kind in ("repetition", "bounce"):
        seg = {"type": kind, "duration": r.randint(*lv["reps"]) + hard * 12,
               "speed": lv["speed"] + hard * 6 + r.choice([-3, 0, 3])}
    elif kind == "endurance":
        rare = allow_rare and r.random() < 1 / 6
        rng = lv["rare_hold"] if rare else lv["hold"]
        if allow_rare and r.random() < 1 / 15:   # the odd surprise long hold (trainee, 12 Dec)
            rng = lv["surprise_hold"]
        seg = {"type": kind, "duration": r.randint(*rng), "speed": 10}
    else:
        rare = allow_rare and r.random() < 1 / 6
        seg = {"type": kind, "duration": 1, "speed": r.randint(*(lv["rare_rpm"] if rare else lv["rpm"]))}
    if kind in SPEED_MAX:
        seg["speed"] = min(seg["speed"], SPEED_MAX[kind])
    seg.update({"repeat": 1, "passFailEnabled": False})  # pass/fail judged by the service
    if graded:
        seg["_pass"] = pass_mark or r.choice([86, 88, 90, 92])
    return seg


def quiz(seed=None, pass_adj=0):
    """Pop quiz (SPEC.md §4c): a short warm-up and one graded segment."""
    seed = seed if seed is not None else secrets.randbits(32)
    r = random.Random(seed)
    warm = segment(r, "repetition", -2, False)
    warm["duration"] = 20
    body = segment(r, r.choice(["repetition", "bounce", "freeform"]), 0, True, allow_rare=False)
    body["_pass"] += pass_adj
    segs = [warm, body]
    thresholds = [{"order": i, "type": s["type"], "threshold": s.pop("_pass")}
                  for i, s in enumerate(segs) if "_pass" in s]
    template = {"name": "Session", "message": r.choice(DONE_TEXTS), "handsFreeMode": True,
                "targetDepth": DEPTH, "targetWindow": round(r.uniform(2.2, 2.5), 1), "Segment": segs}
    return template, {"seed": seed, "quiz": True, "thresholds": thresholds,
                      "planned_seconds": int(sum(seconds(s) for s in segs))}


STYLES = ["mixed", "ladder", "sprint", "grind", "holds", "chaos", "pyramid",
          "intervals", "ambush", "marathon"]


def styled(r, kind, hard, mark, style, i, n):
    """One body segment shaped by the session's style. i/n: position in the run."""
    seg = segment(r, kind, hard, True, mark)
    t = seg["type"]
    if t in ("repetition", "bounce"):
        base = LEVELS[t]["speed"] + hard * 6
        if style == "ladder":            # climbs: each step faster and longer
            seg["speed"] = base - 12 + round(24 * i / max(n - 1, 1))
            seg["duration"] = 30 + 10 * i
        elif style == "pyramid":         # up to the middle, then back down
            k = 1 - abs(2 * i / max(n - 1, 1) - 1)
            seg["speed"] = base - 10 + round(22 * k)
            seg["duration"] = 30 + round(60 * k)
        elif style == "sprint":          # short, fast, many
            seg["speed"] = base + r.randint(6, 18)
            seg["duration"] = r.randint(18, 40)
        elif style == "grind":           # long and relentless, a little slower
            seg["speed"] = base - r.randint(4, 12)
            seg["duration"] = r.randint(100, 150)
        elif style == "intervals":       # alternate flat-out bursts and slow sets
            fast = i % 2 == 0
            seg["speed"] = base + (r.randint(8, 18) if fast else -r.randint(10, 20))
            seg["duration"] = r.randint(20, 35) if fast else r.randint(60, 100)
        elif style == "ambush":          # gentle first half, brutal second half
            late = i >= n // 2
            seg["speed"] = base + (r.randint(8, 18) if late else -r.randint(8, 16))
            seg["duration"] = r.randint(70, 130) if late else r.randint(25, 45)
        elif style == "marathon":        # few, very long sets
            seg["speed"] = base - r.randint(0, 8)
            seg["duration"] = r.randint(150, 220)
        elif style == "chaos":           # anything goes, every segment different
            seg["speed"] = base + r.randint(-18, 18)
            seg["duration"] = r.choice([r.randint(15, 30), r.randint(50, 90), r.randint(110, 150)])
        else:
            seg["speed"] = base + r.randint(-8, 8)
            seg["duration"] = r.randint(35, 110) + hard * 10
    elif t == "endurance":
        if style == "holds":
            seg["duration"] = r.choice([r.randint(30, 60), r.randint(90, 150), r.randint(160, 200)])
        elif style == "intervals":
            seg["duration"] = r.randint(15, 40)
        elif style == "ambush" and i >= n // 2:
            seg["duration"] = r.randint(120, 200)
        elif style in ("sprint", "chaos"):
            seg["duration"] = r.randint(20, 75)
    elif t == "freeform":
        if style in ("sprint", "chaos", "intervals"):
            seg["speed"] = r.randint(110, 138)
        elif style == "marathon":
            seg["duration"] = r.choice([5, 6, 8, 10, 12])
            seg["speed"] = freeform_rpm(r, seg["duration"], hard)
        elif style == "grind":
            seg["duration"] = r.choice([2, 3, 4])
            seg["speed"] = freeform_rpm(r, seg["duration"], hard)
        elif r.random() < 0.25:          # now and then a long, slow one
            seg["duration"] = r.choice([3, 4, 5, 6, 8, 10])
            seg["speed"] = freeform_rpm(r, seg["duration"], hard)
    if t == "endurance":
        seg["speed"] = 10
    else:   # bounce above ~115 is refused by the trainer ("couldn't refresh", 9 Dec)
        seg["speed"] = max(60, min(seg["speed"], SPEED_MAX.get(t, 135)))
    seg["duration"] = max(1, seg["duration"])
    return seg


def plan(redemption=False, punishment=False, seed=None, pass_adj=0, style=None, span=None):
    seed = seed if seed is not None else secrets.randbits(32)
    r = random.Random(seed)
    style = style or ("mixed" if redemption else r.choice(STYLES))
    minutes = r.randint(*span) if span else r.randint(25, 30) if redemption else r.randint(12, 26)
    warm = [segment(r, "repetition", -2, False), segment(r, "endurance", 0, False)]
    warm[0]["duration"] = r.randint(25, 45)
    warm[0]["speed"] += r.randint(-6, 6)
    warm[1]["duration"] = r.randint(30, 60)
    if r.random() < 0.3:
        r.shuffle(warm)
    # Not every session eases in or out (trainee, 17 Dec: too predictable).
    if not redemption and r.random() < 0.35:
        warm = warm[:1] if r.random() < 0.5 else []
    cool = segment(r, r.choice(["bounce", "repetition"]), -2, False)
    cool["duration"] = r.randint(25, 45)
    if not redemption and r.random() < 0.3:
        cool = None
    used = sum(seconds(s) for s in warm) + (seconds(cool) if cool else 0)
    weights = {"mixed": {"repetition": 3, "bounce": 3, "endurance": 1.2, "freeform": 1.2},
               "ladder": {"repetition": 3, "bounce": 2, "endurance": 0.5, "freeform": 0.3},
               "pyramid": {"repetition": 3, "bounce": 3, "endurance": 0.6, "freeform": 0.3},
               "sprint": {"repetition": 3, "bounce": 2, "endurance": 0.8, "freeform": 1.5},
               "grind": {"repetition": 2, "bounce": 2, "endurance": 1, "freeform": 1},
               "holds": {"repetition": 1.5, "bounce": 1.5, "endurance": 3, "freeform": 0.5},
               "chaos": {"repetition": 2, "bounce": 2, "endurance": 1.5, "freeform": 1.5},
               "intervals": {"repetition": 2, "bounce": 2, "endurance": 2, "freeform": 1},
               "ambush": {"repetition": 2.5, "bounce": 2.5, "endurance": 1.5, "freeform": 1},
               "marathon": {"repetition": 2, "bounce": 1.5, "endurance": 1, "freeform": 2}}[style]
    hard = 1 if punishment else 0
    body = []
    # Surprises (trainee, 17 Dec: wanted noticeable ones): up to three, each a
    # different kind of trap, placed at random among the body.
    traps = []
    if not redemption:
        for _ in range(r.choice([0, 1, 1, 2, 2, 3])):
            k = r.choice(["burst", "long_hold", "double", "slow_burn"])
            if k == "burst":        # short, at the trainer's top speed
                t = segment(r, r.choice(["repetition", "bounce"]), 2, True, 90)
                t["speed"] = SPEED_MAX[t["type"]]; t["duration"] = r.randint(25, 45)
                traps.append(t)
            elif k == "long_hold":  # a hold well past the usual
                t = segment(r, "endurance", 0, True, 92, allow_rare=False)
                t["duration"] = r.randint(150, 240); traps.append(t)
            elif k == "double":     # a fast set straight after a hold, no breath between
                h = segment(r, "endurance", 0, True, 90, allow_rare=False); h["duration"] = r.randint(60, 100)
                f = segment(r, "repetition", 2, True, 90); f["duration"] = r.randint(30, 50)
                traps.append([h, f])
            else:                   # a long, slow freeform that never lets up
                t = segment(r, "freeform", 0, True, 92, allow_rare=False)
                t["duration"] = r.choice([3, 4, 5]); t["speed"] = freeform_rpm(r, t["duration"])
                traps.append(t)
        for t in traps:
            for x in (t if isinstance(t, list) else [t]):
                used += seconds(x)
    est_n = {"sprint": 14, "chaos": 10, "ladder": 7, "pyramid": 7, "grind": 4, "holds": 8,
             "intervals": 10, "ambush": 8, "marathon": 4}.get(style, 8)
    i = 0
    while used < minutes * 60 - 45:
        if style in ("ladder", "pyramid") and i >= est_n:
            break
        kind = r.choices(list(weights), list(weights.values()))[0]
        mark = r.choice([86, 88, 90]) if redemption else None
        seg = styled(r, kind, -1 if redemption else hard, mark, style, i, est_n)
        if used + seconds(seg) > minutes * 60 + 60:
            break
        body.append(seg)
        used += seconds(seg)
        i += 1
    if style not in ("ladder", "pyramid", "ambush"):
        r.shuffle(body)
    for t in traps:                      # drop the traps in at random places
        at = r.randint(0, len(body))
        body[at:at] = t if isinstance(t, list) else [t]
    segs = warm + body + ([cool] if cool else [])
    # Depth progression and target window are set once per session by the
    # dashboard. Vary them from session to session (trainee, 17 Dec). The
    # firmware already deepens the target through every rep/bounce segment
    # and narrows the endurance window through each hold, in proportion to
    # depth (30 = 100%).
    if redemption:
        depth, window = DEPTH, round(r.uniform(2.2, 2.5), 1)
    else:
        depth = r.choice([20, 22, 25, 25, 28, 30])
        window = round(r.uniform(1.8, 3.0), 1)
        if style in ("sprint", "chaos", "intervals", "ambush") and r.random() < 0.5:
            window = round(r.uniform(1.8, 2.2), 1)   # tighter on the hard styles
    thresholds = [{"order": i, "type": s["type"], "threshold": s.pop("_pass") + (0 if redemption else pass_adj)}
                  for i, s in enumerate(segs) if "_pass" in s]
    template = {"name": "Session", "message": r.choice(DONE_TEXTS), "handsFreeMode": True,
                "targetDepth": depth, "targetWindow": window, "Segment": segs}
    return template, {"seed": seed, "style": style, "thresholds": thresholds, "planned_seconds": int(used),
                      "depth": depth, "window": window}


def blind(seed=None, pass_adj=0, span=None):
    """Hooded and blind (eye covers on): the trainee can't see the trainer, so
    only segments that can be followed by voice: freeform (time and strokes per
    minute called out) and endurance holds (time called out). Hood rules
    (SPEC.md 11h). No cap on length or holds (trainee, 12 Dec)."""
    seed = seed if seed is not None else secrets.randbits(32)
    r = random.Random(seed)
    minutes = r.randint(*span) if span else r.randint(6, 15)

    def hold(lo, hi, graded=True):
        seg = segment(r, "endurance", 0, graded, allow_rare=False)
        seg["duration"] = r.randint(lo, hi)
        return seg

    def free(minutes, graded=True, warm=False):
        seg = segment(r, "freeform", 0, graded, allow_rare=False)
        seg["duration"] = minutes
        seg["speed"] = freeform_rpm(r, minutes) - (15 if warm else 0)
        return seg

    segs = [hold(20, 35, False), free(1, False, warm=True)]
    used = sum(seconds(s) for s in segs)
    last = "freeform"
    while True:
        kind = "endurance" if last == "freeform" or r.random() < 0.35 else "freeform"
        seg = hold(30, 120) if kind == "endurance" else free(r.choice([1, 1, 2, 3, 4, 5]))
        if used + seconds(seg) > minutes * 60:
            break
        segs.append(seg)
        used += seconds(seg)
        last = kind
    thresholds = [{"order": i, "type": s["type"], "threshold": s.pop("_pass") + pass_adj}
                  for i, s in enumerate(segs) if "_pass" in s]
    template = {"name": "Session", "message": r.choice(DONE_TEXTS), "handsFreeMode": True,
                "targetDepth": DEPTH, "targetWindow": round(r.uniform(2.3, 2.5), 1), "Segment": segs}
    return template, {"seed": seed, "style": "blind", "blind": True, "thresholds": thresholds,
                      "planned_seconds": int(used)}


def blind_one(seed=None, pass_adj=0, kind=None, minutes=None):
    """One blind segment as its own session (trainee, 12 Dec): segments follow
    each other too quickly to be described in between, so a blind block is a
    run of single-segment sessions, each described before it starts."""
    seed = seed if seed is not None else secrets.randbits(32)
    r = random.Random(seed)
    kind = kind or r.choice(["freeform", "freeform", "endurance"])
    seg = segment(r, kind, 0, True, allow_rare=False)
    if kind == "freeform":   # no cap on length: --minutes 30 (or a debt's minutes) is fine
        seg["duration"] = minutes or r.choice([1, 1, 2, 2, 3, 5, 8, 10, 15, 20, 30])
        seg["speed"] = freeform_rpm(r, seg["duration"])
    else:                    # holds mostly 30-120 s; now and then a surprise long one
        seg["duration"] = minutes * 60 if minutes else (
            r.randint(150, 300) if r.random() < 1 / 6 else r.randint(30, 120))
    thresholds = [{"order": 0, "type": kind, "threshold": seg.pop("_pass") + pass_adj}]
    template = {"name": "Session", "message": r.choice(DONE_TEXTS), "handsFreeMode": True,
                "targetDepth": DEPTH, "targetWindow": round(r.uniform(2.3, 2.5), 1), "Segment": [seg]}
    return template, {"seed": seed, "style": "blind-one", "blind": True, "thresholds": thresholds,
                      "planned_seconds": int(seconds(seg))}


STATE_NAMES = {"standby": "Not yet", "done": "Done for tonight"}
STATE_TEXTS = {"standby": ["Wait.", "Not yet.", "Patience."],
               "done": ["Done for tonight.", "Enough for tonight.", "Rest now."]}


def state_template(state, seed=None):
    """STANDBY or DONE (SPEC.md §5): one ungraded Repetition rep, hands-free.

    The trainer waits in the segment until one stroke, so the slot can be
    swapped to the next session while it waits.
    """
    r = random.Random(seed if seed is not None else secrets.randbits(32))
    seg = {"type": "repetition", "duration": 1, "speed": 60, "repeat": 1, "passFailEnabled": False}
    template = {"name": STATE_NAMES[state], "message": r.choice(STATE_TEXTS[state]),
                "handsFreeMode": True, "targetDepth": DEPTH, "targetWindow": 2.5, "Segment": [seg]}
    return template, {"state": state, "thresholds": [], "planned_seconds": 0}


if __name__ == "__main__":
    out = sys.argv[1]
    seed = int(sys.argv[sys.argv.index("--seed") + 1]) if "--seed" in sys.argv else None
    adj = int(sys.argv[sys.argv.index("--pass-adj") + 1]) if "--pass-adj" in sys.argv else 0
    if "--state" in sys.argv:
        tpl, meta = state_template(sys.argv[sys.argv.index("--state") + 1], seed)
    elif "--blind-one" in sys.argv:
        kd = sys.argv[sys.argv.index("--kind") + 1] if "--kind" in sys.argv else None
        mn = int(sys.argv[sys.argv.index("--minutes") + 1]) if "--minutes" in sys.argv else None
        tpl, meta = blind_one(seed, adj, kd, mn)
    elif "--blind" in sys.argv:
        sp = tuple(map(int, sys.argv[sys.argv.index("--minutes") + 1].split("-"))) if "--minutes" in sys.argv else None
        tpl, meta = blind(seed, adj, sp)
    elif "--quiz" in sys.argv:
        tpl, meta = quiz(seed, adj)
    else:
        st = sys.argv[sys.argv.index("--style") + 1] if "--style" in sys.argv else None
        sp = tuple(map(int, sys.argv[sys.argv.index("--minutes") + 1].split("-"))) if "--minutes" in sys.argv else None
        tpl, meta = plan("--redemption" in sys.argv, "--punishment" in sys.argv, seed, adj, st, sp)
    with open(out, "w") as f:
        json.dump(tpl, f)
    with open(out + ".meta.json", "w") as f:
        json.dump(meta, f)
    print("planned")
