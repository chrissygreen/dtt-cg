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
    python3 vk_events.py speak --text "Count."           # spoken on the laptop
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
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import xtoys  # noqa: E402
import vk_voice  # noqa: E402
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
            return False
        if not self.groups.get(group, True):
            print(f"SKIPPED  {profile} {kw or ''}(group '{group}' disabled)")
            return False
        ok = xtoys.send(profile, self.live, **kw)
        if ok and wait and self.live:
            time.sleep(wait)
        return ok

    def say(self, moment, **values):
        """Speak a line on the laptop (independent of the e-stim switch)."""
        return vk_voice.say(moment, self.live, **values)

    def sleep(self, s):
        if self.live:
            time.sleep(s)

    def punish(self, profile, seconds, **kw):
        """Punishment with the voice: a line as it starts, a taunt partway
        (runs of 40 s or more) and a line as it ends."""
        self.say("punish_start")
        if not self.play(profile, p1=seconds, **kw):
            return
        if seconds >= 40:
            self.sleep(seconds * random.uniform(0.4, 0.6))
            self.say("punish_mid")
            self.sleep(max(0, seconds * 0.5))
        else:
            self.sleep(seconds)
        self.say("punish_end")

    def reward(self, profile, seconds, **kw):
        """Reward e-stim with a line at the start and sometimes one partway."""
        if not self.play(profile, **kw):
            return
        self.say("reward_start")
        if seconds >= 90 and random.random() < 0.6:
            self.sleep(seconds * random.uniform(0.4, 0.7))
            self.say("reward_mid")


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


# Events that only speak a line (the voice moment has the same name).
VOICE_ONLY = {"kit_check_correct", "kit_check_wrong", "kit_check_failed", "kit_off_ack", "kit_on_ack",
              "quiz_start", "quiz_passed", "quiz_failed", "quiz_missed", "exchange_offer",
              "exchange_accepted", "exchange_declined", "redemption_start", "done_for_tonight",
              "segment_good", "segment_weak", "paced_order", "distraction_tease", "streak_up",
              "streak_broken", "emergency_unlock", "mood_reveal", "wardrobe", "between_tease",
              "throat_hold", "throat_tease", "throat_good", "throat_weak", "throat_pace",
              "inspection_passed", "inspection_failed", "inspection_missed", "not_safe_ack",
              "skirt_on_order", "skirt_off_order", "nipple_play", "clamps_tug"}


def glow_seconds(grade):
    return 60 * max(2, min(6, 2 + (grade - 85) * 0.27))


def sealed():
    try:
        return json.load(open(os.environ.get("VK_STATE", os.path.expanduser("~/.vk_state.json"))))\
            .get("tonight", {}).get("mods", {}).get("sealed", False)
    except (OSError, ValueError):
        return False


