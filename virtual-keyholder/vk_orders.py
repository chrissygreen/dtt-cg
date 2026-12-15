"""Virtual keyholder orders and evidence (SPEC.md §11f).

Every order needs evidence: a photo checked by the keyholder, a trainer
result, a pulse count or a timed reply in chat. Nothing is taken on trust.
Orders (dress, poses, photos, replies) are given only during the session
window, 20:00-22:30. Everything outside it, the morning after included, is
read only: messages that ask for no action. Photos never show the face.
"Not safe" always cancels an order for free.

State is kept in ~/.vk_orders.json (VK_ORDERS to override, 0600).

    python3 vk_orders.py plan-night [--date YYYY-MM-DD]   # inspection times, skirt changes
    python3 vk_orders.py request lockin|spot|late [--speak]
        A photo order: code word, where it is written, pose, view, and
        sometimes fingers, an object, a screen or a timed hold. Prints the
        order and its id; --speak also says it on "VK voice" (evening only).
    python3 vk_orders.py hold ID [--speak]    # after 5 min: the second word of a timed hold
    python3 vk_orders.py result ID passed|failed|missed|not-safe
    python3 vk_orders.py ack add --kind KIND --deadline ISO   # an order answered in chat
    python3 vk_orders.py ack ID done|missed|not-safe
    python3 vk_orders.py due                  # open orders past their deadline
    python3 vk_orders.py debt [--apply]       # debt from orders not yet added to the plan
    python3 vk_orders.py week --start YYYY-MM-DD --days N --nights D1,D2 --last good|mixed|bad
        Academy narrative (JSON, read only) for the trainee's private
        calendar: one serial chapter a day plus 1-2 interludes.
    python3 vk_orders.py story good|mixed|bad [--speak]   # a bedtime story (before 22:30)
    python3 vk_orders.py clamps on [--minutes N] [--proof] [--speak]
        Nipple clamps on (night.json "kit": ["clamps"]: two strong clamps,
        no strings), within the caps: at most 10 minutes on, 15 off
        between, 3 times a night, off by 22:25. Starts its own timer that
        orders them off. --proof adds a photo order (both clamps in shot,
        neck to waist, face out).
    python3 vk_orders.py clamps off [--speak]  # order them off now (never penalised)
    python3 vk_orders.py clamps allowed        # exit 0 if they may go on now
    python3 vk_orders.py feet off [--speak]    # heels off for the next session, photo proof;
        at random the trainer may be lowered, or stays at heel height
        (tiptoes, for 6-12 minutes, then flat feet are allowed)
    python3 vk_orders.py feet on [--speak]     # heels back on after the session
    python3 vk_orders.py tally [--speak]       # a failed attempt: one more mark on the tally
        sheet; every later photo must show the sheet with the right count
    python3 vk_orders.py walk [--minutes N]    # a covered walk outside (night.json "walk": true)
    python3 vk_orders.py walk-check PINGS.json # movement from MacroDroid's location pings
    python3 vk_orders.py add-debt MIN WHY      # debt from other evidence (a missed drill)
    python3 vk_orders.py bet open [--speak]    # skirt bet on the next session
    python3 vk_orders.py bet passed|failed [--speak]   # settle it from the trainer grade
    python3 vk_orders.py bet choose on|off     # after a pass: the trainee's choice
"""

import argparse
import datetime as dt
import json
import os
import random
import re
import secrets
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.environ.get("VK_ORDERS", os.path.expanduser("~/.vk_orders.json"))
NIGHT = os.environ.get("VK_NIGHT_CONFIG", os.path.join(HERE, "night.json"))
BANK = json.load(open(os.path.join(HERE, "phrases.json")))["moments"]
STORIES = json.load(open(os.path.join(HERE, "stories.json")))
TZ = ZoneInfo("Europe/London")

DEADLINE_MIN = {"lockin": 5, "spot": 10, "late": 10}
DEBT_MIN = {"photo": 30, "ack": 15}
def window_start():
    """Start of tonight's session window (night.json "window_start", default 20:00)."""
    try:
        hh, mm = json.load(open(NIGHT)).get("window_start", "20:00").split(":")
        return dt.time(int(hh), int(mm))
    except (OSError, ValueError):
        return dt.time(20, 0)


def late_until():
    """A late session agreed by the trainee (night.json "late_until": "07:00"):
    orders and voice run past midnight until then."""
    try:
        v = json.load(open(NIGHT)).get("late_until")
        return dt.time(*map(int, v.split(":"))) if v else None
    except (OSError, ValueError):
        return None


def in_window(t, end=dt.time(22, 30)):
    lu = late_until()
    return window_start() <= t < end or (lu is not None and t < lu)


CLAMPS = {"max_on_min": 10, "rest_min": 15, "max_per_night": 3, "off_by": dt.time(22, 25)}
P_TIPTOE = 0.5      # heels-off session: trainer left high (tiptoes) rather than lowered
QUIET = (dt.time(22, 30), dt.time(6, 30))     # nothing sent in between

