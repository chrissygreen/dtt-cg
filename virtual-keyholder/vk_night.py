#!/usr/bin/env python3
"""The night's director: one process runs the whole evening.

Madame Aleksandra is a constant companion from the first session to bedtime: she
reacts to every graded segment, chatters, hints and predicts (truthfully or
not), teases, ridicules and promises, never repeating a line within a night,
and the lines follow the story's branch (upstairs and the hotel after good
nights, the basement and the wall after bad ones). E-stim runs as sequences
(vk_stim.py) beside the voice: the training palette (50% maximum) while a
session runs, torment or mixed sequences in the breaks, a teasing reward
after a pass. Twists are scheduled, not left to chance: at least TWISTS_MIN
a night, at times the trainee can't predict.

Each session is armed and watched by vk_watch.py (the slot, the heads-up,
the standby, missed and abandoned runs); this process judges the result
privately, records passes, and keeps everything going between them.

    python3 vk_night.py PLAN.json [--dry-run]

PLAN.json:
    {"sessions": [{"at": "20:05", "file": "s1.json", "warn_min": 3},
                  {"at": "21:25", "file": "red.json", "redemption": true}],
     "standby": "standby.json", "bedtime": "22:10", "lockin": true}

"lockin" orders the lock-in photograph at the start. A punishment carried
over in ~/.vk_orders.json ("carry_punish": {"minutes": 5}) is served first.

Nothing is said or played from 22:30 (quiet hours). Session contents are
never printed.
"""
import argparse
import datetime as dt
import json
import os
import random
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import vk_stim
import xtoys

HERE = os.path.dirname(os.path.abspath(__file__))
TZ = ZoneInfo("Europe/London")
QUIET_FROM = dt.time(22, 29, 30)
VOICE_STATE = os.environ.get("VK_VOICE_STATE", os.path.expanduser("~/.vk_voice_state.json"))
TWISTS_MIN, TWISTS_MAX = 4, 6
LINE_GAP_BREAK = (55, 90)      # seconds between lines in a break
LINE_GAP_DURING = (60, 100)    # between chatter lines in a session (reactions come on top)
LIVE = True
CRUEL = False        # plan "cruel": true: the sadistic tier of lines joins in
try:
    ESTIM = json.load(open(os.environ.get("VK_NIGHT_CONFIG", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                              "night.json")))).get("estim", {}).get("enabled", False)
except (OSError, ValueError):
    ESTIM = False
try:
    KIT = set(json.load(open(os.environ.get("VK_NIGHT_CONFIG", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                              "night.json")))).get("kit", []))
except (OSError, ValueError):
    KIT = set()


def now():
    return dt.datetime.now(TZ)


def log(msg):
    print(f"{now():%H:%M:%S} {msg}", flush=True)


def at_today(hhmm):
    h, m = map(int, hhmm.split(":"))
    return now().replace(hour=h, minute=m, second=0, microsecond=0)


def quiet():
    if not LIVE:
        return False                                   # dry runs can be tested at any hour
    try:
        lu = json.load(open(os.environ.get("VK_NIGHT_CONFIG", os.path.join(HERE, "night.json")))).get("late_until")
    except (OSError, ValueError):
        lu = None
    if lu and now().time() < dt.time(*map(int, lu.split(":"))):
        return False                                   # a late session the trainee agreed to
    return now().time() >= QUIET_FROM or now().time() < dt.time(6, 30)


def post(payload, live=None):
    if quiet() and payload.get("action") != "silence":
        return False
    return xtoys.post(payload, LIVE if live is None else live)


def tool(*args, timeout=90):
    """Run another vk_ script; returns (ok, last line of output)."""
    if not LIVE:
        log("DRY " + " ".join(args))
        return True, ""
    try:
        r = subprocess.run([sys.executable, os.path.join(HERE, args[0]), *args[1:]],
                           capture_output=True, text=True, timeout=timeout)
        lines = (r.stdout.strip() or r.stderr.strip()).splitlines()
        return r.returncode == 0, lines[-1] if lines else ""
    except (OSError, subprocess.TimeoutExpired):
        return False, "failed"


