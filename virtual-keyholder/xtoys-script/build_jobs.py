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
# Stroke: 80 ms swell at 60% of the level, then the level for 0.27-0.52 s,
# then the pull back (0) for 0.6-1.3 s. Level rises 55 -> 85 by +2 per stroke.
# Next stroke chosen at random: normal (most), flurry (~1/6), deep push
# (~1/8), pause (~1/10). Duration and fade come from the THRUST_T timer job.
NEXT = weighted([("SW", 17), ("FL", 4), ("PS", 3), ("PA", 2)])
JOBS["THRUST"] = {"steps": {
    "START": step([var("vk_lvl", 55), vol(0)], timer(0.1, go("THRUST", "SW"))),
    "SW": step([vol("{vk_lvl}*0.6")], timer(0.08, go("THRUST", "IN"))),
    "IN": step([vol("{vk_lvl}")], timer("(0.27-0.52)", go("THRUST", "OUT"))),
    "OUT": step([vol(0), var("vk_lvl", "min({vk_lvl}+2, 85)")], timer("(0.6-1.3)", go("THRUST", NEXT))),
    # flurry: 2-3 quicker strokes
    "FL": step([vol("{vk_lvl}")], timer("(0.22-0.32)", go("THRUST", "FL1"))),
    "FL1": step([vol(0)], timer("(0.28-0.42)", go("THRUST", "FL2"))),
    "FL2": step([vol("{vk_lvl}")], timer("(0.22-0.32)", go("THRUST", "FL3"))),
    "FL3": step([vol(0)], timer("(0.28-0.42)", go("THRUST", "(FL4|FLE)"))),
    "FL4": step([vol("{vk_lvl}")], timer("(0.22-0.32)", go("THRUST", "FLE"))),
    "FLE": step([vol(0)], timer("(0.5-0.9)", go("THRUST", "SW"))),
    # deep push at 75%
    "PS": step([vol(75)], timer("(2.5-4)", go("THRUST", "PSE"))),
    "PSE": step([vol(0)], timer("(0.7-1.3)", go("THRUST", "SW"))),
    # reset pause
    "PA": step([vol(0)], timer("(1.5-2.5)", go("THRUST", "SW"))),
}}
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