CODE_WORDS = ["velvet", "scarlet", "marble", "harbour", "ribbon", "lantern", "orchid", "cobalt",
              "saffron", "willow", "ember", "quartz", "juniper", "falcon", "linen", "copper",
              "meadow", "pearl", "thistle", "onyx", "satin", "garnet", "heron", "amber", "violet",
              "cinder", "lagoon", "sable", "tulip", "pewter", "raven", "silk", "clover", "ivory",
              "plum", "comet", "fennel", "glacier", "mulberry", "shingle"]

# (text, items it needs from night.json "outfit"). Never the face and never
# framed on the cage: outfit, pose and proof only. "covered" means a skirt or
# panties is on; without one, front views stop at the waist or start at the
# stocking tops. The phone takes one hand, so an order uses at most one more.
PLACES = [("written on a sheet of paper in your gloved hand", {"gloves", "hand"}),
          ("written on paper in your hand", {"hand"}),
          ("written on your thigh just above the stocking top", {"stockings", "covered"}),
          ("on paper tucked into your stocking top", {"stockings"}),
          ("on paper tucked into the top of your corset", {"corset"}),
          ("on paper on the floor in front of you", set()),
          ("on paper tucked into your boot", {"boots"})]
VIEWS_STAND = [("in the mirror, neck down to your heels", {"covered"}),
               ("from behind in the mirror, seams straight", {"stockings"}),
               ("your back in the mirror, corset lacing in shot", {"corset"}),
               ("close up of your feet and heels, word in shot", set()),
               ("from the side in the mirror, neck down, posture straight", {"covered"}),
               ("waist down, suspender clasps in shot", {"suspenders", "covered"}),
               ("from your stocking tops down to your heels", {"stockings"}),
               ("neck to waist, corset in shot", {"corset"}),
               ("from behind in the mirror, neck down to your heels", set())]
VIEWS_KNEEL = [("in the mirror, neck down", {"covered"}),
               ("from above, looking down at your lap and knees", {"covered"}),
               ("from the side in the mirror, neck down, back straight", {"covered"}),
               ("neck to waist", set()),
               ("from behind in the mirror, heels tucked under you", set()),
               ("from above, looking down at your knees and stocking tops", {"stockings"})]
# (pose, uses the free hand)
POSES_STAND = [("standing, free hand behind your back", True),
               ("standing against the wall, heels together", False),
               ("standing, one foot on a chair", False),
               ("standing, free hand on your head", True),
               ("standing, knees together, free hand at your side", True)]
POSES_KNEEL = [("kneeling, free hand on your thigh", True),
               ("kneeling, knees apart, free hand behind your back", True),
               ("kneeling, sitting back on your heels", False),
               ("kneeling upright, free hand behind your neck", True),
               ("kneeling upright, knees together", False)]
OBJECTS = ["with something red in the shot", "holding a spoon", "with the TV remote in the shot",
           "with a book in the shot", "with a mug in the shot", "with something blue in the shot",
           "holding a hairbrush", "with a clock showing the time in the shot"]
SCREENS = ["with the trainer's screen in the shot", "with the Lockbox display in the shot"]


def now():
    return dt.datetime.now(TZ)


def quiet(t):
    return t.time() >= QUIET[0] or t.time() < QUIET[1]


def load():
    try:
        with open(STATE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"seq": 0, "open": {}, "log": [], "debt": [], "night": {}, "serial": 0, "words": []}


def save(s):
    with open(STATE, "w") as f:
        json.dump(s, f, indent=1)
    os.chmod(STATE, 0o600)


def outfit():
    try:
        return set(json.load(open(NIGHT)).get("outfit", []))
    except (OSError, ValueError):
        return set()


def footwear(items):
    return "boots" if "boots" in items else "heels"


def pick(r, options, items):
    return r.choice([t for t, need in options if need <= items])


def branch(s=None):
    hist = (s or load()).get("serial_hist", [])
    return hist[-1]["branch"] if hist else "bad"


RULES = os.environ.get("VK_STATE", os.path.expanduser("~/.vk_state.json"))


def mods():
    try:
        return json.load(open(RULES)).get("tonight", {}).get("mods", {})
    except (OSError, ValueError):
        return {}


def line(r, moment, **v):
    """A line in Madame Aleksandra's voice: shared, Academy and branch lines."""
    sec = BANK[moment]
    pool = sec.get("any", []) + sec.get("academy", []) + sec.get("academy_" + branch(), [])
    return r.choice(pool).format(**v)


def new_word(r, s):
    word = r.choice([w for w in CODE_WORDS if w not in s.get("words", [])[-15:]])
    s.setdefault("words", []).append(word)
    s["words"] = s["words"][-30:]
    return word


def _order_prefix():
    """Spoken before every order so it is never mistaken for narration."""
    try:
        name = json.load(open(os.environ.get("VK_NIGHT_CONFIG", os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "night.json")))).get("name")
    except (OSError, ValueError):
        name = None
    return f"Order, {name}. " if name else "Order. "


ORDER_PREFIX = _order_prefix()


def speak(text):
    text = ORDER_PREFIX + text       # orders are marked; narration is not (15 Dec)
    subprocess.run([sys.executable, os.path.join(HERE, "vk_events.py"), "speak", "--text", text, "--live"],
                   capture_output=True, text=True, timeout=60)