# ---------------------------------------------------------------- the voice
def _order_prefix():
    """Spoken before every order so it is never mistaken for narration."""
    try:
        name = json.load(open(os.environ.get("VK_NIGHT_CONFIG", os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "night.json")))).get("name")
    except (OSError, ValueError):
        name = None
    return f"Order, {name}. " if name else "Order. "


ORDER_PREFIX = _order_prefix()


class Voice:
    def __init__(self, branch):
        self.branch = branch
        self.bank = json.load(open(os.path.join(HERE, "companion.json")))["lines"]
        today = now().date().isoformat()
        try:
            st = json.load(open(VOICE_STATE))
        except (OSError, ValueError):
            st = {}
        c = st.get("companion", {})
        self.used = set(c.get("used", [])) if c.get("night") == today else set()
        self.recent = c.get("recent", [])           # across nights: the least recently used go first
        self.last = time.time()
        self.r = random.Random()

    def save(self):
        try:
            st = json.load(open(VOICE_STATE))
        except (OSError, ValueError):
            st = {}
        st["companion"] = {"night": now().date().isoformat(), "used": sorted(self.used),
                           "recent": self.recent[-400:]}
        with open(VOICE_STATE, "w") as f:
            json.dump(st, f)
        os.chmod(VOICE_STATE, 0o600)

    def pick(self, cat):
        pool = self.bank.get(cat, {})
        lines = pool.get("any", []) + pool.get(self.branch, [])
        fresh = [l for l in lines if l not in self.used]
        if not fresh:
            return None                              # never a repeat within a night
        old = [l for l in fresh if l not in self.recent] or fresh
        line = self.r.choice(old)
        self.used.add(line)
        if line in self.recent:
            self.recent.remove(line)
        self.recent.append(line)
        self.save()
        return line

    def say(self, *cats):
        """Speak a line from the first category that still has one."""
        # Narration can be switched off (trainee, 16 Dec: lines that are not
        # orders confuse her); orders still go through text().
        try:
            if json.load(open(os.path.join(HERE, "night.json"))).get("narration") is False:
                return True
        except Exception:
            pass
        for cat in cats:
            line = self.pick(cat)
            if line:
                post({"action": "speak", "text": line})
                log(f"VOICE {cat}")
                self.last = time.time()
                return True
        # companion.json used up tonight: the phrase bank's own shuffle bags
        # (every line before any repeats) keep her talking.
        moment = {"during": "throat_tease", "seg_good": "segment_good", "seg_bad": "segment_weak"}.get(
            cats[0], "between_tease")
        ok, _ = tool("vk_voice.py", moment, "--live")
        log(f"VOICE {moment} (phrase bank)")
        self.last = time.time()
        return ok

    def text(self, text, label):
        # An order, not narration (trainee, 15 Dec: say which is which).
        post({"action": "speak", "text": ORDER_PREFIX + text})
        log(f"VOICE {label}")
        self.last = time.time()


# ---------------------------------------------------------------- the e-stim
class Stim(threading.Thread):
    """Plays sequences from the current palette until told otherwise."""

    def __init__(self):
        super().__init__(daemon=True)
        self.palette, self.rest, self.gen = None, (0, 0), 0
        self.lock = threading.Lock()
        self.r = random.Random()

    def set(self, palette, rest=(0, 0)):
        if not ESTIM:
            palette = None
        with self.lock:
            if palette != self.palette or rest != self.rest:
                self.palette, self.rest = palette, rest
                self.gen += 1
                log(f"STIM {palette or 'off'}")

    def run(self):
        while True:
            with self.lock:
                pal, rest, gen = self.palette, self.rest, self.gen
            if not pal or quiet():
                time.sleep(1)
                continue
            if pal == "torment" and vk_stim.torment_left() < 20:
                pal = "mixed"                          # allowance spent: teasing kinds only
            halt = lambda g=gen: self.gen != g or quiet()
            vk_stim.run(pal, self.r.randint(40, 90), LIVE, self.r, halt=halt, post=post)
            gap = self.r.randint(*rest) if rest[1] else 0
            end = time.time() + gap
            while time.time() < end and self.gen == gen:
                time.sleep(1)


# ---------------------------------------------------------------- one session
def mods():
    try:
        return json.load(open(os.environ.get("VK_STATE", os.path.expanduser("~/.vk_state.json")))).get("mods", {})
    except (OSError, ValueError):
        return {}


