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

# ---------------------------------------------------------------- building blocks
def chain(job, steps, prefix, values, dt, nxt):
    """Sequential steps prefix_0..n-1, each setting vol(values[i]) for dt
    seconds, then going to nxt. Returns the first step's name."""
    names = [f"{prefix}_{i}" for i in range(len(values))]
    for i, v in enumerate(values):
        target = names[i + 1] if i + 1 < len(names) else nxt
        steps[names[i]] = step([vol(v)], timer(dt, go(job, target)))
    return names[0]


def ramp_values(a, b, n):
    """n+1 values from a to b (expressions allowed), inclusive."""
    return [f"({a})+(({b})-({a}))*{i}/{n}" if not (isinstance(a, (int, float)) and isinstance(b, (int, float)))
            else round(a + (b - a) * i / n, 2) for i in range(n + 1)]


def end_steps(job, steps, name="END"):
    # Stop the job and its backstop timer (if it has one; stopping a job that
    # isn't running is harmless).
    steps[name] = step([vol(0)], timer(0.05, stop(job + "_T"), stop(job)))
    return name


def backstop(job, seconds_expr, then=None):
    """Timer job JOB_T: after seconds_expr it either sends JOB to a fade step
    (then=step name) or stops it at 0%."""
    acts = [go(job, then)] if then else [stop(job), vol(0)]
    JOBS[job + "_T"] = {"steps": {"START": step([], timer(seconds_expr, *acts, stop(job + "_T")))}}


# ---------------------------------------------------------------- R1 glow
# p1 = average grade. Peak 20-35%, 30 s rise (from vk_from, 0 or the verdict's
# 30%), breathing +/-4% on an 8 s cycle, 20 s fade. Duration 2-6 min.
G = {}
PEAK = "min(max(20+({vk_p1}-85), 20), 35)"
fade_g = chain("GLOW", G, "FADE", ramp_values("{vk_peak}", 0, 20), 1, end_steps("GLOW", G))
breathe = [f"{{vk_peak}}+4*sin(2*pi*{i}/8)" for i in range(8)]
G["B"] = step([], timer(0.05, go("GLOW", "B_0")))
chain("GLOW", G, "B", breathe, 1, "B")             # loops until GLOW_T sends it to FADE
up_g = chain("GLOW", G, "UP", ramp_values("{vk_from}", "{vk_peak}", 30), 1, "B")
G["START"] = step([var("vk_peak", PEAK)], timer(0.05, go("GLOW", up_g)))
JOBS["GLOW"] = {"steps": G}
backstop("GLOW", "60*min(max(2+({vk_p1}-85)*0.27, 2), 6)-20", then=fade_g)

# ---------------------------------------------------------------- R2 bedtime ration
# p1 = minutes (1-15). Waves 6 s up, 6 s down, 3 s rest; peak vk_w starts 25%
# and rises 0.25% per wave (about 1% per minute) to 40%. 30 s fade at the end.
BD = {}
fade_b = chain("BEDTIME", BD, "FADE", ramp_values("min({vk_w}, 20)", 0, 15), 2, end_steps("BEDTIME", BD))
rest_b = "REST"
down_b = chain("BEDTIME", BD, "DN", ramp_values("{vk_w}", 0, 6)[1:], 1, rest_b)
up_b = chain("BEDTIME", BD, "UP", ramp_values(0, "{vk_w}", 6)[1:], 1, down_b)
BD[rest_b] = step([vol(0), var("vk_w", "min({vk_w}+0.25, 40)")], timer(3, go("BEDTIME", up_b)))
BD["START"] = step([var("vk_w", 25), vol(0)], timer(0.05, go("BEDTIME", up_b)))
JOBS["BEDTIME"] = {"steps": BD}
backstop("BEDTIME", "60*min(max({vk_p1}, 1), 15)-30", then=fade_b)

# ---------------------------------------------------------------- R3 edge and deny
# 5 cycles: 45 s ramp from 15% to the peak (45, 47, 49, 51), 10 s hold, abrupt
# stop, 20-40 s silence. 5th cycle (peak 53) stops at 80% of its ramp, then
# 60 s silence. Ramps in 3 s steps.
E = {}
nxt = end_steps("EDGE", E)
E["DENY"] = step([vol(0)], timer(60, go("EDGE", nxt)))
peak5 = 15 + (53 - 15) * 0.8
nxt = chain("EDGE", E, "C5", ramp_values(15, peak5, 12), 3, "DENY")
SIL = [20, 25, 30, 35, 40]
for c, peak in [(4, 51), (3, 49), (2, 47), (1, 45)]:
    pick_sil = variants("EDGE", E, f"S{c}", SIL, [vol(0)], nxt)
    E[f"H{c}"] = step([vol(peak)], timer(10, go("EDGE", pick_sil)))
    nxt = chain("EDGE", E, f"C{c}", ramp_values(15, peak, 15), 3, f"H{c}")
