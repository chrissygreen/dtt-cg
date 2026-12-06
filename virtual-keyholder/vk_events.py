"""Virtual keyholder: turn night events into e-stim profiles (STIM_PROFILES.md).

E-stim is optional and configured per night in night.json:

    {"estim": {"enabled": true,
               "groups": {"alerts": true, "rewards": true, "tension": true,
                          "training": true, "punishment": true}}}

If "enabled" is false (the default when night.json is missing), every event
is logged and nothing is sent. Groups can be switched off individually.

On a punishment night ("punishment_night": true at the top level of
night.json, set automatically when debt carries over) the e-stim responses
are harsher: longer irritant, thrust on every 2nd failure, longer thrust for
missed/abandoned sessions, double correction, only a short low glow for a
passed session, more reminders and no treats, the debt tax also at lock-in,
more distraction sessions, no edge and half the bedtime ration. The trainee
can override it with "estim": {"punishment_mode": false}.

Usage (dry run unless --live):
    python3 vk_events.py say --text "Count."             # spoken on the laptop, felt per word
    python3 vk_events.py kit_check                      # C1: count the pulses (N kept in ~/.vk_check.json)
    python3 vk_events.py session_warning                # 2 rings, ~3 min before due
    python3 vk_events.py session_due [--rings 5]        # telephone ring: start now
    python3 vk_events.py session_passed --grade 92
    python3 vk_events.py attempt_failed --session-fails 1 --evening-fails 2
    python3 vk_events.py session_missed
    python3 vk_events.py session_abandoned
    python3 vk_events.py late_start
    python3 vk_events.py redemption_passed
    python3 vk_events.py redemption_failed
    python3 vk_events.py debt_tax --debt-hours 3      # jolts spread over 20-30 min (blocks)
    python3 vk_events.py between_sessions             # maybe a reminder or a treat
    python3 vk_events.py session_started --mode paced --bpm 110 --minutes 20
    python3 vk_events.py session_started --mode distraction --minutes 20
    python3 vk_events.py bedtime --xp 2400 --goal-met --bonus
    python3 vk_events.py lock_in --debt-hours 6     # punishment night: debt tax at lock-in
    python3 vk_events.py pick_mode                  # planner: paced / distraction / none
"""

import argparse
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import xtoys  # noqa: E402
CONFIG = os.environ.get("VK_NIGHT_CONFIG", os.path.join(HERE, "night.json"))

GROUP = {  # which config group each profile belongs to
    "ring": "alerts", "check": "alerts",
    "glow": "rewards", "bedtime": "rewards", "edge": "rewards", "treat": "rewards",
    "verdict": "tension", "jolt": "tension", "reminder": "tension",
    "metronome": "training", "distraction": "training",
    "denial": "punishment", "irritant": "punishment", "thrust": "punishment",
    "correction": "punishment",
}
# Approximate run times (s), used to wait before the next profile in a
# sequence (a new profile stops the one before it).
RUNTIME = {"verdict_fail": 26, "verdict_pass": 25, "denial": 7, "jolt": 3, "reminder": 2,
           "correction": 2}


def load_config():
    try:
        with open(CONFIG) as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    e = cfg.get("estim", {})
    groups = {g: True for g in ("alerts", "rewards", "tension", "training", "punishment")}
    groups.update(e.get("groups", {}))
    harsh = bool(e.get("punishment_mode", cfg.get("punishment_night", False)))
    return bool(e.get("enabled", False)), groups, harsh


class Runner:
    def __init__(self, live):
        self.live = live
        self.enabled, self.groups, self.harsh = load_config()

    def play(self, profile, wait=None, **kw):
        group = GROUP[profile]
        if not self.enabled:
            print(f"SKIPPED  {profile} {kw or ''}(e-stim disabled for tonight)")
            return
        if not self.groups.get(group, True):
            print(f"SKIPPED  {profile} {kw or ''}(group '{group}' disabled)")
            return
        xtoys.send(profile, self.live, **kw)
        if wait and self.live:
            time.sleep(wait)


def pick_mode(harsh):
    """Training-time e-stim for a session: 'paced', 'distraction' or None."""
    roll = random.random()
    if harsh:
        return "distraction" if roll < 0.4 else "paced" if roll < 0.6 else None
    return "paced" if roll < 0.25 else "distraction" if roll < 0.45 else None