def run_session(s, plan, voice, stim, force, events):
    import vk_watch
    vk_watch.COMPANION, vk_watch.FORCE, vk_watch.DRY = True, set(force), not LIVE
    orig_say = vk_watch.say

    def say(msg):
        events.append(msg)
        orig_say(msg)
    vk_watch.say = say

    arm = SimpleNamespace(at=s["at"], warn_min=s.get("warn_min", 3), session=s["file"],
                          standby=plan["standby"], dry_run=not LIVE)
    vk_watch.cmd_arm(arm)
    armed = next((m.split("ARMED at ")[1] for m in reversed(events) if m.startswith("ARMED at")), None)
    if not armed:
        log("arm failed")
        return "failed_arm", []
    wa = SimpleNamespace(armed_at=armed, poll=15, mode=None, window=s.get("window", 30),
                         session=s["file"], standby=plan["standby"], dry_run=not LIVE)
    th = threading.Thread(target=vk_watch.cmd_watch, args=(wa,), daemon=True)
    th.start()

    meta = json.load(open(s["file"] + ".meta.json"))
    marks = {t["order"]: t["threshold"] for t in meta.get("thresholds", [])}
    sealed = mods().get("sealed", False)
    grades, reacted, run_id = [], set(), None
    next_chat = time.time() + random.uniform(*LINE_GAP_DURING)
    voice.say("hint")
    announced = False
    while th.is_alive():
        # A plain spoken start cue once the session is in the slot
        # (trainee, 16 Dec: she was left waiting by the trainer).
        if not announced and run_id is None and any(m.startswith("ARMED at") for m in events):
            voice.text("Your session is loaded. Start it now.", "start cue")
            announced = True
        if run_id is None:
            run_id = next((int(m.split()[2]) for m in events if m.startswith("STARTED run")), None)
            if run_id:
                stim.set("training")
        if run_id and LIVE:
            runs = vk_watch.new_runs(vk_watch.ts(armed)) or []
            cur = next((r for r in runs if r["id"] == run_id), None)
            for seg in sorted((cur or {}).get("TrainerSegment") or [], key=lambda x: x.get("order", 0)):
                o, g = seg.get("order"), seg.get("percentGrade") or 0
                if o in marks and o not in reacted:
                    reacted.add(o)
                    m = marks[o]
                    prev = grades[-1] if grades else None
                    grades.append(g)
                    if sealed:
                        voice.say("during")
                    elif prev is not None and random.random() < 0.35 and abs(g - prev) >= 5:
                        voice.say("seg_better" if g > prev else "seg_worse", "seg_good" if g >= m else "seg_bad")
                    elif g >= m + 8:
                        voice.say("seg_great", "seg_good")
                    else:
                        voice.say("seg_good" if g >= m else ("cruel" if CRUEL and random.random() < 0.4 else "seg_bad"),
                                  "seg_bad" if g < m else "seg_good")
                    next_chat = time.time() + random.uniform(*LINE_GAP_DURING)
        if time.time() >= next_chat:
            voice.say(random.choice(["during", "during", "cruel"]) if CRUEL else "during", "during", "hint") \
                if run_id else voice.say("hint", "tease")
            next_chat = time.time() + random.uniform(*LINE_GAP_DURING)
        time.sleep(5)
    vk_watch.say = orig_say
    stim.set(None)
    end = next((m for m in reversed(events) if m.split()[0] in ("COMPLETE", "MISSED", "ABANDONED")), "MISSED")
    if not end.startswith("COMPLETE"):
        return end.split()[0].lower(), []
    runs = (vk_watch.new_runs(vk_watch.ts(armed)) or []) if LIVE else []
    cur = next((r for r in runs if r["id"] == run_id), None)
    results = [(o, (next((x.get("percentGrade") or 0 for x in (cur or {}).get("TrainerSegment") or []
                          if x.get("order") == o), 0)) >= m) for o, m in marks.items()]
    return ("passed" if results and all(ok for _, ok in results) else "failed"), results


