"""Virtual keyholder -> XToys "Virtual keyholder" script (Shared Webhook).

Calls profiles by name. Each call is a JSON POST to
    https://webhook.xtoys.app/<private webhook ID>
(the account's Private Webhook; Shared Webhook in Host mode did not deliver).

The private ID works like a password: it is read from XTOYS_PRIVATE_WEBHOOK_ID
or a 0600 file (~/.vk_xtoys_private_id), and never printed, logged or committed.

Profiles are XToys Jobs, one webhook action each (xtoys-script/build_jobs.py):
  say text="..." (p1 = seconds of buzz, from the word count; spoken by "VK voice",
      felt as a buzz per word) | ring p1=rings (session due) | check p1=pulses 3-9 (kit check) | glow p1=grade | bedtime p1=minutes | edge | treat
  verdict --pass/--fail (p1=grade on pass) | jolt | reminder
  metronome p1=bpm p3=minutes [--insistent] | distraction p1=minutes
  denial | irritant p1=seconds | thrust p1=seconds
  correction p1=repeats (sent 1-3 times, 8 s apart) | stop
Hard limits are enforced here as well as in the script's JavaScript.

Usage (dry run by default; add --live to really send):
    python3 xtoys.py stop
    python3 xtoys.py thrust --p1 120
    python3 xtoys.py verdict --pass --p1 92
    python3 xtoys.py metronome --p1 110 --p3 20 --insistent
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

PROFILES = ["say", "ring", "check", "glow", "bedtime", "edge", "treat", "verdict", "jolt", "reminder",
            "metronome", "distraction", "denial", "irritant", "thrust", "correction"]
# Parameters each XToys action reads; anything else is not sent.
PARAMS = {"say": ("p1",), "ring": ("p1",), "check": ("p1",), "glow": ("p1",), "bedtime": ("p1",), "verdict_pass": ("p1",), "metronome": ("p1", "p3"),
          "metronome_insistent": ("p1", "p3"), "distraction": ("p1",), "irritant": ("p1",), "thrust": ("p1",)}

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


def send(profile, live=False, magbound_active=False, p1=None, p2=None, p3=None, test=False,
         passed=None, insistent=False, text=None):
    state = load_state()
    reason = check(profile, magbound_active, state, test)
    if reason:
        print(f"REFUSED  {profile}: {reason}")
        return False
    action = profile
    if profile == "verdict":
        if passed is None:
            print("REFUSED  verdict: say --pass or --fail")
            return False
        action = "verdict_pass" if passed else "verdict_fail"
    if profile == "metronome" and insistent:
        action = "metronome_insistent"
    payload = {"action": action}
    if profile == "say":
        if not text:
            print("REFUSED  say: no text")
            return False
        payload["text"] = text[:300]
        p1 = min(20, max(1, -(-len(text.split()) // 2)))   # whole seconds, ~2 words/s
    values = {"p1": p1, "p2": p2, "p3": p3}
    for k in PARAMS.get(action, ()):
        if values[k] is not None:
            payload[k] = int(values[k]) if float(values[k]).is_integer() else values[k]
    repeats = max(1, min(3, int(p1 or 1))) if profile == "correction" else 1
    ok = True
    for i in range(repeats):
        if i:
            time.sleep(8 if live else 0)
        ok = post(payload, live) and ok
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
    g = p.add_mutually_exclusive_group()
    g.add_argument("--pass", dest="passed", action="store_true", default=None)
    g.add_argument("--fail", dest="passed", action="store_false")
    p.add_argument("--insistent", action="store_true")
    p.add_argument("--text")
    a = p.parse_args()
    send(a.profile, a.live, a.magbound_active, a.p1, a.p2, a.p3, passed=a.passed, insistent=a.insistent,
         text=a.text)


if __name__ == "__main__":
    main()
