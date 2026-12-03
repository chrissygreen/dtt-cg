"""Build the XToys "Virtual keyholder" script using Jobs and Steps.

JavaScript actions do not take effect from webhook-triggered callbacks in
XToys (tested 3 Dec 2026), so every profile is an XToys Job. Each profile has
its own webhook action (e.g. {"action":"thrust","p1":60}); "stop" stops all.

Output: virtual_keyholder_script.json (import via the script's Import/Export).
Run: python3 build_jobs.py
"""
import json
import os

CH = "part-estim-a"
WEBHOOK = "webhook-a"


def vol(pct):
    return {"type": "updateComponent", "action": "setVolume", "channel": CH,
            "rampTime": 0, "percentVolume": str(pct)}


def var(name, value):
    return {"type": "updateVariable", "variable": name, "value": str(value)}


def go(job, step):
    return {"type": "updateJob", "job": job, "action": "goTo", "step": step}


def start(job):
    return {"type": "updateJob", "job": job, "action": "start", "restart": True}


def stop(job):
    return {"type": "updateJob", "job": job, "action": "stop"}


def timer(seconds, *actions):
    return {"type": "stepState", "event": "timer", "amount": str(seconds), "actions": list(actions)}


def step(actions, *triggers):
    s = {"actions": list(actions)}
    if triggers:
        s["triggers"] = list(triggers)
    return s


def weighted(choices):
    """XToys random-from-list expression, e.g. (A|A|B)."""
    return "(" + "|".join(name for name, n in choices for _ in range(n)) + ")"


JOBS = {}

# ---------------------------------------------------------------- X3 thrust
# XToys rounds random timer ranges to whole seconds (and a range below 1 s
# rounds to 0 and never fires: tested 3 Dec). So every random delay is made of
# fixed-decimal step variants, and the (A|B|C) random step choice (which works)
# picks one. No step relies on a random timer.


def variants(job, steps, prefix, seconds, actions, nxt):
    """Add steps prefix_0..n, each with the same actions and one fixed timer
    going to nxt. Returns the random-pick expression for them."""
    names = []
    for i, sec in enumerate(seconds):
        name = f"{prefix}_{i}"
        steps[name] = step(list(actions), timer(sec, go(job, nxt)))
        names.append(name)
    return "(" + "|".join(names) + ")"


T = {}
IN_T = [0.30, 0.37, 0.44, 0.51]            # stroke length after the 80 ms swell
OUT_T = [0.6, 0.75, 0.9, 1.05, 1.2, 1.3]   # pull back
FLON_T = [0.22, 0.27, 0.32]                # flurry strokes
FLOFF_T = [0.28, 0.35, 0.42]
FLEND_T = [0.5, 0.7, 0.9]
PUSH_T = [2.5, 3.0, 3.5, 4.0]
PUSHEND_T = [0.7, 1.0, 1.3]
PAUSE_T = [1.5, 2.0, 2.5]