def after(result, s, voice, stim):
    """Verdict, reward or punishment once a session is over."""
    red = s.get("redemption")
    sealed = mods().get("sealed", False)
    if result == "passed":
        tool("vk_rules.py", "passed")
        if sealed:
            tool("vk_voice.py", "sealed", "--live")
        else:
            tool("vk_voice.py", "redemption_passed" if red else "session_passed", "--live")
        stim.set("tease")
        time.sleep(random.randint(60, 120) if LIVE else 0)
    elif result == "failed":
        if not sealed:
            tool("vk_voice.py", "redemption_failed" if red else "session_ended_failures", "--live")
        tool("vk_orders.py", "tally", "--speak")
        stim.set("torment")
        time.sleep(random.randint(60, 90) if LIVE else 0)
    else:
        tool("vk_voice.py", "session_missed" if result == "missed" else "session_abandoned", "--live")
        stim.set("torment")
        time.sleep(90 if LIVE else 0)


# ---------------------------------------------------------------- breaks and twists
BREAK_TWISTS = ["spot", "spot", "drill", "clamps_now"]
# Specific shots, no code word needed: what they show can't be faked in advance.
SHOTS = [
    "From the side in the mirror: kneeling upright at the trainer, back straight, knees apart, hands clasped behind you.",
    "From behind and below: your boot heels and soles, kneeling, stocking seams running up out of the frame.",
    "The trainer's mount from close up, still wet, your gloved hand gripping its base.",
    "From above: your stocking tops and all four front suspender clips, every one fastened.",
    "Your corset lacing from behind in the mirror, the dark window behind you.",
    "Kneeling, from above: both gloved hands palms up on your thighs, fingers spread.",
    "The prefect's tally sheet pressed flat against your corset, marks readable.",
    "From above: both nipples, close up. If the clamps are on, the clamps and their chain fill the frame.",
]
r_wrist = random.Random()
HEADSUP_TWISTS = ["clamps", "hands", "bet", "window"]


def schedule_twists(plan, r):
    """Choose this night's twists: one forced at some session heads-ups, one or
    two in each break. Returns {(kind, i): [twist, ...]}."""
    lo, hi = plan.get("twists_n", [TWISTS_MIN, TWISTS_MAX])
    n = r.randint(lo, hi)
    slots = [("headsup", i) for i in range(len(plan["sessions"])) if plan["sessions"][i].get("warn_min", 3) > 0]
    slots += [("break", i) for i in range(1, len(plan["sessions"]) + 1)] * 2
    r.shuffle(slots)
    opts_b = BREAK_TWISTS + ["window"] + (["wrist"] if "wrist_tie" in KIT else []) + (["seal_check"] if plan.get("seal") else [])
    chosen, count = {}, 0
    for kind, i in slots:
        if count >= n:
            break
        if kind == "headsup" and (kind, i) in chosen:
            continue
        opts = HEADSUP_TWISTS if kind == "headsup" else opts_b
        if kind == "break" and plan.get("shots"):
            opts = opts + ["spot"] * 4                     # a photo-heavy night
        if kind == "headsup" and i == 0:
            opts = [o for o in opts if o != "hands"]     # never tied right after the lock-in photo
        taken = [v for vs in chosen.values() for v in vs]
        free = [o for o in opts if taken.count(o) < ((6 if plan.get("shots") else 2) if o == "spot" else 1)] or opts
        chosen.setdefault((kind, i), []).append(r.choice(free))
        count += 1
    return chosen