def debt_tax(a, r):
    n = max(1, min(8, int(-(-a.debt_hours // 1))))
    window = random.uniform(20, 30) * 60
    times = sorted(random.uniform(0, window) for _ in range(n))
    for i in range(1, n):                          # at least 60 s apart
        times[i] = max(times[i], times[i - 1] + 60)
    print(f"debt tax: {n} jolt(s) over {window / 60:.0f} min at "
          + ", ".join(f"{t / 60:.1f}" for t in times) + " min (pays off nothing)")
    start = time.time()
    for t in times:
        if r.live:
            time.sleep(max(0, start + t - time.time()))
        r.play("jolt")


def handle(event, a, r):
    harsh = r.harsh
    if event == "say":
        # V1: always spoken (the laptop's "VK voice" script) even on an
        # e-stim-off night; the buzz plays only where the e-stim script runs.
        xtoys.send("say", r.live, text=a.text)
    elif event == "kit_check":
        # C1: N pulses; the trainee replies with N within 3 minutes. N is
        # stored for the keyholder (0600 file), never printed.
        n = random.randint(3, 9)
        path = os.path.expanduser("~/.vk_check.json")
        with open(path, "w") as f:
            json.dump({"n": n, "sent": time.time()}, f)
        os.chmod(path, 0o600)
        r.play("check", p1=n)
    elif event == "session_warning":
        r.play("ring", p1=2)                       # heads-up: due in ~3 minutes
    elif event == "session_due":
        # A1 ring: an extra alert when a session is written to the slot. It
        # rings again (shorter) if the session has not started 10 min later.
        r.play("ring", p1=a.rings)
    elif event == "session_passed":
        # Punishment night: only a short, low glow (grade 85 -> 2 min at 20%).
        r.play("verdict", passed=True, p1=85 if harsh else a.grade)
    elif event == "attempt_failed":
        r.play("verdict", passed=False, wait=RUNTIME["verdict_fail"])
        every = 2 if harsh else 3
        if a.evening_fails >= every and a.evening_fails % every == 0:
            r.play("thrust", p1=90)
        else:
            secs = 45 + 20 * (max(1, a.session_fails) - 1)
            r.play("irritant", p1=min(90, round(secs * (1.5 if harsh else 1))))
        # X1 denial (the glow is lost) follows the irritant/thrust when the session ends.
    elif event == "session_ended_with_failures":
        r.play("denial")
    elif event in ("session_missed", "session_abandoned"):
        r.play("thrust", p1=180 if harsh else 120)
    elif event == "late_start":
        r.play("correction", p1=2 if harsh else 1)
    elif event == "redemption_passed":
        r.play("verdict", passed=True, p1=100)     # grade 100 -> 6 min glow
    elif event == "redemption_failed":
        r.play("denial", wait=RUNTIME["denial"])
        r.play("thrust", p1=180)
    elif event == "debt_tax":
        debt_tax(a, r)
    elif event == "lock_in":
        if harsh and a.debt_hours > 0:
            debt_tax(a, r)
        else:
            print("lock-in: no debt tax")
    elif event == "between_sessions":
        roll = random.random()
        if harsh:
            if roll < 0.75:
                r.play("reminder")
            else:
                print("between sessions: nothing this time")
        elif roll < 0.15:
            r.play("treat")
        elif roll < 0.6:
            r.play("reminder")
        else:
            print("between sessions: nothing this time")
    elif event == "pick_mode":
        print("session mode:", pick_mode(harsh) or "none")
    elif event == "session_started":
        if a.mode == "paced":
            r.play("metronome", p1=a.bpm, p3=a.minutes, insistent=a.insistent)
        elif a.mode == "distraction":
            r.play("distraction", p1=a.minutes)
    elif event == "bedtime":
        minutes = 0 if not a.goal_met else min(15, a.xp // 200)
        if a.failed_redemption:
            minutes //= 2
        if harsh:
            minutes //= 2
        if not harsh and (a.bonus or (a.avg_grade or 0) >= 93):
            r.play("edge")                             # ~7.5 min; then the ration below
            if r.live and minutes:
                time.sleep(460)
        if minutes:
            r.play("bedtime", p1=minutes)
        else:
            print("bedtime: no ration earned")
    elif event == "stop":
        xtoys.send("stop", r.live)                     # always allowed, even if disabled
    else:
        raise SystemExit(f"unknown event {event}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("event")
    p.add_argument("--grade", type=float, default=85)
    p.add_argument("--rings", type=int, default=5)
    p.add_argument("--text")
    p.add_argument("--session-fails", type=int, default=1)
    p.add_argument("--evening-fails", type=int, default=1)
    p.add_argument("--debt-hours", type=float, default=0)
    p.add_argument("--mode", choices=["paced", "distraction"])
    p.add_argument("--bpm", type=int, default=110)
    p.add_argument("--minutes", type=int, default=20)
    p.add_argument("--insistent", action="store_true")
    p.add_argument("--xp", type=int, default=0)
    p.add_argument("--goal-met", action="store_true")
    p.add_argument("--bonus", action="store_true")
    p.add_argument("--avg-grade", type=float)
    p.add_argument("--failed-redemption", action="store_true")
    p.add_argument("--live", action="store_true")
    a = p.parse_args()
    r = Runner(a.live)
    print(f"e-stim tonight: {'ON' if r.enabled else 'OFF'}"
          + (" (punishment night)" if r.harsh else "") + "  groups: "
          + ", ".join(g for g, on in r.groups.items() if on))
    handle(a.event, a, r)


if __name__ == "__main__":
    main()