E["START"] = step([], timer(0.05, go("EDGE", nxt)))
JOBS["EDGE"] = {"steps": E}
backstop("EDGE", 600)

# ---------------------------------------------------------------- R4 surprise treat
# 10 s rise to 25%, hold 40-70 s, 10 s fade, then 3 waves at 30%.
TR = {}
nxt = end_steps("TREAT", TR)
for w in (3, 2, 1):
    TR[f"R{w}"] = step([vol(0)], timer(3, go("TREAT", nxt)))
    dn = chain("TREAT", TR, f"W{w}D", ramp_values(30, 0, 6)[1:], 1, f"R{w}")
    nxt = chain("TREAT", TR, f"W{w}U", ramp_values(0, 30, 6)[1:], 1, dn)
dn = chain("TREAT", TR, "GD", ramp_values(25, 0, 5)[1:], 2, nxt)
pick_hold = variants("TREAT", TR, "HOLD", [40, 50, 60, 70], [vol(25)], dn)
up = chain("TREAT", TR, "GU", ramp_values(0, 25, 5)[1:], 2, pick_hold)
TR["START"] = step([], timer(0.05, go("TREAT", up)))
JOBS["TREAT"] = {"steps": TR}
backstop("TREAT", 200)

# ---------------------------------------------------------------- T1 verdict
# 20 s rise 10% -> 30%. Pass: hand over to the glow (p1 = grade), starting from
# 30%. Fail: hard cut, 2 s silence, one 1.5 s burst at 70%.
V = {}
V["PASS"] = step([var("vk_from", 30), start("GLOW"), start("GLOW_T")], timer(0.05, stop("VERDICT_PASS")))
up = chain("VERDICT_PASS", V, "UP", ramp_values(10, 30, 10), 2, "PASS")
V["START"] = step([], timer(0.05, go("VERDICT_PASS", up)))
JOBS["VERDICT_PASS"] = {"steps": V}
VF = {}
nxt = end_steps("VERDICT_FAIL", VF)
VF["BURST"] = step([vol(70)], timer(1.5, go("VERDICT_FAIL", nxt)))
VF["CUT"] = step([vol(0)], timer(2, go("VERDICT_FAIL", "BURST")))
up = chain("VERDICT_FAIL", VF, "UP", ramp_values(10, 30, 10), 2, "CUT")
VF["START"] = step([], timer(0.05, go("VERDICT_FAIL", up)))
JOBS["VERDICT_FAIL"] = {"steps": VF}

# ---------------------------------------------------------------- T2 debt-tax jolt, T3 reminder
J = {}
nxt = end_steps("JOLT", J)
J["HOLD"] = step([vol(65)], timer(1.8, go("JOLT", nxt)))
J["START"] = step([vol(32)], timer(0.2, go("JOLT", "HOLD")))
JOBS["JOLT"] = {"steps": J}

JOBS["REMINDER"] = {"steps": {
    "START": step([vol(40)], timer(0.4, go("REMINDER", "G"))),
    "G": step([vol(0)], timer(0.3, go("REMINDER", "B"))),
    "B": step([vol(40)], timer(0.4, go("REMINDER", "E"))),
    "E": step([vol(0)], timer(0.1, stop("REMINDER"))),
}}

# ---------------------------------------------------------------- A1 ring (session due)
# Classic telephone "brring-brring": each brring is 0.4 s of rattle (50 ms on
# at 45% / 50 ms off), 0.2 s apart, then a 2 s pause; one ring = 3 s.
# p1 = rings (1-10), stopped by RING_T; any other profile or "stop" ends it.
RG = {}
first = chain("RING", RG, "R1", [45, 0] * 4, 0.05, "GAP")
RG["GAP"] = step([vol(0)], timer(0.2, go("RING", "R2_0")))
chain("RING", RG, "R2", [45, 0] * 4, 0.05, "PAUSE")
RG["PAUSE"] = step([vol(0)], timer(2.0, go("RING", first)))
RG["START"] = step([], timer(0.05, go("RING", first)))
JOBS["RING"] = {"steps": RG}
backstop("RING", "3*min(max({vk_p1}, 1), 10)")

