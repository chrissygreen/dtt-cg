"""Virtual keyholder -> XToys webhook client (ABox MK2 via Audio E-Stim).

Drives XToys' official "Webhook Sample" script, which accepts:
  action=set-intensity  intensity=0..100
  action=temporary-on   intensity=0..100  seconds=N

Every call goes through hard limits enforced here (on top of the ABox's own
level controls and the XToys device's volume, which set the real maximum).

The Webhook ID works like a password. It is read from the environment
variable XTOYS_WEBHOOK_ID and is never printed, logged or stored in the repo.

Usage (dry run by default; add --live to really send):
    python3 xtoys.py stop
    python3 xtoys.py attention            # short, low pulse
    python3 xtoys.py punish --level 1     # levels 1-3
    python3 xtoys.py reward
    python3 xtoys.py test-sequence        # stepped test, for the no-electrodes check
"""

import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

BASE_URL = "https://xtoys.app/webhook"
TZ = ZoneInfo("Europe/London")
STATE_FILE = os.environ.get("XTOYS_STATE_FILE", os.path.expanduser("~/.vk_xtoys_state.json"))

# Hard limits (keyholder settings). The ABox dials remain the real ceiling.
LIMITS = {
    "max_intensity": 85,          # % of the XToys signal, never above
    "max_seconds": 10,             # longest single burst
    "cooldown_s": 120,            # minimum gap between punishments
    "max_punishments_per_night": 15,
    "allowed_window": ("18:00", "22:30"),  # v2 rules: evening only, nothing overnight
}

# Event -> (intensity %, seconds). Punishment levels stay inside LIMITS.
EVENTS = {
    "attention": (15, 2),
    "reward": (20, 3),
    "punish-1": (55, 3),
    "punish-2": (70, 5),
    "punish-3": (85, 8),
}


def now():
    return dt.datetime.now(TZ)


def in_window(t):
    start, end = (dt.time.fromisoformat(x) for x in LIMITS["allowed_window"])
    return start <= t.time() <= end


def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f)


def check_limits(event, intensity, seconds, state, magbound_active):
    """Return a reason string if the call must be refused, else None."""
    t = now()
    if event != "stop":
        if not in_window(t):
            return f"outside the allowed window {LIMITS['allowed_window']}"
        if magbound_active:
            return "a MagBound restraint period is active (XToys must never overlap it)"
        if intensity > LIMITS["max_intensity"]:
            return f"intensity {intensity} above the cap {LIMITS['max_intensity']}"
        if seconds > LIMITS["max_seconds"]:
            return f"{seconds}s above the cap {LIMITS['max_seconds']}s"
    if event.startswith("punish"):
        night = t.date().isoformat()
        if state.get("night") == night and state.get("punishments", 0) >= LIMITS["max_punishments_per_night"]:
            return "per-night punishment maximum reached"
        last = state.get("last_punish_ts")
        if last and time.time() - last < LIMITS["cooldown_s"]:
            return f"cooldown: {int(LIMITS['cooldown_s'] - (time.time() - last))}s left"
    return None


def call(params, live):
    webhook_id = os.environ.get("XTOYS_WEBHOOK_ID", "")
    shown = urllib.parse.urlencode(params)
    if not live:
        print(f"DRY RUN  {BASE_URL}?id=<hidden>&{shown}")
        return True
    if not webhook_id:
        sys.exit("XTOYS_WEBHOOK_ID is not set")
    url = f"{BASE_URL}?{urllib.parse.urlencode({'id': webhook_id, **params})}"
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            ok = 200 <= r.status < 300
    except OSError as e:
        print(f"FAILED   {shown}: {type(e).__name__}")
        return False
    print(("SENT     " if ok else "FAILED   ") + shown)
    return ok


def send(event, live, magbound_active=False, level=None):
    key = f"punish-{level}" if event == "punish" else event
    state = load_state()
    if event == "stop":
        return call({"action": "set-intensity", "intensity": 0}, live)
    if key not in EVENTS:
        sys.exit(f"unknown event {key}")
    intensity, seconds = EVENTS[key]
    reason = check_limits(key, intensity, seconds, state, magbound_active)
    if reason:
        print(f"REFUSED  {key}: {reason}")
        return False
    ok = call({"action": "temporary-on", "intensity": intensity, "seconds": seconds}, live)
    if ok and live and key.startswith("punish"):
        night = now().date().isoformat()
        if state.get("night") != night:
            state = {"night": night, "punishments": 0}
        state["punishments"] = state.get("punishments", 0) + 1
        state["last_punish_ts"] = time.time()
        save_state(state)
    return ok


def test_sequence(live):
    """Stepped test for the no-electrodes check: watch the ABox, not a person."""
    steps = [("stop", None), ("attention", None), ("reward", None),
             ("punish", 1), ("punish", 2), ("punish", 3), ("stop", None)]
    for event, level in steps:
        print(f"-- {event}{'' if level is None else ' level ' + str(level)}")
        params = {"action": "set-intensity", "intensity": 0} if event == "stop" else None
        if params:
            call(params, live)
        else:
            key = f"punish-{level}" if level else event
            intensity, seconds = EVENTS[key]
            call({"action": "temporary-on", "intensity": intensity, "seconds": seconds}, live)
        time.sleep(8 if live else 0)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("event", choices=["stop", "attention", "reward", "punish", "test-sequence"])
    p.add_argument("--level", type=int, choices=[1, 2, 3], default=1)
    p.add_argument("--live", action="store_true", help="really send (default is a dry run)")
    p.add_argument("--magbound-active", action="store_true")
    a = p.parse_args()
    if a.event == "test-sequence":
        test_sequence(a.live)
    else:
        send(a.event, a.live, a.magbound_active, a.level)


if __name__ == "__main__":
    main()
