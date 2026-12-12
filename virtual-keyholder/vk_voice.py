"""Virtual keyholder voice: pick a line from phrases.json and speak it on the
laptop's "VK voice" (SPEC.md §11d).

Repetition is kept to a minimum with shuffle bags that persist across nights
(~/.vk_voice_state.json): every line of a moment is used once before any is
used again, and a refilled bag never starts with one of the lines used last.
Openers and closers (framed moments only) have bags of their own, so the
same line rarely sounds the same twice. The night's mood comes from
vk_rules.py's state. Nothing is spoken 22:30-06:30.

Wardrobe lines are used only for the items listed in night.json (private,
not committed): {"outfit": ["chastity", "corset", "stockings", "suspenders",
"panties", "gloves", "heels", "boots"]}; the skirt is on or off as
vk_orders.py last ordered. They sometimes replace a tease between
sessions, a punishment taunt or a pacing order, and sometimes follow the
lock-in line. {"voice": {"enabled": false}} in night.json silences the voice.

Throat-training lines come in three levels (suggestive, frank, crude), mixed
by weight (crude more often during punishments), and stand in for some
verdicts, pacing orders, teases, punishment and reward lines.

    python3 vk_voice.py MOMENT [--var name=value ...] [--live]
    python3 vk_voice.py --stats          # size of the bank (prints no lines)
"""

import argparse
import datetime as dt
import json
import os
import random
import sys
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import xtoys  # noqa: E402

BANK = json.load(open(os.path.join(HERE, "phrases.json")))
STATE = os.environ.get("VK_VOICE_STATE", os.path.expanduser("~/.vk_voice_state.json"))
RULES_STATE = os.environ.get("VK_STATE", os.path.expanduser("~/.vk_state.json"))
NIGHT = os.environ.get("VK_NIGHT_CONFIG", os.path.join(HERE, "night.json"))
QUIET_FROM, QUIET_UNTIL = dt.time(22, 30), dt.time(6, 30)
P_NAME = 0.4                                    # chance a line is addressed by name
ORDERS = os.environ.get("VK_ORDERS", os.path.expanduser("~/.vk_orders.json"))
P_OPENER, P_CLOSER = 0.35, 0.25
# Chance that a wardrobe line replaces (or, for lock_in, follows) the line.
P_WARDROBE = {"between_tease": 0.4, "punish_mid": 0.25, "paced_order": 0.2, "lock_in": 0.5,
              "lock_in_punishment": 0.5}


# Throat-training lines (three levels: suggestive, frank, crude) stand in for
# some generic lines: moment -> (throat moment, chance).
THROAT_SUB = {"segment_good": ("throat_good", 0.5), "segment_weak": ("throat_weak", 0.5),
              "paced_order": ("throat_pace", 0.4), "between_tease": ("throat_tease", 0.3),
              "punish_start": ("throat_punish", 0.2), "punish_mid": ("throat_punish", 0.35),
              "punish_end": ("throat_punish", 0.25), "reward_mid": ("throat_reward", 0.4),
              "reward_start": ("throat_reward", 0.25)}
# Nipple play and (while the clamps are on) a tug on their string stand in
# for some lines during sessions and punishments. Never penalised: no proof.
NIPPLE_SUB = {"paced_order": 0.2, "distraction_tease": 0.2, "throat_hold": 0.25,
              "punish_mid": 0.25, "between_tease": 0.1}
TUG_SUB = {"paced_order": 0.3, "punish_mid": 0.35, "throat_hold": 0.3, "segment_weak": 0.2}
LEVEL_WEIGHTS = {"default": {"s": 50, "f": 35, "c": 15},
                 "throat_punish": {"s": 20, "f": 45, "c": 35},
                 "throat_weak": {"s": 30, "f": 45, "c": 25},
                 "throat_reward": {"s": 45, "f": 40, "c": 15}}


def night():
    try:
        return json.load(open(NIGHT))
    except (OSError, ValueError):
        return {}


def skirt_item():
    """'skirt' or 'no_skirt' while vk_orders.py has a night planned, else None."""
    try:
        n = json.load(open(ORDERS)).get("night", {})
    except (OSError, ValueError):
        return None
    if n.get("date") in (dt.date.today().isoformat(), (dt.date.today() - dt.timedelta(days=1)).isoformat()):
        return "skirt" if n.get("skirt") else "no_skirt"
    return None


def wardrobe_pool():
    items = night().get("outfit", []) + [x for x in [skirt_item()] if x]
    w = BANK["moments"]["wardrobe"]
    lines = [x for i in items for x in w["_by_item"].get(i, [])]
    return lines + (w["_outfit"] if lines else [])


def mood(true=False):
    """Tonight's mood. On decoy nights 40% of lines use the decoy mood's
    words instead, so the hints mislead; the bedtime reveal is true."""
    try:
        t = json.load(open(RULES_STATE)).get("tonight", {})
    except (OSError, ValueError):
        return ""
    decoy = t.get("mods", {}).get("decoy")
    if decoy and not true and random.random() < 0.4:
        return decoy
    return t.get("mood", "")


def branch():
    """The Academy serial's current branch ("good" or "bad"), from vk_orders."""
    try:
        hist = json.load(open(ORDERS)).get("serial_hist", [])
    except (OSError, ValueError):
        hist = []
    return hist[-1]["branch"] if hist else "bad"