def handle(event, a, r):
    harsh = r.harsh
    if event in ("session_passed", "attempt_failed", "segment_good", "segment_weak") and sealed():
        # Sealed night: the result is recorded, revealed (with its debt) at the debrief.
        r.say("sealed")
        return
    v = dict(x.split("=", 1) for x in a.var)
    if event in VOICE_ONLY:
        r.say(event, **v)
    elif event == "speak":
        # Free text, spoken as written.
        xtoys.send("speak", r.live, text=a.text)
    elif event == "kit_check":
        # C1: N pulses; the trainee replies with N within 3 minutes. N is
        # stored for the keyholder (0600 file), never printed.
        n = random.randint(3, 9)
        path = os.path.expanduser("~/.vk_check.json")
        with open(path, "w") as f:
            json.dump({"n": n, "sent": time.time()}, f)
        os.chmod(path, 0o600)
        if r.enabled:
            r.say("kit_check_intro")
        r.play("check", p1=n)
    elif event == "session_warning":
        r.say("warning")
        r.play("ring", p1=2)                       # heads-up: due in ~3 minutes
    elif event == "session_due":
        # A1 ring: 5 rings when the session can be started; 3 more ("last
        # call") if it has not started 10 minutes later.
        r.say("last_call" if a.rings <= 3 else "start_now")
        r.play("ring", p1=a.rings)
    elif event == "session_passed":
        # Punishment night: only a short, low glow (grade 85 -> 2 min at 20%).
        grade = 85 if harsh else a.grade
        r.say("session_passed")
        r.reward("verdict", 20 + glow_seconds(grade), passed=True, p1=grade)
    elif event == "attempt_failed":
        r.say("attempt_failed")
        if r.live and random.random() < 0.35:          # clamps for the punishment (caps in vk_orders)
            subprocess.run([sys.executable, os.path.join(HERE, "vk_orders.py"), "clamps", "on",
                            "--proof", "--speak", "--minutes", "6"], capture_output=True, timeout=60)
        if r.live:                                     # the mirror ledger: one more mark
            subprocess.run([sys.executable, os.path.join(HERE, "vk_orders.py"), "tally", "--speak"],
                           capture_output=True, timeout=60)
        r.play("verdict", passed=False, wait=RUNTIME["verdict_fail"])
        every = 2 if harsh else 3
        if a.evening_fails >= every and a.evening_fails % every == 0:
            r.punish("thrust", 90)
        else:
            secs = 45 + 20 * (max(1, a.session_fails) - 1)
            r.punish("irritant", min(90, round(secs * (1.5 if harsh else 1))))
        # X1 denial (the glow is lost) follows when the session ends.
    elif event == "session_ended_with_failures":
        r.say("session_ended_failures")
        r.play("denial")
    elif event in ("session_missed", "session_abandoned"):
        r.say(event)
        r.punish("thrust", 180 if harsh else 120)
    elif event == "late_start":
        r.say("late_start")
        r.play("correction", p1=2 if harsh else 1)
    elif event == "redemption_passed":
        r.say("redemption_passed")
        r.reward("verdict", 20 + 360, passed=True, p1=100)   # grade 100 -> 6 min glow
    elif event == "redemption_failed":
        r.say("redemption_failed")
        r.play("denial", wait=RUNTIME["denial"])
        r.punish("thrust", 180)
    elif event == "debt_tax":
        r.say("debt_tax")
        debt_tax(a, r)
    elif event == "lock_in":
        r.say("lock_in_punishment" if harsh else "lock_in")
        if harsh and a.debt_hours > 0:
            r.sleep(10)
            r.say("debt_tax")
            debt_tax(a, r)
        else:
            print("lock-in: no debt tax")
    elif event == "between_sessions":
        roll = random.random()
        if harsh:
            if roll < 0.75:
                r.play("reminder")
            else:
                print("between sessions: no e-stim this time")
        elif roll < 0.15:
            r.reward("treat", 90)
        elif roll < 0.6:
            r.play("reminder")
        else:
            print("between sessions: no e-stim this time")
        if random.random() < 0.6:
            r.sleep(3)
            r.say("between_tease")
    elif event == "pick_mode":
        print("session mode:", pick_mode(harsh) or "none")
    elif event == "session_started":
        if a.mode == "paced":
            r.play("metronome", p1=a.bpm, p3=a.minutes, insistent=a.insistent)
            r.say("paced_order")
        elif a.mode == "distraction":
            r.play("distraction", p1=a.minutes)
            r.say("distraction_tease")
    elif event == "bedtime":
        r.say("done_for_tonight")
        minutes = 0 if not a.goal_met else min(15, a.xp // 200)
        if a.failed_redemption:
            minutes //= 2
        if harsh:
            minutes //= 2
        if a.ration_double:
            minutes = min(15, minutes * 2)
        if not harsh and (a.bonus or (a.avg_grade or 0) >= 93):
            r.reward("edge", 460)                      # ~7.5 min; then the ration below
            if r.live and minutes:
                time.sleep(460)
        if minutes:
            r.reward("bedtime", minutes * 60, p1=minutes)
        else:
            print("bedtime: no ration earned")
        r.sleep(5)
        r.say("mood_reveal")
        r.sleep(4)
        r.say("bedtime")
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
    p.add_argument("--ration-double", action="store_true", help="streak reward")
    p.add_argument("--var", action="append", default=[], help="voice placeholder, e.g. cleared=30")
    p.add_argument("--live", action="store_true")
    a = p.parse_args()
    r = Runner(a.live)
    print(f"e-stim tonight: {'ON' if r.enabled else 'OFF'}"
          + (" (punishment night)" if r.harsh else "") + "  groups: "
          + ", ".join(g for g, on in r.groups.items() if on))
    handle(a.event, a, r)


if __name__ == "__main__":
    main()