def cmd_plan_night(a, s):
    """Inspection times and skirt changes for one night (secret from the trainee)."""
    r = random.Random(secrets.randbits(32))
    day = dt.date.fromisoformat(a.date) if a.date else now().date()
    at = lambda d, h, m: dt.datetime.combine(d, dt.time(h, m), TZ).isoformat()
    slots = [{"kind": "lockin", "at": at(day, 20, 0)}]
    spots = sorted(r.sample(range(35, 116, 5), k=r.randint(1, 2)))   # 20:35-21:55
    if len(spots) == 2 and spots[1] - spots[0] < 25:
        spots = spots[:1]
    for mins in spots:
        slots.append({"kind": "spot", "at": at(day, 20 + mins // 60, mins % 60)})
    if r.random() < 0.5:
        slots.append({"kind": "late", "at": at(day, 22, r.randint(5, 20))})
    slots.sort(key=lambda x: x["at"])
    changes = r.sample(range(1, len(slots)), k=min(len(slots) - 1, r.randint(1, 3)))
    for i in changes:
        slots[i]["skirt_change"] = True
    s["night"] = {"date": day.isoformat(), "skirt": r.random() < 0.5, "footwear_on": True, "slots": slots}
    print(f"night {day}: starts {'with' if s['night']['skirt'] else 'without'} the skirt")
    for x in slots:
        print(x["at"][11:16], x["kind"], "+ skirt change" if x.get("skirt_change") else "")


def build(r, s, kind, items):
    n = s.setdefault("night", {})
    parts, outfit_now = [], set(items)
    slot = next((x for x in n.get("slots", []) if x["kind"] == kind and not x.get("used")), None)
    if slot:
        slot["used"] = True
    if kind == "lockin":
        md = mods()
        if md.get("tally_start") and not n.get("tally"):
            n["tally"] = md["tally_start"]
            parts.append(f"The prefect's chalkboard starts tonight with {n['tally']} mark already on it:"
                         " a sheet by the mirror, in every photograph.")
        if md.get("privilege_choice") and not n.get("skirt_locked"):
            n["skirt_locked"] = True
            n["bet"] = "passed"                 # reuse: bet choose on|off records it
            parts.append(line(r, "privilege_choice") + " Then the photo, dressed as you chose.")
        else:
            parts.append("Skirt on for lock-in." if n.get("skirt") else "No skirt at lock-in.")
    elif slot and slot.get("skirt_change") and not n.get("skirt_locked"):
        n["skirt"] = not n.get("skirt", False)
        parts.append(line(r, "skirt_on_order" if n["skirt"] else "skirt_off_order"))
    if n.get("skirt"):
        outfit_now.add("skirt")
    if n.get("skirt") or "panties" in items:
        outfit_now.add("covered")
    shoes = footwear(items)
    have = set(outfit_now) | {"hand"}
    if r.random() < 0.5:
        poses, views = POSES_KNEEL, VIEWS_KNEEL
        if r.random() < 0.5:
            parts.append(f"Take your {shoes} off and kneel in your stockings.")
            n["footwear_on"] = False
        elif not n.get("footwear_on", True):
            parts.append(f"{shoes.capitalize()} back on first.")
            n["footwear_on"] = True
    else:
        poses, views = POSES_STAND, VIEWS_STAND
        if not n.get("footwear_on", True):
            parts.append(f"{shoes.capitalize()} back on. You never stand without them.")
            n["footwear_on"] = True
    if not n.get("footwear_on", True):
        have.discard("boots")
    view = pick(r, views, outfit_now)
    word = new_word(r, s)
    place = pick(r, PLACES, have)
    hand_free = "in your" not in place or "hand" not in place
    pose = r.choice([p for p, uses in poses if hand_free or not uses])
    hand_free = hand_free and not any(p == pose and uses for p, uses in poses)
    parts.append(f"Photo within {DEADLINE_MIN[kind]} minutes. Code word: {word}, {place}.")
    parts.append(f"Pose: {pose}. View: {view}.")
    extra = {}
    if hand_free and r.random() < 0.5:
        hand_free = False
        extra["fingers"] = r.randint(1, 5)
        parts.append(f"Hold up {extra['fingers']} finger{'s' if extra['fingers'] > 1 else ''} with your free hand.")
    if r.random() < 0.3:
        parts.append(r.choice([o for o in OBJECTS if hand_free or not o.startswith("holding")])
                     .capitalize() + ".")
    if r.random() < 0.25:
        parts.append(r.choice(SCREENS).capitalize() + ".")
    if n.get("tally"):
        parts.append(f"The tally sheet in the shot, {n['tally']} mark{'s' if n['tally'] > 1 else ''} on it.")
    parts.append("Face out of the shot.")
    if kind == "spot" and r.random() < 0.25:
        extra["hold_word"] = new_word(r, s)
        parts.append("Then hold that pose. In five minutes I'll give you a second word for a second photo.")
    expect = {"word": word, "place": place, "pose": pose, "view": view,
              "skirt": bool(n.get("skirt")), "footwear_on": n.get("footwear_on", True),
              "tally": n.get("tally", 0), **extra}
    return " ".join(parts), expect


def cmd_request(a, s):
    t = now()
    if not in_window(t.time()):
        sys.exit("outside the session window: no orders")
    r = random.Random(secrets.randbits(32))
    text, expect = build(r, s, a.kind, outfit())
    s["seq"] = s.get("seq", 0) + 1
    oid = f"p{s['seq']}"
    deadline = t + dt.timedelta(minutes=DEADLINE_MIN[a.kind])
    call = line(r, "inspection_call")
    s.setdefault("open", {})[oid] = {"type": "photo", "kind": a.kind, "sent": t.isoformat(),
                                     "deadline": deadline.isoformat(), "expect": expect}
    full = f"{call} {text}"
    print(f"{oid} deadline {deadline:%H:%M}")
    print(full)
    if a.speak:
        speak(full)


def cmd_hold(a, s):
    o = s["open"].get(a.id) or sys.exit("no such order")
    word = o["expect"].get("hold_word") or sys.exit("not a timed hold")
    time.sleep(a.wait)
    text = random.choice(BANK["hold_second"]["any"]).format(word=word)
    o["hold_sent"] = now().isoformat()
    print(text)
    if a.speak:
        speak(text)


def add_debt(s, minutes, why):
    s.setdefault("debt", []).append({"at": now().isoformat(), "min": minutes, "why": why, "applied": False})


def close(s, oid, result, debt):
    o = s["open"].pop(oid, None) or sys.exit("no such open order")
    if result in ("failed", "missed"):
        add_debt(s, debt, f"{o.get('kind', o['type'])} {result}")
    o.update(result=result, closed=now().isoformat())
    s.setdefault("log", []).append({"id": oid, **o})
    moment = {"photo": {"passed": "inspection_passed", "failed": "inspection_failed",
                        "missed": "inspection_missed"}}.get(o["type"], {}).get(result)
    print(f"{oid} {result}" + (f": +{debt} min debt" if result in ("failed", "missed") else ""))
    if result == "not-safe":
        moment = "not_safe_ack"
    if moment:
        print(f"voice: vk_voice.py {moment}")


def cmd_result(a, s):
    close(s, a.id, a.result, DEBT_MIN["photo"])


def cmd_ack(a, s):
    if a.action == "add":
        s["seq"] = s.get("seq", 0) + 1
        oid = f"a{s['seq']}"
        s.setdefault("open", {})[oid] = {"type": "ack", "kind": a.kind, "sent": now().isoformat(),
                                         "deadline": a.deadline}
        print(oid)
    else:
        close(s, a.action, {"done": "passed"}.get(a.result, a.result), DEBT_MIN["ack"])


def cmd_due(a, s):
    t = now()
    late = [(k, o) for k, o in s.get("open", {}).items() if dt.datetime.fromisoformat(o["deadline"]) < t]
    for k, o in late:
        print(k, o["type"], o["kind"], "deadline", o["deadline"][11:16])
    if not late:
        print("nothing overdue")


def cmd_debt(a, s):
    new = [d for d in s.get("debt", []) if not d["applied"]]
    print(f"{sum(d['min'] for d in new)} min of order debt not yet in the plan ({len(new)} items)")
    if a.apply:
        for d in new:
            d["applied"] = True


def serial_chapter(s, grade):
    chs = STORIES["serial"]["chapters"]
    i = s.get("serial", 0) % len(chs)
    s["serial"] = i + 1
    b = "good" if grade == "good" else "bad"
    s.setdefault("serial_hist", []).append({"chapter": i + 1, "branch": b, "date": now().date().isoformat()})
    s["serial_hist"] = s["serial_hist"][-30:]
    return chs[i][b]


def interlude(s, r, context, b):
    """A scene from the Academy, without repeats until the set is used up."""
    pool = STORIES["interludes"][context][b]
    key = f"{context}/{b}"
    used = s.setdefault("interludes_used", {}).get(key, [])
    left = [k for k in range(len(pool)) if k not in used]
    if not left:                                   # all told: start again
        used, left = [], list(range(len(pool)))
    k = r.choice(left)
    s["interludes_used"][key] = used + [k]
    return pool[k]


def cmd_week(a, s):
    """Read-only Academy narrative for the trainee's private calendar: one
    serial chapter a day plus 1-2 interludes (before a night, the morning
    after, or a quiet day), in the branch set by the latest night."""
    r = random.Random(secrets.randbits(32))
    nights = {dt.date.fromisoformat(x) for x in a.nights.split(",") if x}
    start = dt.date.fromisoformat(a.start)
    b = {"good": "good", "bad": "bad"}.get(a.last) or r.choice(["good", "bad"])
    out = []
    for i in range(a.days):
        day = start + dt.timedelta(days=i)
        first = dt.time(8, 0)
        if day == now().date():                     # today: from 20 minutes from now
            first = max(first, (now() + dt.timedelta(minutes=20)).time().replace(second=0, microsecond=0))
        last = dt.time(19, 30) if day in nights else dt.time(22, 0)
        if first >= last:
            continue
        after = (day - dt.timedelta(days=1)) in nights
        context = "after" if after else "before" if day in nights or (day + dt.timedelta(days=1)) in nights else "quiet"
        kinds = ["serial"] + [context] * r.randint(1, 2)
        if after and day in nights:
            kinds[-1] = "before"                     # the morning after and the night ahead
        span = (dt.datetime.combine(day, last) - dt.datetime.combine(day, first)).seconds // 60
        times = sorted(r.sample(range(span), k=min(span, len(kinds))))
        times = [dt.datetime.combine(day, first, TZ) + dt.timedelta(minutes=m) for m in times]
        order = [k for k in kinds if k == "after"] + [k for k in kinds if k not in ("after", "before")] \
            + [k for k in kinds if k == "before"]    # after-scenes first, before-scenes last
        for t, k in zip(times, order):
            text = serial_chapter(s, a.last) if k == "serial" else interlude(s, r, k, b)
            label = "a chapter" if k == "serial" else "from the Academy"
            out.append({"at": t.isoformat(), "kind": k, "title": f"Keyholder: {label}", "text": text})
    out.sort(key=lambda x: x["at"])
    print(json.dumps(out, indent=1, ensure_ascii=False))


def cmd_story(a, s):
    t = now()
    if a.speak and quiet(t):
        sys.exit("after 22:30: no story")
    st = s.setdefault("stories", {})
    pool = STORIES["bedtime"][a.grade]
    used = [u for u in st.get(a.grade, []) if any(x["title"] == u for x in pool)]
    left = [x for x in pool if x["title"] not in used]
    if not left:                                   # every story told: start again
        used, left = [], pool
    story = random.choice(left)
    st[a.grade] = used + [story["title"]]
    save(s)
    print(f"story: {story['title']}")
    if not a.speak:
        return
    speak(random.choice(BANK["story_intro"]["any"]))
    time.sleep(4)
    for p in story["paragraphs"]:
        speak(p)
        time.sleep(len(p.split()) / 2.6 + 2)      # Chrome OS voice: about 2.6 words a second


def kit():
    try:
        return set(json.load(open(NIGHT)).get("kit", []))
    except (OSError, ValueError):
        return set()


def clamp_state(s):
    c = s.setdefault("clamps", {})
    if c.get("date") != now().date().isoformat():
        c.clear()
        c.update(date=now().date().isoformat(), count=0, on_since=None, last_off=None)
    return c


def clamps_allowed(s):
    """Why the clamps may not go on now, or None."""
    t, c = now(), clamp_state(s)
    if "clamps" not in kit():
        return "no clamps in tonight's kit"
    if not in_window(t.time(), late_until() or CLAMPS["off_by"]):
        return "outside 20:00-22:25"
    if c["on_since"]:
        return "already on"
    if c["count"] >= CLAMPS["max_per_night"]:
        return "used the maximum tonight"
    if c["last_off"] and t < dt.datetime.fromisoformat(c["last_off"]) + dt.timedelta(minutes=CLAMPS["rest_min"]):
        return "resting"
    return None


def cmd_clamps(a, s):
    c, t = clamp_state(s), now()
    if a.action == "allowed":
        why = clamps_allowed(s)
        print(why or "allowed")
        save(s)
        sys.exit(1 if why else 0)
    if a.action == "on" and a.if_flagged:
        if not s.get("night", {}).get("clamps_next"):
            sys.exit("not flagged")
        s["night"]["clamps_next"] = False
    if a.action == "on":
        why = clamps_allowed(s)
        if why:
            sys.exit(f"clamps not ordered: {why}")
        r = random.Random(secrets.randbits(32))
        off_by = late_until() or CLAMPS["off_by"]       # a late night moves the clamps' cut-off too
        end = min(t + dt.timedelta(minutes=min(a.minutes, CLAMPS["max_on_min"])),
                  dt.datetime.combine(t.date(), off_by, TZ))
        c.update(on_since=t.isoformat(), off_at=end.isoformat(), count=c["count"] + 1)
        text = line(r, "clamps_on_order")
        if a.proof:
            word = new_word(r, s)
            s["seq"] = s.get("seq", 0) + 1
            oid = f"p{s['seq']}"
            dl = t + dt.timedelta(minutes=5)
            s.setdefault("open", {})[oid] = {"type": "photo", "kind": "clamps", "sent": t.isoformat(),
                                             "deadline": dl.isoformat(), "expect": {
                                                 "word": word, "view": "neck to waist, both clamps on and in shot, face out of the shot"}}
            text += (f" Photo within 5 minutes: both clamps in shot, code word {word} on paper in your"
                     " gloved hand, neck to waist, face out of the shot.")
            print(f"{oid} deadline {dl:%H:%M}")
        print(f"clamps on until {end:%H:%M}")
        print(text)
        save(s)
        if a.speak:
            speak(text)
        # The timer that takes them off: always runs, whatever happens next.
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "clamps", "timer"]
                         + (["--speak"] if a.speak else []),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return
    if a.action == "timer":
        end = dt.datetime.fromisoformat(c.get("off_at") or t.isoformat())
        since = c.get("on_since")
        while now() < end:
            time.sleep(min(30, max(1, (end - now()).total_seconds())))
        s.update(load())
        c = clamp_state(s)
        if c.get("on_since") != since or not since:
            return                                  # already taken off
    if not c.get("on_since"):
        print("clamps are not on")
        return
    c.update(on_since=None, off_at=None, last_off=now().isoformat())
    text = random.choice(BANK["clamps_off_order"]["any"])
    print(f"clamps off at {now():%H:%M}")
    print(text)
    save(s)
    if a.speak:
        speak(text)


def cmd_feet(a, s):
    """Heels off for a standing session. The trainer is mounted for heel
    height: at random the trainee may lower it, or must leave it and train
    on tiptoe until told to stand flat. Losing balance is never penalised."""
    t, n = now(), s.setdefault("night", {})
    if not in_window(t.time()):
        sys.exit("outside the session window")
    r = random.Random(secrets.randbits(32))
    shoes = footwear(outfit())
    if a.action == "on":
        n["footwear_on"] = True
        text = line(r, "footwear_on_order")
        print(text)
        save(s)
        if a.speak:
            speak(text)
        return
    if a.action == "flat":
        time.sleep(a.after)
        text = line(r, "tiptoe_release")
        print(text)
        if a.speak:
            speak(text)
        return
    tiptoe = r.random() < P_TIPTOE
    n["footwear_on"] = False
    word = new_word(r, s)
    s["seq"] = s.get("seq", 0) + 1
    oid = f"p{s['seq']}"
    dl = t + dt.timedelta(minutes=3)
    s.setdefault("open", {})[oid] = {"type": "photo", "kind": "feet", "sent": t.isoformat(),
                                     "deadline": dl.isoformat(), "expect": {
                                         "word": word, "tiptoe": tiptoe,
                                         "view": f"{shoes} off beside you, stockinged feet and the trainer's mount in shot, face out"}}
    text = (f"{line(r, 'heels_off_session', shoes=shoes)} "
            f"{line(r, 'tiptoe_order' if tiptoe else 'trainer_lower_allowed')} "
            f"Photo within 3 minutes: your {shoes} beside your stockinged feet, the trainer's mount in shot, "
            f"code word {word} on paper on the floor, face out of the shot.")
    print(f"{oid} deadline {dl:%H:%M}; {'tiptoe' if tiptoe else 'may lower'}")
    print(text)
    save(s)
    if a.speak:
        speak(text)
    if tiptoe:
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "feet", "flat",
                          "--after", str(r.randint(360, 720))] + (["--speak"] if a.speak else []),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def cmd_tally(a, s):
    """The mirror ledger: each failed attempt is a mark on a sheet by the
    mirror, and every later photo tonight must show it with the right count."""
    n = s.setdefault("night", {})
    n["tally"] = n.get("tally", 0) + 1
    r = random.Random()
    text = line(r, "tally_first" if n["tally"] == 1 else "tally_more", count=n["tally"])
    if n["tally"] == 3:
        n["clamps_next"] = True                     # the ledger bites: clamps for the next session
        text += " Three marks. The clamps go on for the next session."
    print(f"tally {n['tally']} (ratchet: next session pass_adj +{n['tally']})")
    print(text)
    if a.speak and not quiet(now()):
        speak(text)


def cmd_add_debt(a, s):
    add_debt(s, a.minutes, a.why)
    print(f"+{a.minutes} min debt ({a.why})")


def cmd_carry(a, s):
    """A punishment carried to the next night (vk_night.py serves it first)."""
    if a.minutes:
        s["carry_punish"] = {"minutes": a.minutes, "from": now().date().isoformat(), "why": a.why or ""}
        print(f"carried: {a.minutes} min punishment")
    else:
        print("no carried punishment" if s.pop("carry_punish", None) is None else "carried punishment cleared")


def cmd_clear_carry(a, s):
    a.minutes = 0
    cmd_carry(a, s)


SHOP_ITEMS = ["one lemon", "a single red apple", "a packet of chewing gum", "a bar of dark chocolate",
              "a small carton of cream", "a box of matches", "a single banana", "a pint of milk"]


def cmd_order(a, s):
    """A one-off evidence order in the night's story (the sealed keys, say):
    a photo with a fresh code word, by a deadline."""
    t = now()
    if not in_window(t.time()):
        sys.exit("outside the session window: no orders")
    r = random.Random(secrets.randbits(32))
    word = new_word(r, s)
    s["seq"] = s.get("seq", 0) + 1
    oid = f"p{s['seq']}"
    dl = t + dt.timedelta(minutes=a.minutes)
    what = a.text.replace("{word}", word)
    s.setdefault("open", {})[oid] = {"type": "photo", "kind": a.kind, "sent": t.isoformat(),
                                     "deadline": dl.isoformat(), "expect": {"word": word, "view": what}}
    text = f"{what} Photo by {dl:%H:%M}. Face out of the shot."
    print(f"{oid} {a.kind} deadline {dl:%H:%M}")
    print(text)
    if a.speak:
        speak(text)


def cmd_walk(a, s):
    """A walk outside, the uniform (heels and boots excepted) fully covered
    by ordinary clothes and flat shoes. Only on nights with night.json
    "walk": true, back by 22:00. Evidence: photos before, at the far point
    and after, and MacroDroid's location pings on the private calendar
    (events "vk:loc", every 5 minutes while the walk switch is on). No
    clamps, e-stim or photos of other people; "not safe" (people, family,
    weather, footing) cancels it for free at any point."""
    t = now()
    try:
        allowed = json.load(open(NIGHT)).get("walk", False)
    except (OSError, ValueError):
        allowed = False
    if not allowed:
        sys.exit("no walk tonight (night.json \"walk\": true to allow)")
    mins = max(10, min(a.minutes, 40))
    back = t + dt.timedelta(minutes=mins + 10)
    if not in_window(t.time(), dt.time(22, 0)) or (late_until() is None and back.time() > dt.time(22, 0)):
        sys.exit("a walk must start in the session window and be back by 22:00")
    if clamp_state(s).get("on_since"):
        sys.exit("clamps are on: take them off first")
    import vk_weather                      # trainee, 12 Dec: raining means no walk
    dry, why = vk_weather.check(mins)
    if not dry:
        sys.exit(f"no walk: {why}")
    r = random.Random(secrets.randbits(32))
    words = [new_word(r, s) for _ in range(3)]
    plan = [("dressed", 8, f"before you go: coat open over the uniform, corset and stockings in shot, "
                           f"flat shoes on, code word {words[0]} on paper, face out")]
    if a.shop:
        item = r.choice(SHOP_ITEMS)
        plan += [("shop", mins // 2 + 15, f"outside the supermarket entrance: the shop's sign, no paper, "
                                          f"nobody else in shot"),
                 ("receipt", mins // 2 + 20, f"the receipt for {item}, its time showing, code word {words[1]} "
                                             f"written on it")]
    else:
        plan += [("far point", mins // 2 + 15, f"at the far point: a close detail of the landmark, no paper, "
                                               f"nobody else in shot")]
    plan += [("home", mins + 20, f"back inside: coat off, uniform in the mirror neck down, code word {words[2]}")]
    text = [line(r, "walk_order", minutes=mins),
            (f"To the supermarket. Buy {item}, nothing else, and keep the receipt. " if a.shop else "") +
            f"Out for about {mins} minutes, back by {back:%H:%M}."]
    if not a.shop:
        text.append("Turn the walk switch on in MacroDroid as you step out and off when you're back.")
    for k, (kind, due, what) in enumerate(plan):
        s["seq"] = s.get("seq", 0) + 1
        oid = f"p{s['seq']}"
        dl = t + dt.timedelta(minutes=due)
        s.setdefault("open", {})[oid] = {"type": "photo", "kind": f"walk {kind}", "sent": t.isoformat(),
                                         "deadline": dl.isoformat(),
                                         "expect": {"word": words[min(k, 1) if k < len(plan) - 1 else 2], "view": what}}
        text.append(f"Photo by {dl:%H:%M}, {what}.")
        print(f"{oid} walk {kind} deadline {dl:%H:%M}")
    s.setdefault("night", {})["walk"] = {"start": t.isoformat(), "minutes": mins}
    print(" ".join(text))
    if a.speak:
        speak(" ".join(text))


def cmd_walk_check(a, s):
    """Check MacroDroid's pings (JSON list of {"at": ISO, "loc": "lat,long"}
    read from the private calendar). Prints only distances and times."""
    import math
    pts = sorted(json.load(open(a.file)), key=lambda p: p["at"])
    if len(pts) < 2:
        sys.exit("fewer than 2 pings: no movement shown")
    ll = [tuple(map(float, p["loc"].split(","))) for p in pts]

    def km(p, q):
        (a1, b1), (a2, b2) = [(math.radians(x), math.radians(y)) for x, y in (p, q)]
        h = math.sin((a2 - a1) / 2) ** 2 + math.cos(a1) * math.cos(a2) * math.sin((b2 - b1) / 2) ** 2
        return 12742 * math.asin(math.sqrt(h))
    far = max(km(ll[0], x) for x in ll)
    path = sum(km(x, y) for x, y in zip(ll, ll[1:]))
    t0, t1 = dt.datetime.fromisoformat(pts[0]["at"]), dt.datetime.fromisoformat(pts[-1]["at"])
    gaps = max((dt.datetime.fromisoformat(q["at"]) - dt.datetime.fromisoformat(p["at"])).seconds / 60
               for p, q in zip(pts, pts[1:]))
    print(f"{len(pts)} pings over {(t1 - t0).seconds // 60} min, longest gap {gaps:.0f} min; "
          f"path {path * 1000:.0f} m, furthest {far * 1000:.0f} m from the start, "
          f"ends {km(ll[0], ll[-1]) * 1000:.0f} m from the start")


def cmd_bet(a, s):
    """Skirt bet: the skirt is staked on the next session. Pass: the trainee
    chooses on or off for the rest of the night. Fail: off for the rest of
    the night (a photo order if it is on now). Either way the night's
    planned skirt changes stop. Evidence: the grade, then the next photo."""
    n, r = s.setdefault("night", {}), random.Random()
    try:
        outfit = json.load(open(NIGHT)).get("outfit", [])
    except (OSError, ValueError):
        outfit = []
    if "skirt" not in outfit:                  # no skirt packed: no bet, nothing said
        n.pop("bet", None)
        n["skirt_locked"] = True
        sys.exit("no skirt in tonight's outfit: no skirt bet")
    if a.action == "open":
        if n.get("skirt_locked") or n.get("bet"):
            sys.exit("skirt already settled or staked tonight")
        n["bet"] = "open"
        text = line(r, "skirt_bet_open")
    elif a.action in ("passed", "failed"):
        if n.get("bet") != "open":
            sys.exit("no open bet")
        n["bet"], n["skirt_locked"] = a.action, True
        if a.action == "passed":
            text = line(r, "skirt_bet_won")
        else:
            was = n.get("skirt")
            n["skirt"] = False
            text = line(r, "skirt_bet_lost")
            if was:
                word = new_word(r, s)
                s["seq"] = s.get("seq", 0) + 1
                oid, dl = f"p{s['seq']}", now() + dt.timedelta(minutes=5)
                s.setdefault("open", {})[oid] = {"type": "photo", "kind": "skirt bet", "sent": now().isoformat(),
                                                 "deadline": dl.isoformat(), "expect": {
                                                     "word": word, "view": "skirt off, folded on the chair in shot, neck down, face out"}}
                text += (f" Photo within 5 minutes: skirt off and folded on the chair, code word {word},"
                         " neck down, face out of the shot.")
                print(f"{oid} deadline {dl:%H:%M}")
    else:                                           # choose on|off after a pass
        if n.get("bet") != "passed" or a.choice not in ("on", "off"):
            sys.exit("usage: bet choose on|off, after a passed bet")
        n["skirt"] = a.choice == "on"
        n["bet"] = "chosen"
        text = f"Skirt {a.choice} for the rest of the night, then. Your choice. Don't make me regret it."
    print(text)
    if getattr(a, "speak", False):
        speak(text)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    pn = sub.add_parser("plan-night")
    pn.add_argument("--date")
    rq = sub.add_parser("request")
    rq.add_argument("kind", choices=list(DEADLINE_MIN))
    rq.add_argument("--speak", action="store_true")
    hd = sub.add_parser("hold")
    hd.add_argument("id")
    hd.add_argument("--wait", type=int, default=300)
    hd.add_argument("--speak", action="store_true")
    rs = sub.add_parser("result")
    rs.add_argument("id")
    rs.add_argument("result", choices=["passed", "failed", "missed", "not-safe"])
    ak = sub.add_parser("ack")
    ak.add_argument("action", help="add, or an order id")
    ak.add_argument("result", nargs="?", choices=["done", "missed", "not-safe"])
    ak.add_argument("--kind", default="ack")
    ak.add_argument("--deadline")
    sub.add_parser("due")
    db = sub.add_parser("debt")
    db.add_argument("--apply", action="store_true")
    wk = sub.add_parser("week")
    wk.add_argument("--start", required=True)
    wk.add_argument("--days", type=int, default=7)
    wk.add_argument("--nights", default="")
    wk.add_argument("--last", choices=["good", "mixed", "bad"], default="mixed")
    sy = sub.add_parser("story")
    sy.add_argument("grade", choices=["good", "mixed", "bad"])
    sy.add_argument("--speak", action="store_true")
    cl = sub.add_parser("clamps")
    cl.add_argument("action", choices=["on", "off", "allowed", "timer"])
    cl.add_argument("--minutes", type=int, default=12)
    cl.add_argument("--proof", action="store_true")
    cl.add_argument("--if-flagged", action="store_true", help="only if the ledger flagged them")
    cl.add_argument("--speak", action="store_true")
    ft = sub.add_parser("feet")
    ft.add_argument("action", choices=["off", "on", "flat"])
    ft.add_argument("--after", type=int, default=480)
    ft.add_argument("--speak", action="store_true")
    tl = sub.add_parser("tally")
    tl.add_argument("--speak", action="store_true")
    wl = sub.add_parser("walk")
    wl.add_argument("--minutes", type=int, default=20)
    wl.add_argument("--shop", action="store_true", help="to the supermarket: buy one named item, receipt as proof")
    wl.add_argument("--speak", action="store_true")
    wc = sub.add_parser("walk-check")
    wc.add_argument("file")
    bt = sub.add_parser("bet")
    bt.add_argument("action", choices=["open", "passed", "failed", "choose"])
    bt.add_argument("choice", nargs="?")
    bt.add_argument("--speak", action="store_true")
    ad = sub.add_parser("add-debt")
    ad.add_argument("minutes", type=int)
    ad.add_argument("why")
    od = sub.add_parser("order", help="a one-off photo order; {word} in the text becomes a fresh code word")
    od.add_argument("kind")
    od.add_argument("--text", required=True)
    od.add_argument("--minutes", type=int, default=5)
    od.add_argument("--speak", action="store_true")
    cp = sub.add_parser("carry", help="carry a punishment to the next night")
    cp.add_argument("minutes", type=float)
    cp.add_argument("why", nargs="?")
    sub.add_parser("clear-carry")
    a = p.parse_args()
    s = load()
    {"plan-night": cmd_plan_night, "request": cmd_request, "hold": cmd_hold, "result": cmd_result,
     "ack": cmd_ack, "due": cmd_due, "debt": cmd_debt, "week": cmd_week, "story": cmd_story,
     "clamps": cmd_clamps, "feet": cmd_feet,
     "tally": cmd_tally, "walk": cmd_walk, "walk-check": cmd_walk_check, "bet": cmd_bet, "add-debt": cmd_add_debt,
     "carry": cmd_carry, "order": cmd_order, "clear-carry": cmd_clear_carry}[a.cmd](a, s)
    save(s)


if __name__ == "__main__":
    main()