def pool(section, m):
    return (list(section.get("any", [])) + list(section.get(m, [])) + list(section.get("academy", []))
            + list(section.get("academy_" + branch(), [])))


def draw(state, key, lines, r):
    """Shuffle bag: no line repeats until the whole pool has been used."""
    if not lines:
        return ""
    bag = [x for x in state.get("bags", {}).get(key, []) if x in lines]
    if not bag:
        recent = state.get("last", {}).get(key, [])
        bag = lines[:]
        r.shuffle(bag)
        keep = max(1, len(lines) // 2)
        tail = [x for x in bag if x in recent[-keep:]]
        bag = [x for x in bag if x not in tail] + tail      # recently used lines go last
    line = bag.pop(0)
    state.setdefault("bags", {})[key] = bag
    state.setdefault("last", {}).setdefault(key, []).append(line)
    state["last"][key] = state["last"][key][-10:]
    return line


def clamps_on():
    try:
        c = json.load(open(ORDERS)).get("clamps", {})
    except (OSError, ValueError):
        return False
    return bool(c.get("on_since")) and c.get("date") == dt.date.today().isoformat()


def compose(moment, values, m, state, r):
    if clamps_on() and r.random() < TUG_SUB.get(moment, 0):
        moment = "clamps_tug"
    elif r.random() < NIPPLE_SUB.get(moment, 0):
        moment = "nipple_play"
    sub = THROAT_SUB.get(moment)
    if sub and r.random() < sub[1]:
        moment = sub[0]
    levels = BANK["moments"].get(moment, {}).get("_levels")
    if levels:
        w = LEVEL_WEIGHTS.get(moment, LEVEL_WEIGHTS["default"])
        lv = r.choices(list(w), list(w.values()))[0]
        return draw(state, f"{moment}/{lv}", levels[lv], r).format(**values)
    wardrobe = wardrobe_pool()
    p_w = P_WARDROBE.get(moment, 0) if wardrobe else 0
    if moment == "wardrobe" or (moment not in ("lock_in", "lock_in_punishment") and r.random() < p_w):
        return draw(state, "wardrobe", wardrobe, r)
    if moment == "mood_reveal":
        core = draw(state, f"mood_reveal/{m}", BANK["moments"]["mood_reveal"].get(m, []), r)
    else:
        core = draw(state, f"{moment}/{m}", pool(BANK["moments"][moment], m), r)
    parts = [core]
    if moment in BANK["framed"]:
        if r.random() < P_OPENER:
            parts.insert(0, draw(state, f"_open/{m}", pool(BANK["openers"], m), r))
        if r.random() < P_CLOSER:
            parts.append(draw(state, f"_close/{m}", pool(BANK["closers"], m), r))
    if moment in ("lock_in", "lock_in_punishment") and r.random() < p_w:
        parts.append(draw(state, "wardrobe", wardrobe, r))
    text = " ".join(p for p in parts if p)
    return text.format(**values)


def say(moment, live=False, **values):
    """Pick and speak a line for moment. Returns True if something was sent."""
    if moment not in BANK["moments"]:
        print(f"voice: unknown moment {moment}")
        return False
    if not night().get("voice", {}).get("enabled", True):
        print(f"voice: off tonight ({moment})")
        return False
    t = dt.datetime.now(ZoneInfo("Europe/London")).time()
    lu = night().get("late_until")              # a late session the trainee agreed to
    late = bool(lu) and t < dt.time(*map(int, lu.split(":")))
    if live and (t >= QUIET_FROM or t < QUIET_UNTIL) and not late:
        print(f"voice: quiet 22:30-06:30 ({moment})")
        return False
    try:
        state = json.load(open(STATE))
    except (OSError, ValueError):
        state = {}
    text = compose(moment, values, values.pop("_mood", None) or mood(true=moment == "mood_reveal"),
                   state, random.Random())
    with open(STATE, "w") as f:
        json.dump(state, f)
    os.chmod(STATE, 0o600)
    if not text:
        return False
    nm = night().get("name")                    # the trainee's name (night.json, git-ignored)
    if nm and nm not in text and random.random() < P_NAME:
        text = f"{nm}. {text}" if random.random() < 0.5 else text.rstrip(".!? ") + f", {nm}."
    if live:
        return xtoys.send("speak", True, text=text)
    print(f"DRY RUN  speak {moment} (text withheld)")
    return True


def stats():
    lines = sum(len(v) for sec in BANK["moments"].values() for k, v in sec.items() if not k.startswith("_"))
    lines += sum(len(x) for sec in BANK["moments"].values() for x in sec.get("_levels", {}).values())
    w = BANK["moments"]["wardrobe"]
    lines += sum(len(v) for v in w["_by_item"].values()) + len(w["_outfit"])
    frags = sum(len(v) for k in ("openers", "closers") for v in BANK[k].values())
    print(f"{len(BANK['moments'])} moments, {lines} lines, {frags} openers/closers, "
          f"{len(BANK['framed'])} framed moments")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("moment", nargs="?")
    p.add_argument("--var", action="append", default=[], help="placeholder, e.g. cleared=30")
    p.add_argument("--mood", help="override (testing)")
    p.add_argument("--live", action="store_true")
    p.add_argument("--stats", action="store_true")
    a = p.parse_args()
    if a.stats or not a.moment:
        return stats()
    values = dict(v.split("=", 1) for v in a.var)
    if a.mood:
        values["_mood"] = a.mood
    say(a.moment, a.live, **values)


if __name__ == "__main__":
    main()