# ---------------------------------------------------------------- C1 kit check (count the pulses)
# A signature no other profile uses: a 2 s steady hum at 20%, 1 s silence,
# then N identical pulses (0.5 s at 50%, one every 2.0 s), then 1 s silence
# and the same 2 s hum. p1 = N (3-9). The pulse train always holds 9 pulses;
# CHECK_T cuts it in the gap after pulse N and jumps to the closing hum. The
# cut time (2N+2 s) is a whole number of seconds, 0.5 s after pulse N ends
# and 1.0 s before pulse N+1 would start: XToys appears to round calculated
# timers to whole seconds (a cut at 8.5 s let a 5th pulse through, 6 Dec).
CK = {}
CK["END"] = step([vol(0)], timer(0.05, stop("CHECK_T"), stop("CHECK")))
CK["HUM2"] = step([vol(20)], timer(2.0, go("CHECK", "END")))
CK["CODA"] = step([vol(0)], timer(0.5, go("CHECK", "HUM2")))
for k in range(9):
    CK[f"P{k}"] = step([vol(50)], timer(0.5, go("CHECK", f"G{k}")))
    CK[f"G{k}"] = step([vol(0)], timer(1.5, go("CHECK", f"P{k + 1}" if k < 8 else "CODA")))
CK["SIL"] = step([vol(0)], timer(1.0, go("CHECK", "P0")))
CK["START"] = step([vol(20)], timer(2.0, go("CHECK", "SIL")))
JOBS["CHECK"] = {"steps": CK}
backstop("CHECK", "2+2*min(max({vk_p1}, 3), 9)", then="CODA")

# ---------------------------------------------------------------- V1 voice buzz
# Webhook action "say" (also spoken by the separate "VK voice" script on the
# laptop): soft pulses, 0.3 s at 18% then 0.2 s off (two a second, about
# one per word), so the keyholder's voice is always felt. p1 = whole seconds
# (1-20; xtoys.py sends ceil(words / 2)). A calculated timer that is not a
# whole number of seconds did not fire (2.4 s, 6 Dec), so the cut is always
# whole seconds; the 0.1 s lead-in puts every whole second in a gap.
VB = {}
VB["ON"] = step([vol(18)], timer(0.3, go("VOICE", "OFF")))
VB["OFF"] = step([vol(0)], timer(0.2, go("VOICE", "ON")))
VB["START"] = step([vol(0)], timer(0.1, go("VOICE", "ON")))
JOBS["VOICE"] = {"steps": VB}
backstop("VOICE", "min(max({vk_p1}, 1), 20)")

# ---------------------------------------------------------------- P1 metronome (max 50%)
# p1 = beats per minute (60-140), p3 = minutes (1-35). Pulse 150 ms at 40%.
# Insistent variant: every 4th beat is a 250 ms accent at 50%.
BEAT_GAP = "60/min(max({vk_p1}, 60), 140)-{gap_on}"
M = {"START": step([], timer(0.05, go("METRONOME", "ON"))),
     "ON": step([vol(40)], timer(0.15, go("METRONOME", "OFF"))),
     "OFF": step([vol(0)], timer(BEAT_GAP.replace("{gap_on}", "0.15"), go("METRONOME", "ON")))}
JOBS["METRONOME"] = {"steps": M}
backstop("METRONOME", "60*min(max({vk_p3}, 1), 35)")
MI = {"START": step([], timer(0.05, go("METRONOME_INSISTENT", "ON1")))}
for k in (1, 2, 3):
    MI[f"ON{k}"] = step([vol(40)], timer(0.15, go("METRONOME_INSISTENT", f"OFF{k}")))
    MI[f"OFF{k}"] = step([vol(0)], timer(BEAT_GAP.replace("{gap_on}", "0.15"),
                                          go("METRONOME_INSISTENT", f"ON{k + 1}")))
MI["ON4"] = step([vol(50)], timer(0.25, go("METRONOME_INSISTENT", "OFF4")))
MI["OFF4"] = step([vol(0)], timer(BEAT_GAP.replace("{gap_on}", "0.25"), go("METRONOME_INSISTENT", "ON1")))
JOBS["METRONOME_INSISTENT"] = {"steps": MI}
backstop("METRONOME_INSISTENT", "60*min(max({vk_p3}, 1), 35)")

