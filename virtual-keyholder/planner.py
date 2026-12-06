"""Virtual keyholder session planner (v2 rules, see SPEC.md §0).

Writes one DTT template (JSON body for PATCH /api/v1/dtt/templates/{id}) to a
file. Usage:

    python3 planner.py OUT.json [--redemption] [--punishment] [--seed N]
    python3 planner.py OUT.json --state standby|done
    python3 planner.py OUT.json --quiz [--pass-adj N]      # pop quiz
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
    "endurance": {"hold": (60, 120), "rare_hold": (150, 200)},
    "freeform": {"rpm": (100, 120), "rare_rpm": (125, 135)},
}
SEC_PER_REP = {"repetition": 1.8, "bounce": 2.3}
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
        seg = {"type": kind, "duration": r.randint(*(lv["rare_hold"] if rare else lv["hold"])), "speed": 10}
    else:
        rare = allow_rare and r.random() < 1 / 6
        seg = {"type": kind, "duration": 1, "speed": r.randint(*(lv["rare_rpm"] if rare else lv["rpm"]))}
    seg.update({"repeat": 1, "passFailEnabled": False})  # pass/fail judged by the service
    if graded:
        seg["_pass"] = pass_mark or r.choice([80, 82, 85])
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


def plan(redemption=False, punishment=False, seed=None, pass_adj=0):
    seed = seed if seed is not None else secrets.randbits(32)
    r = random.Random(seed)
    minutes = r.randint(25, 30) if redemption else r.randint(15, 25)
    warm = [segment(r, "repetition", -2, False), segment(r, "endurance", 0, False)]
    warm[0]["duration"] = 35
    warm[1]["duration"] = 45
    cool = segment(r, "bounce", -2, False)
    cool["duration"] = 35
    used = sum(seconds(s) for s in warm) + seconds(cool)
    weights = {"repetition": 3, "bounce": 3, "endurance": 1.2, "freeform": 1.2}
    hard = 1 if punishment else 0
    body = []
    if not redemption and r.random() < 0.3:  # one surprise segment sometimes
        surprise = segment(r, r.choice(["repetition", "bounce"]), 2, True, 78)
        body.append(surprise)
        used += seconds(surprise)
    while used < minutes * 60 - 45:
        kind = r.choices(list(weights), list(weights.values()))[0]
        mark = r.choice([86, 88, 90]) if redemption else None
        seg = segment(r, kind, -1 if redemption else hard, True, mark, allow_rare=not redemption)
        if used + seconds(seg) > minutes * 60 + 60:
            break
        body.append(seg)
        used += seconds(seg)
    r.shuffle(body)
    segs = warm + body + [cool]
    thresholds = [{"order": i, "type": s["type"], "threshold": s.pop("_pass") + (0 if redemption else pass_adj)}
                  for i, s in enumerate(segs) if "_pass" in s]
    template = {"name": "Session", "message": r.choice(DONE_TEXTS), "handsFreeMode": True,
                "targetDepth": DEPTH, "targetWindow": round(r.uniform(2.2, 2.5), 1), "Segment": segs}
    return template, {"seed": seed, "thresholds": thresholds, "planned_seconds": int(used)}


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
    elif "--quiz" in sys.argv:
        tpl, meta = quiz(seed, adj)
    else:
        tpl, meta = plan("--redemption" in sys.argv, "--punishment" in sys.argv, seed, adj)
    with open(out, "w") as f:
        json.dump(tpl, f)
    with open(out + ".meta.json", "w") as f:
        json.dump(meta, f)
    print("planned")