def twist(name, plan, voice):
    log(f"TWIST {name}")
    if name == "spot" and plan.get("shots"):
        voice.say("hint", "tease")
        ok, line = tool("vk_orders.py", "order", "shot", "--minutes", "3", "--speak", "--text",
                        random.choice(SHOTS) + " No flash, room lights off.")
    elif name == "spot":
        ok, line = tool("vk_orders.py", "request", "spot", "--speak")
    elif name == "drill":
        voice.text("Madame Aleksandra holds up a finger. One stroke on the trainer. Now. Two minutes.", "drill")
        ok, line = tool("vk_watch.py", "drill", "--seconds", "120", "--session", plan["standby"],
                        "--standby", plan["standby"], timeout=200)
    elif name == "wrist":
        # Break version. Tied training is the 'hands' heads-up twist (trainee's
        # informed choice, 9 Dec). Quick-release knot, scissors in reach.
        voice.text("Madame Aleksandra hands you the tie. Wrists behind your back, quick-release knot, "
                   "scissors where your fingers can find them. Kneel and face the wall. No phone, no photos, "
                   "just you and the count.", "wrist tie on")
        time.sleep(r_wrist.randint(360, 600) if LIVE else 0)
        voice.text("Untie your wrists. Rub them. Stand, heels together.", "wrist tie off")
        ok, line = True, ""
    elif name == "window":
        # Exposure in feeling only: lights off first, so the nets hide the room.
        voice.text("Every light in the room off. Then open the curtains. The nets stay closed. "
                   "Kneel two steps back from the window, hands behind you, and think about the street "
                   "that cannot see you. Yet.", "window on")
        time.sleep(r_wrist.randint(240, 420) if LIVE else 0)
        voice.text("Close the curtains. Then the lights. In that order, girl.", "window off")
        ok, line = True, ""
    elif name == "seal_check":
        voice.say("seal")
        ok, line = tool("vk_orders.py", "order", "seal check", "--minutes", "4", "--text",
                        "The sealed envelope, unopened, flap and signature in shot, beside {word} on paper.")
    elif name == "clamps_now":
        ok, line = tool("vk_orders.py", "clamps", "on", "--minutes", "8", "--proof", "--speak")
    else:
        ok, line = False, "unknown"
    log(f"TWIST {name}: {'ok' if ok else 'not done'} {line[:60]}")


def break_until(until, voice, stim, last, events=()):
    """Lines every minute or so, and stim sequences, until `until`. events is
    a list of (time, fn): twists, run one at a time."""
    stim.set("tease" if last == "passed" else "torment" if last in ("failed", "missed", "abandoned")
             else "mixed", rest=(10, 30))
    if last == "passed":
        cats = ["tease", "promise", "hint", "scene", "tease", "ridicule"]
    elif last in ("failed", "missed", "abandoned"):
        cats = ["ridicule", "tease", "hint", "ridicule", "scene", "promise"]
    else:
        cats = ["scene", "tease", "hint", "promise", "ridicule"]
    if CRUEL:
        cats += ["cruel", "cruel", "cruel"]
    nxt = time.time()
    pending = sorted(events, key=lambda e: e[0])
    while now() < until and not quiet():
        if pending and now() >= pending[0][0]:
            pending.pop(0)[1]()
            nxt = time.time() + random.uniform(*LINE_GAP_BREAK)
        if time.time() >= nxt:
            c = random.choice(cats)
            voice.say(c, "tease", "scene", "hint")
            nxt = time.time() + random.uniform(*LINE_GAP_BREAK)
        time.sleep(2 if LIVE else 0.01)
        if not LIVE:
            break
    stim.set(None)


def spread(names, until, plan, voice, r):
    """Times for a break's twists: random, at least 8 minutes apart, the last
    finished well before `until`."""
    gap = (until - now()).total_seconds()
    if not names or gap < 300:
        return []
    k = len(names)
    slot = gap / (k + 1)
    out = []
    for j, name in enumerate(names):
        at = now() + dt.timedelta(seconds=slot * (j + 0.6) + r.uniform(0, slot * 0.6))
        out.append((at, lambda t=name: twist(t, plan, voice)))
    return out


def take_walk(walk, voice, stim):
    """The walk: covered, flat shoes, no e-stim, nothing said while out."""
    stim.set(None)
    args = ["vk_orders.py", "walk", "--minutes", str(walk.get("minutes", 30)), "--speak"]
    if walk.get("shop"):
        args.append("--shop")
    ok, line = tool(*args)
    log(f"WALK {'ordered' if ok else 'refused: ' + line}")
    if not ok:
        return
    back = now() + dt.timedelta(minutes=walk.get("minutes", 30) + 12)
    while now() < back:
        time.sleep(10 if LIVE else 0)
        if not LIVE:
            break
    voice.text("Back inside. Coat off. Boots on. Madame Aleksandra is waiting, and she has counted the minutes.", "walk back")


# ---------------------------------------------------------------- the night
def grade(results):
    if not results:
        return "mixed"
    p = sum(1 for x in results if x == "passed")
    return "good" if p == len(results) else "bad" if p * 2 < len(results) else "mixed"