# ---------------------------------------------------------------- P2 distraction (max 50%)
# p1 = minutes (1-35). Bursts 1-4 s at 30-50%, gaps 6-30 s.
D = {}
gaps = variants("DISTRACTION", D, "GAP", [6, 10, 15, 20, 25, 30], [vol(0)], "PICK")
bursts = []
for lvl in (30, 35, 40, 45, 50):
    for sec in (1, 2, 3, 4):
        name = f"B{lvl}_{sec}"
        D[name] = step([vol(lvl)], timer(sec, go("DISTRACTION", gaps)))
        bursts.append(name)
D["PICK"] = step([vol(0)], timer(0.05, go("DISTRACTION", "(" + "|".join(bursts) + ")")))
D["START"] = step([], timer(0.05, go("DISTRACTION", gaps)))
JOBS["DISTRACTION"] = {"steps": D}
backstop("DISTRACTION", "60*min(max({vk_p1}, 1), 35)")

# ---------------------------------------------------------------- X1 denial
X1 = {}
nxt = end_steps("DENIAL", X1)
X1["BURST"] = step([vol(60)], timer(1, go("DENIAL", nxt)))
X1["CUT"] = step([vol(0)], timer(2, go("DENIAL", "BURST")))
up = chain("DENIAL", X1, "UP", [8, 17, 25], 1, "CUT")
X1["START"] = step([], timer(0.05, go("DENIAL", up)))
JOBS["DENIAL"] = {"steps": X1}

# ---------------------------------------------------------------- X2 irritant
# p1 = seconds (10-90). 250 ms on at 50% / 80-500 ms off; about every 6-10 s a
# 1.5 s buzz at 55% instead of a pulse.
IR = {}
offs = variants("IRRITANT", IR, "OFF", [0.08, 0.15, 0.25, 0.35, 0.5], [vol(0)], "NEXT")
IR["ON"] = step([vol(50)], timer(0.25, go("IRRITANT", offs)))
IR["BUZZ"] = step([vol(55)], timer(1.5, go("IRRITANT", offs)))
IR["NEXT"] = step([], timer(0.05, go("IRRITANT", weighted([("ON", 11), ("BUZZ", 1)]))))   # buzz ~every 6-7 s
IR["START"] = step([], timer(0.05, go("IRRITANT", "ON")))
JOBS["IRRITANT"] = {"steps": IR}
backstop("IRRITANT", "min(max({vk_p1}, 10), 90)")

# ---------------------------------------------------------------- X4 correction
# One 1.5 s burst at 75%. The service sends it up to 3 times, 8 s apart.
C = {}
nxt = end_steps("CORRECTION", C)
C["START"] = step([vol(75)], timer(1.5, go("CORRECTION", nxt)))
JOBS["CORRECTION"] = {"steps": C}

JOBS["Main"] = {"steps": {"START": {"actions": []}}}

PROFILE_JOBS = [j for j in JOBS if j != "Main"]
STOP_ALL = [stop(j) for j in PROFILE_JOBS]


def trigger(action, actions):
    return {"type": "componentState", "action": action, "parsedAction": action,
            "channel": WEBHOOK, "actions": actions}


def play(action, job, params=("p1",), extra=()):
    acts = STOP_ALL + [vol(0)] + [var("vk_" + p, "{trigger-" + p + "}") for p in params] + list(extra)
    acts.append(start(job))
    if job + "_T" in JOBS:
        acts.append(start(job + "_T"))
    return trigger(action, acts)


GLOBAL = [
    play("glow", "GLOW", extra=[var("vk_from", 0)]),
    play("bedtime", "BEDTIME"),
    play("edge", "EDGE", params=()),
    play("treat", "TREAT", params=()),
    play("verdict_pass", "VERDICT_PASS"),
    play("verdict_fail", "VERDICT_FAIL", params=()),
    play("jolt", "JOLT", params=()),
    play("reminder", "REMINDER", params=()),
    play("ring", "RING"),
    play("check", "CHECK"),
    play("say", "VOICE"),
    play("metronome", "METRONOME", params=("p1", "p3")),
    play("metronome_insistent", "METRONOME_INSISTENT", params=("p1", "p3")),
    play("distraction", "DISTRACTION"),
    play("denial", "DENIAL", params=()),
    play("irritant", "IRRITANT"),
    play("thrust", "THRUST"),
    play("correction", "CORRECTION", params=()),
    trigger("stop", STOP_ALL + [vol(0)]),
]

SCRIPT = {
    "initialActions": [{"job": "Main", "type": "updateJob", "action": "start"}, vol(0),
                       var("vk_p1", 0), var("vk_p3", 0), var("vk_lvl", 55), var("vk_from", 0),
                       var("vk_peak", 20), var("vk_w", 25)],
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
