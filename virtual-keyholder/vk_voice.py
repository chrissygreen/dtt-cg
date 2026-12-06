"""Virtual keyholder voice: pick a line from phrases.json and speak it on the
laptop's "VK voice" (SPEC.md §11d).

Repetition is kept to a minimum with shuffle bags that persist across nights
(~/.vk_voice_state.json): every line of a moment is used once before any is
used again, and a refilled bag never starts with one of the lines used last.
Openers and closers (framed moments only) have bags of their own, so the
same line rarely sounds the same twice. The night's mood comes from
vk_rules.py's state. Nothing is spoken after 22:30.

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
QUIET_FROM = dt.time(22, 30)
P_OPENER, P_CLOSER = 0.35, 0.25


def mood():
    try:
        return json.load(open(RULES_STATE)).get("tonight", {}).get("mood", "")
    except (OSError, ValueError):
        return ""


def pool(section, m):
    return list(section.get("any", [])) + list(section.get(m, []))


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


def compose(moment, values, m, state, r):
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
    text = " ".join(p for p in parts if p)
    return text.format(**values)


def stats():
    lines = sum(len(v) for sec in BANK["moments"].values() for v in sec.values())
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
    if a.moment not in BANK["moments"]:
        sys.exit(f"unknown moment {a.moment}")
    if dt.datetime.now(ZoneInfo("Europe/London")).time() >= QUIET_FROM and a.live:
        print("REFUSED  quiet after 22:30")
        return
    try:
        state = json.load(open(STATE))
    except (OSError, ValueError):
        state = {}
    text = compose(a.moment, dict(v.split("=", 1) for v in a.var), a.mood or mood(), state, random.Random())
    if a.live:
        xtoys.send("speak", True, text=text)
    else:
        print("DRY RUN  speak (text withheld)")
    with open(STATE, "w") as f:
        json.dump(state, f)
    os.chmod(STATE, 0o600)


if __name__ == "__main__":
    main()
