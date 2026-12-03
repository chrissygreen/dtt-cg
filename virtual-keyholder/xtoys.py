"""Virtual keyholder -> XToys "Virtual keyholder" script (Shared Webhook).

Calls profiles by name. Each call is a JSON POST to
    https://webhook.xtoys.app/<private webhook ID>
(the account's Private Webhook; Shared Webhook in Host mode did not deliver).

The private ID works like a password: it is read from XTOYS_PRIVATE_WEBHOOK_ID
or a 0600 file (~/.vk_xtoys_private_id), and never printed, logged or committed.

Profiles (XToys script virtual_keyholder_script.json, see STIM_PROFILES.md):
  glow p1=grade | bedtime p1=minutes | edge | treat | verdict p1=1/0 p2=grade
  jolt | reminder | metronome p1=bpm p2=insistent(0/1) p3=minutes
  distraction p1=minutes | denial | irritant p1=seconds | thrust p1=seconds
  correction p1=repeats | stop
Hard limits are enforced here as well as in the script's JavaScript.

Usage (dry run by default; add --live to really send):
    python3 xtoys.py stop
    python3 xtoys.py thrust --p1 120
    python3 xtoys.py verdict --p1 1 --p2 92
"""

import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

BASE_URL = "https://webhook.xtoys.app/"
# The script listens on the account's PRIVATE webhook (Shared/Host mode did
# not deliver messages, 3 Dec). The private ID is itself the secret: read it
# from XTOYS_PRIVATE_WEBHOOK_ID or a 0600 file, never print or commit it.
ID_FILE = os.environ.get("XTOYS_ID_FILE", os.path.expanduser("~/.vk_xtoys_private_id"))


def webhook_id():
    v = os.environ.get("XTOYS_PRIVATE_WEBHOOK_ID")
    if v:
        return v.strip()
    try:
        with open(ID_FILE) as f:
            return f.read().strip()
    except OSError:
        return ""
TZ = ZoneInfo("Europe/London")
STATE_FILE = os.environ.get("XTOYS_STATE_FILE", os.path.expanduser("~/.vk_xtoys_state.json"))

PROFILES = ["glow", "bedtime", "edge", "treat", "verdict", "jolt", "reminder",
            "metronome", "distraction", "denial", "irritant", "thrust", "correction"]

LIMITS = {
    "cooldown_s": 120,                    # between punishment profiles
    "max_punishments_per_night": 15,
    "allowed_window": ("00:00", "23:59:59"),  # no time restriction (trainee decision, 3 Dec)
}
PUNISHMENTS = {"denial", "irritant", "thrust", "correction"}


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


def check(profile, magbound_active, state, test=False):
    if profile == "stop":
        return None
    if not test and not in_window(now()):
        return f"outside the allowed window {LIMITS['allowed_window']}"
    if magbound_active:
        return "a MagBound restraint period is active (XToys must never overlap it)"
    if profile in PUNISHMENTS:
        night = now().date().isoformat()
        if state.get("night") == night and state.get("punishments", 0) >= LIMITS["max_punishments_per_night"]:
            return "per-night punishment maximum reached"
        last = state.get("last_punish_ts")
        if last and time.time() - last < LIMITS["cooldown_s"]:
            return f"cooldown: {int(LIMITS['cooldown_s'] - (time.time() - last))}s left"
    return None


def post(payload, live):
    body = json.dumps(payload).encode()
    if not live:
        print(f"DRY RUN  POST {BASE_URL}<private-id>  {payload}")
        return True
    wid = webhook_id()
    if not wid:
        sys.exit(f"No private webhook ID: set XTOYS_PRIVATE_WEBHOOK_ID or write it to {ID_FILE} (chmod 600)")
    req = urllib.request.Request(BASE_URL + wid, data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            ok = 200 <= r.status < 300
            print(("SENT     " if ok else "FAILED   ") + f"{payload} -> HTTP {r.status}")
            return ok
    except urllib.error.HTTPError as e:
        print(f"FAILED   {payload} -> HTTP {e.code}")
    except OSError as e:
        print(f"FAILED   {payload}: {type(e).__name__}")
    return False


def send(profile, live=False, magbound_active=False, p1=None, p2=None, p3=None, test=False):
    state = load_state()
    reason = check(profile, magbound_active, state, test)
    if reason:
        print(f"REFUSED  {profile}: {reason}")
        return False
    if profile == "stop":
        payload = {"action": "stop"}
    else:
        payload = {"action": "play", "profile": profile}
        for k, v in (("p1", p1), ("p2", p2), ("p3", p3)):
            if v is not None:
                payload[k] = v
    if test and profile != "stop":
        # Test mode: the script allows play outside 18:00-22:30 for 15 min, capped at 30%.
        if not post({"action": "test"}, live):
            return False
        time.sleep(1)
    ok = post(payload, live)
    if ok and live and profile in PUNISHMENTS and not test:
        night = now().date().isoformat()
        if state.get("night") != night:
            state = {"night": night, "punishments": 0}
        state["punishments"] = state.get("punishments", 0) + 1
        state["last_punish_ts"] = time.time()
        save_state(state)
    return ok


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("profile", choices=["stop"] + PROFILES)
    p.add_argument("--p1", type=float)
    p.add_argument("--p2", type=float)
    p.add_argument("--p3", type=float)
    p.add_argument("--live", action="store_true", help="really send (default is a dry run)")
    p.add_argument("--magbound-active", action="store_true")
    p.add_argument("--test", action="store_true",
                   help="electrode-free test: allowed outside 18:00-22:30, script caps output at 30%%")
    a = p.parse_args()
    send(a.profile, a.live, a.magbound_active, a.p1, a.p2, a.p3, a.test)


if __name__ == "__main__":
    main()
