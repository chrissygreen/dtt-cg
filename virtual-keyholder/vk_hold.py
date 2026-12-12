"""Voice-led stillness hold (SPEC.md 11h, "Stillness").

Madame Orla gives the pose, allows sixty seconds to settle, says "Start"
(the trainee taps the MacroDroid Still tile on), talks through a hold of
a length the trainee never learns, may call a random "Photo", then says
"All done" (tile off). The calendar's vk:moved entries between the two
tile taps are checked afterwards by the keyholder.

    python3 vk_hold.py "Kneel facing the wall, hands behind you" [--min 3 --max 15] [--photo 0.5] [--live]

The trainee's name comes from night.json "name" (git-ignored); without it
she says "pet". Times are recorded in ~/.vk_orders.json "holds" for
grading. Dry run unless --live; a dry run prints timings, never sends.
"""
import argparse
import datetime as dt
import json
import os
import random
import time

import vk_voice

ORDERS = os.path.expanduser("~/.vk_orders.json")


def name():
    return vk_voice.night().get("name") or "pet"


def speak(moment, live, **v):
    v.setdefault("name", name())
    ok = vk_voice.say(moment, live=live, **v)
    print(dt.datetime.now().strftime("%T"), moment, "sent" if ok else "NOT SENT", flush=True)
    return ok


def record(entry):
    try:
        s = json.load(open(ORDERS))
    except (OSError, ValueError):
        s = {}
    s.setdefault("holds", []).append(entry)
    with open(ORDERS, "w") as f:
        json.dump(s, f, indent=1)
    os.chmod(ORDERS, 0o600)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("pose")
    a.add_argument("--min", type=float, default=3, help="minutes")
    a.add_argument("--max", type=float, default=15, help="minutes")
    a.add_argument("--photo", type=float, default=0.4, help="chance of a random Photo call")
    a.add_argument("--live", action="store_true")
    o = a.parse_args()
    r = random.Random()
    length = r.uniform(o.min, o.max) * 60
    sleep = time.sleep if o.live else (lambda s: None)
    # chatter roughly every 45-120 s; a photo call somewhere in the middle third
    chat, t = [], r.uniform(40, 90)
    while t < length - 30:
        chat.append(t)
        t += r.uniform(45, 120)
    photo = r.uniform(length / 3, 2 * length / 3) if r.random() < o.photo else None

    speak("hold_position", o.live, pose=o.pose.rstrip("."))
    sleep(60)
    speak("hold_start", o.live)
    start = time.time() if o.live else 0
    events = sorted([(c, "hold_during") for c in chat] + ([(photo, "hold_photo")] if photo else []))
    elapsed = 0
    for at, moment in events:
        sleep(at - elapsed)
        elapsed = at
        speak(moment, o.live)
    sleep(length - elapsed)
    speak("hold_end", o.live)
    now = dt.datetime.now().astimezone()
    entry = {"pose": o.pose, "start": (now - dt.timedelta(seconds=length)).isoformat(timespec="seconds"),
             "end": now.isoformat(timespec="seconds"), "seconds": round(length),
             "photo_at": round(photo) if photo else None}
    if o.live:
        record(entry)
    else:
        print("DRY RUN", entry)


if __name__ == "__main__":
    main()