def main():
    global LIVE, CRUEL
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--resume", action="store_true",
                    help="restart after a crash: no seal, lock-in or carried punishment again; "
                         "sessions whose start window has passed are dropped")
    a = ap.parse_args()
    LIVE = not a.dry_run
    plan = json.load(open(a.plan))
    if a.resume:
        plan.update(seal=False, lockin=False, _resume=True)
        keep = [x for x in plan["sessions"]
                if at_today(x["at"]) + dt.timedelta(minutes=x.get("window", 10)) > now()]
        shift = len(plan["sessions"]) - len(keep)
        plan["twists"] = {f"{k.split()[0]} {int(k.split()[1]) - shift}": v
                          for k, v in plan.get("twists", {}).items() if int(k.split()[1]) - shift >= 0}
        plan["sessions"] = keep
    CRUEL = bool(plan.get("cruel"))
    r = random.Random()
    sys.path.insert(0, HERE)
    import vk_orders
    voice = Voice(vk_orders.branch())
    stim = Stim()
    stim.start()
    twists = schedule_twists(plan, r)
    for k, v in plan.get("twists", {}).items():      # e.g. {"headsup 0": "clamps", "break 1": "wrist"}
        kind, i = k.split()
        twists[(kind, int(i))] = v if isinstance(v, list) else [v]
    log(f"night: {len(plan['sessions'])} sessions, {len(twists)} twists, branch {voice.branch}")
    if plan.get("seal"):
        ok, line = tool("vk_orders.py", "order", "seal", "--minutes", "6", "--speak", "--text",
                        "No Lockbox tonight, so Madame Aleksandra keeps the keys another way. Every key to the cage and the "
                        "corset goes into an envelope. Seal it. Write {word} across the flap, over the seal. "
                        "Photograph the sealed envelope, word and flap in shot.")
        log(f"SEAL ordered: {line[:40]}")
        time.sleep(400 if LIVE else 0)
    if plan.get("lockin"):
        tool("vk_orders.py", "request", "lockin", "--speak")
    try:
        carried = json.load(open(os.environ.get("VK_ORDERS", os.path.expanduser("~/.vk_orders.json")))).get("carry_punish")
    except (OSError, ValueError):
        carried = None
    if carried and not quiet() and not plan.get("_resume"):
        time.sleep(30 if LIVE else 0)
        voice.text("Before anything else: the prefect has last night's punishment still in her book. Stand still.",
                   "carried punishment")
        stim.set(None)
        vk_stim.run("torment", int(carried.get("minutes", 5) * 60) - 30, LIVE, r, end_on="thrust", post=post)
        tool("vk_orders.py", "clear-carry")
    last, results = None, []
    for i, s in enumerate(plan["sessions"]):
        warn = s.get("warn_min", 3)
        start = at_today(s["at"]) - dt.timedelta(minutes=warn + 0.5)
        walk = plan.get("walk")
        if walk and walk.get("before") == i:
            take_walk(walk, voice, stim)
        if now() < start:
            break_until(start, voice, stim, last, spread(twists.get(("break", i), []) if i else [], start, plan, voice, r))
        force = twists.get(("headsup", i), [])
        last, _ = run_session(s, plan, voice, stim, force, [])
        log(f"RESULT session {i + 1}: {last}")
        results.append(last)
        after(last, s, voice, stim)
    bedtime = at_today(plan.get("bedtime", "22:10"))
    if now() < bedtime:
        break_until(bedtime, voice, stim, last,
                    spread(twists.get(("break", len(plan["sessions"])), []), bedtime, plan, voice, r))
    g = grade(results)
    log(f"NIGHT {g}")
    stim.set("tease" if g == "good" else None)
    if plan.get("seal"):
        voice.say("seal")
        tool("vk_orders.py", "order", "seal at bedtime", "--minutes", "5", "--speak", "--text",
             "Last inspection. The envelope, still sealed, the flap and tonight's first word unbroken, beside {word} on paper.")
        time.sleep(300 if LIVE else 0)
    tool("vk_orders.py", "story", g, "--speak")
    time.sleep(120 if LIVE and g == "good" else 0)
    stim.set(None)
    time.sleep(3 if LIVE else 0)
    post({"action": "silence"})
    log("done")


if __name__ == "__main__":
    main()