# Pick-expressions are created before the steps that use them; "NEXT" is the
# weighted choice of what follows a pull back.
pick_out = variants("THRUST", T, "OUT", OUT_T, [vol(0), var("vk_lvl", "min({vk_lvl}+2, 85)")], "NEXT")
pick_in = variants("THRUST", T, "IN", IN_T, [vol("{vk_lvl}")], pick_out)
T["SW"] = step([vol("{vk_lvl}*0.6")], timer(0.08, go("THRUST", pick_in)))
# flurry: 2-3 quick strokes, then a short rest, then back to a normal stroke
pick_flend = variants("THRUST", T, "FLE", FLEND_T, [vol(0)], "SW")
pick_fl4 = variants("THRUST", T, "FL4", FLON_T, [vol("{vk_lvl}")], pick_flend)
pick_fl3 = variants("THRUST", T, "FL3", FLOFF_T, [vol(0)], "FLX")
pick_fl2 = variants("THRUST", T, "FL2", FLON_T, [vol("{vk_lvl}")], pick_fl3)
pick_fl1 = variants("THRUST", T, "FL1", FLOFF_T, [vol(0)], pick_fl2)
pick_fl = variants("THRUST", T, "FL", FLON_T, [vol("{vk_lvl}")], pick_fl1)
T["FLX"] = step([vol(0)], timer(0.05, go("THRUST", "(FLX4|FLXE)")))      # 2 or 3 strokes
T["FLX4"] = step([], timer(0.05, go("THRUST", pick_fl4)))
T["FLXE"] = step([], timer(0.05, go("THRUST", pick_flend)))
# deep push at 75%, and the reset pause
pick_pushend = variants("THRUST", T, "PSE", PUSHEND_T, [vol(0)], "SW")
pick_push = variants("THRUST", T, "PS", PUSH_T, [vol(75)], pick_pushend)
pick_pause = variants("THRUST", T, "PA", PAUSE_T, [vol(0)], "SW")
# weighted choice after each pull back: normal stroke most, flurry ~1/6,
# deep push ~1/8, pause ~1/10
T["NEXT"] = step([], timer(0.05, go("THRUST", weighted([("SW", 17), ("FLG", 4), ("PSG", 3), ("PAG", 2)]))))
T["FLG"] = step([], timer(0.05, go("THRUST", pick_fl)))
T["PSG"] = step([], timer(0.05, go("THRUST", pick_push)))
T["PAG"] = step([], timer(0.05, go("THRUST", pick_pause)))
T["START"] = step([var("vk_lvl", 55), vol(0)], timer(0.1, go("THRUST", "SW")))
JOBS["THRUST"] = {"steps": T}
JOBS["THRUST_T"] = {"steps": {
    "START": step([], timer("min(max({vk_p1}, 10), 180)", stop("THRUST"), vol(0), stop("THRUST_T"))),
}}

# ---------------------------------------------------------------- T3 reminder
JOBS["REMINDER"] = {"steps": {
    "START": step([vol(40)], timer(0.4, go("REMINDER", "G"))),
    "G": step([vol(0)], timer(0.3, go("REMINDER", "B"))),
    "B": step([vol(40)], timer(0.4, go("REMINDER", "E"))),
    "E": step([vol(0)], timer(0.1, stop("REMINDER"))),
}}

JOBS["Main"] = {"steps": {"START": {"actions": []}}}

PROFILE_JOBS = ["THRUST", "THRUST_T", "REMINDER"]
STOP_ALL = [stop(j) for j in PROFILE_JOBS]


def trigger(action, actions):
    return {"type": "componentState", "action": action, "parsedAction": action,
            "channel": WEBHOOK, "actions": actions}


GLOBAL = [
    trigger("thrust", STOP_ALL + [vol(0), var("vk_p1", "{trigger-p1}"), start("THRUST"), start("THRUST_T")]),
    trigger("reminder", STOP_ALL + [vol(0), start("REMINDER")]),
    trigger("stop", STOP_ALL + [vol(0)]),
]

SCRIPT = {
    "initialActions": [{"job": "Main", "type": "updateJob", "action": "start"}, vol(0),
                       var("vk_p1", 0), var("vk_lvl", 55)],
    "finalActions": STOP_ALL + [vol(0)],
    "globalTriggers": GLOBAL,
    "jobs": JOBS,
    "queues": [],
    "channels": {"webhook-a": {"name": None, "type": "webhook", "outbound": False, "hideWebhookInfo": False},
                 CH: {"name": None, "type": "part-estim"}},
    "controls": [], "controlPresets": [],
    "media": {"audio": {}, "voices": {}, "patterns": {}},
    "customFunctions": "// Profiles are XToys Jobs (JavaScript actions don't run from webhook callbacks).\n",
}

if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "virtual_keyholder_script.json")
    with open(out, "w") as f:
        json.dump(SCRIPT, f, indent=2)
    print("written", out, "jobs:", ", ".join(JOBS), "| triggers:", ", ".join(t["action"] for t in GLOBAL))
