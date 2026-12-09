"""Virtual keyholder: watch the trainer so the trainee never has to report in.

Runs in the background during a training night and exits with one line when
the keyholder needs to act (SPEC.md §5, template states):

    python3 vk_watch.py arm --at 20:37 --session S.json --standby STANDBY.json
        Rings a heads-up (A1, 2 rings) 3 minutes before the due time, then at
        the due time writes the session into VK slot, rings (5 rings), prints
        ARMED and exits (the keyholder then alerts the trainee and starts
        `watch`).

    python3 vk_watch.py watch --armed-at ISO --session S.json --standby STANDBY.json
        Polls GET /dtt/sessions every 15 s. When a new run of the session
        starts it writes STANDBY straight away (rule 4) and prints STARTED,
        then waits for every segment's result and prints COMPLETE. Prints
        MISSED (no start within 20 min, or --window; STANDBY written) or ABANDONED (no
        complete results by planned length + 10 min). Rings again (3 rings)
        if the session has not started 10 minutes after it was written.
        While the run is going it speaks a verdict on about one graded
        segment in three, and with --mode paced|distraction an order or a
        tease every 3-6 minutes.

    python3 vk_watch.py replay --session S.json [--double]
        Instant replay after a failed run: writes the same session again,
        rings and says "Again."; then `watch --window 2`.

    python3 vk_watch.py fake-bedtime --session S.json --done DONE.json
        "Done for tonight", then a short session 8-12 minutes later.

    python3 vk_watch.py drill [--seconds 120]
        False alarm: rings as if a session were due (STANDBY still loaded);
        one stroke within the window prints READY, else MISSED (+15 min).

    python3 vk_watch.py offer [--seconds 60]
        Debt exchange: prints ACCEPTED if a one-stroke STANDBY run starts
        within the window, otherwise DECLINED.

Nothing about the session's contents is printed: only ids, times and states.
The R+D token is added by the session's network proxy.
"""

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
API = "https://dashboard.researchanddesire.com/api/v1"
SLOT = 62758
TZ = ZoneInfo("Europe/London")
RESPONSE_WINDOW = dt.timedelta(minutes=20)   # --window overrides (pop quiz: 2)
GRACE = dt.timedelta(minutes=10)


def now():
    return dt.datetime.now(dt.timezone.utc)


def say(msg):
    print(f"{now().astimezone(TZ):%H:%M:%S} {msg}", flush=True)


def api(method, path, body=None):
    cmd = ["curl", "-sS", "--max-time", "30", "-X", method, API + path]
    if body is not None:
        cmd += ["-H", "Content-Type: application/json", "--data-binary", "@-"]
    for attempt in range(4):
        r = subprocess.run(cmd, input=json.dumps(body) if body is not None else None,
                           capture_output=True, text=True)
        try:
            data = json.loads(r.stdout)
            if data.get("ok", True):
                return data
        except ValueError:
            pass
        time.sleep(5 * (attempt + 1))
    say(f"API ERROR {method} {path}")
    return None


DRY = False


def write_slot(path, label):
    with open(path) as f:
        tpl = json.load(f)
    if DRY:
        say(f"{label} (dry run, not written)")
        return True
    ok = api("PATCH", f"/dtt/templates/{SLOT}", tpl) is not None
    say(f"{label} {'written' if ok else 'NOT WRITTEN'}")
    return ok


def ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def is_state_run(rec):
    """A STANDBY/DONE run: one segment of a single rep."""
    segs = rec.get("TrainerSegment") or []
    return len(segs) == 1 and segs[0].get("repsTarget") == 1


def new_runs(since):
    d = api("GET", "/dtt/sessions?limit=5")
    if d is None:
        return None
    recs = d["data"]["data"]
    return [r for r in recs if r.get("settings_id") == SLOT and ts(r["created_at"]) > since]


def alert(event, *args):
    """E-stim ring via vk_events (it checks night.json: nothing is sent on an
    e-stim-off night). Never blocks the watcher for long."""
    if DRY:
        say(f"ALERT {event} (dry run, not sent)")
        return
    try:
        r = subprocess.run([sys.executable, os.path.join(HERE, "vk_events.py"), event, *args, "--live"],
                           capture_output=True, text=True, timeout=60)
        out = (r.stdout.strip().splitlines() or ["?"])[-1]
        say(f"ALERT {event}: " + out)
        if "disabled" in out and event in SPOKEN_CUES:     # no rings tonight: the cue is spoken instead
            import time as _t
            import xtoys as _x
            # Twice, 8 s apart, blocking: a new XToys speak cuts off the one
            # playing, so nothing else may talk over the cue (9 Dec: unheard).
            for _ in range(2):
                _x.send("speak", True, text=SPOKEN_CUES[event])
                _t.sleep(8)
            say(f"CUE spoken: {event}")
    except (OSError, subprocess.TimeoutExpired):
        say(f"ALERT {event}: failed")


START_GRACE_MIN = 4        # after the window, before a no-show is called missed
STROKE_GRACE_MIN = 6       # more once the standby stroke shows the trainee has started
REPEAT_CUE_MIN = (2, 5, 9) # start cue repeated while nothing has started

SPOKEN_CUES = {"session_warning": "Heads up, girl. The trainer is about to load. Get into position.",
               "session_due": "Now. The trainer is loaded. Start. Start now."}


def background(event, *args):
    """Fire a vk_events event without waiting (mid-session voice lines)."""
    if DRY:
        say(f"VOICE {event} (dry run, not sent)")
        return
    subprocess.Popen([sys.executable, os.path.join(HERE, "vk_events.py"), event, *args, "--live"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    say(f"VOICE {event}")


def clamps(action, *args):
    """Nipple clamps via vk_orders (it checks the kit, caps and times)."""
    if DRY:
        say(f"CLAMPS {action} (dry run)")
        return
    r = subprocess.run([sys.executable, os.path.join(HERE, "vk_orders.py"), "clamps", action, *args],
                       capture_output=True, text=True, timeout=60)
    say(f"CLAMPS {action}: " + ((r.stdout or r.stderr).strip().splitlines() or ["?"])[0])


P_CLAMPS_SESSION = 0.35   # clamps ordered on with the heads-up, off when the run ends
P_FEET_SESSION = 0.25     # heels off with the heads-up (tiptoes or a lowered trainer)
P_SHORT_NOTICE = 0.25     # a 1-minute heads-up instead of 3
P_SKIRT_BET = 0.2         # the skirt staked on this session (once a night; vk_orders refuses repeats)
# vk_night.py sets these: the companion reacts to every segment itself, and
# twists it has scheduled for this session's heads-up are forced on.
COMPANION = os.environ.get("VK_COMPANION") == "1"
FORCE = set(filter(None, os.environ.get("VK_FORCE_TWISTS", "").split(",")))


def feet(action, *args):
    if DRY:
        say(f"FEET {action} (dry run)")
        return
    r = subprocess.run([sys.executable, os.path.join(HERE, "vk_orders.py"), "feet", action, *args],
                       capture_output=True, text=True, timeout=60)
    say(f"FEET {action}: " + ((r.stdout or r.stderr).strip().splitlines() or ["?"])[0])
    return r.stdout


def mods():
    try:
        return json.load(open(os.environ.get("VK_STATE", os.path.expanduser("~/.vk_state.json"))))\
            .get("tonight", {}).get("mods", {})
    except (OSError, ValueError):
        return {}


def sleep_until(when):
    while (left := (when - dt.datetime.now(TZ)).total_seconds()) > 0:
        time.sleep(min(left, 30))


def cmd_replay(a):
    """Instant replay after a failed run: the same session goes straight
    back in, rings and a spoken order, and it must be started within the
    window (default 2 minutes) or it is MISSED (+30 min). Prints ARMED with
    the time for `watch --armed-at`."""
    if write_slot(a.session, "SESSION"):
        key = "replay_double" if a.double else "replay"
        background("speak", "--text", __import__("random").choice(
            json.load(open(os.path.join(HERE, "phrases.json")))["moments"][key]["any"]))
        alert("session_due", "--rings", "3")
        say(f"ARMED at {now().isoformat()}")
    else:
        sys.exit(1)


def cmd_fake_bedtime(a):
    """Fake bedtime: "Done for tonight" on the trainer and in the voice,
    then after 8-12 minutes a short final session rings with no heads-up.
    Must end by 22:30, so it refuses after 22:10."""
    rnd = __import__("random").Random()
    if dt.datetime.now(TZ).time() >= dt.time(22, 10):
        sys.exit("too late for a fake bedtime")
    write_slot(a.done, "DONE")
    background("done_for_tonight")
    wait = min(rnd.randint(480, 720), max(60, (dt.datetime.now(TZ).replace(hour=22, minute=15)
                                               - dt.datetime.now(TZ)).total_seconds()))
    time.sleep(wait)
    if write_slot(a.session, "SESSION"):
        background("speak", "--text", rnd.choice(
            json.load(open(os.path.join(HERE, "phrases.json")))["moments"]["fake_bedtime"]["any"]))
        alert("session_due")
        say(f"ARMED at {now().isoformat()}")
    else:
        sys.exit(1)


def cmd_arm(a):
    if a.at == "now":
        due, a.warn_min = dt.datetime.now(TZ), 0
    else:
        hh, mm = map(int, a.at.split(":"))
        due = dt.datetime.now(TZ).replace(hour=hh, minute=mm, second=0, microsecond=0)
    md = mods()
    if a.warn_min >= 3 and __import__("random").random() < md.get("p_short", P_SHORT_NOTICE):
        a.warn_min = 1                                # short notice
    if a.warn_min > 0:
        sleep_until(due - dt.timedelta(minutes=a.warn_min))
        alert("session_warning")                      # A1, 2 rings: get ready
        flagged = (not DRY) and subprocess.run(
            [sys.executable, os.path.join(HERE, "vk_orders.py"), "clamps", "on", "--if-flagged",
             "--proof", "--speak", "--minutes", "10"], capture_output=True, timeout=60).returncode == 0
        if flagged:
            say("CLAMPS on: the ledger bites")
        elif "clamps" in FORCE or __import__("random").random() < P_CLAMPS_SESSION:
            clamps("on", "--proof", "--speak", "--minutes", "10")
        if "feet" in FORCE:                           # trainee prefers heels on (9 Dec): forced only
            feet("off", "--speak")
        if "hands" in FORCE and not DRY:              # trainee's informed choice (9 Dec): tied behind, own quick-release
            say("WRISTS tied behind back")
            subprocess.run([sys.executable, "-c", "import xtoys; xtoys.send('speak', True, text="
                            "'This session you train with your wrists tied behind your back. Your own quick-release knot, "
                            "one that you can slip alone. Scissors within reach. Then the trainer, and nothing but your throat.')"],
                           cwd=HERE, capture_output=True, timeout=60)
        if "window" in FORCE and not DRY:             # lights already off for training; nets stay closed
            say("WINDOW open")
            subprocess.run([sys.executable, "-c", "import xtoys; xtoys.send('speak', True, text="
                            "'Lights off, as always. Tonight the curtains open too. Nets closed. "
                            "You train with the street on the other side of the glass.')"],
                           cwd=HERE, capture_output=True, timeout=60)
        if ("bet" in FORCE or __import__("random").random() < md.get("p_bet", P_SKIRT_BET)) and not DRY:
            r = subprocess.run([sys.executable, os.path.join(HERE, "vk_orders.py"), "bet", "open", "--speak"],
                               capture_output=True, text=True, timeout=60)
            say("SKIRT BET " + ("open" if r.returncode == 0 else "not open"))
    sleep_until(due)
    if write_slot(a.session, "SESSION"):
        alert("session_due")                          # A1, 5 rings: start now
        say(f"ARMED at {now().isoformat()}")
    else:
        sys.exit(1)


def feet_back(a):
    """Heels back on after a heels-off session."""
    try:
        n = json.load(open(os.environ.get("VK_ORDERS", os.path.expanduser("~/.vk_orders.json")))).get("night", {})
    except (OSError, ValueError):
        return
    if n.get("footwear_on") is False:
        feet("on", "--speak")


def cmd_watch(a):
    with open(a.session) as f:
        segs = json.load(f)["Segment"]
    expected = len(segs)
    kinds = [s.get("type") for s in segs]
    with open(a.session + ".meta.json") as f:
        meta = json.load(f)
    planned = dt.timedelta(seconds=meta.get("planned_seconds", 1800))
    marks = {t["order"]: t["threshold"] for t in meta.get("thresholds", [])}
    judged, replays, held = set(), set(), set()
    sealed = mods().get("sealed", False)     # sealed night: no verdicts until the debrief
    next_line = None        # paced/distraction: next spoken order or tease
    rnd = __import__("random").Random()
    armed = ts(a.armed_at)
    run_id, started, standby_done = None, None, False
    seen_early = set()
    repeats = 0
    while True:
        runs = new_runs(armed)
        if runs is not None:
            for r in sorted(runs, key=lambda r: r["created_at"]):
                if is_state_run(r):
                    if r["id"] not in seen_early:
                        seen_early.add(r["id"])
                        say(f"state run {r['id']} (not counted)")
                    continue
                if run_id is None and len(r.get("TrainerSegment") or []) <= expected:
                    run_id, started = r["id"], ts(r["created_at"])
                    # Watcher (re)started mid-run: no burst of verdicts for
                    # segments that finished before it was watching.
                    judged.update(s.get("order") for s in r.get("TrainerSegment") or [])
                    held.update(s.get("order") for s in r.get("TrainerSegment") or [])
                    say(f"STARTED run {run_id} at {started.astimezone(TZ):%H:%M:%S}")
                elif (r["id"] != run_id and run_id is not None and r["id"] not in replays
                      and len(r.get("TrainerSegment") or []) > 1):
                    replays.add(r["id"])
                    say(f"REPLAY run {r['id']} (not counted)")
            if run_id is not None and not standby_done:
                standby_done = write_slot(a.standby, "STANDBY")
            cur = next((r for r in runs if r["id"] == run_id), None)
            # Mid-session verdicts: about one graded segment in three gets a
            # spoken "good" or "weak" as soon as its result arrives.
            for seg in (cur or {}).get("TrainerSegment") or []:
                o = seg.get("order")
                if o is not None and o not in held and o + 1 < len(kinds) and kinds[o + 1] == "endurance":
                    held.add(o)
                    if rnd.random() < 0.5 and not COMPANION:
                        background("throat_hold")      # the next segment is a hold
                if o in marks and o not in judged:
                    judged.add(o)
                    if rnd.random() < 1 / 3 and not sealed and not COMPANION:
                        good = (seg.get("percentGrade") or 0) >= marks[o]
                        background("segment_good" if good else "segment_weak")
            if cur and a.mode:
                t = now()
                if next_line is None:
                    next_line = t + dt.timedelta(seconds=rnd.uniform(120, 240))
                elif t >= next_line:
                    background("paced_order" if a.mode == "paced" else "distraction_tease")
                    next_line = t + dt.timedelta(seconds=rnd.uniform(180, 360))
            if cur and len(cur.get("TrainerSegment") or []) >= expected:
                say(f"COMPLETE run {run_id}")
                clamps("off", "--speak")
                feet_back(a)
                return
        t = now()
        # A run only shows in the API once its first segment has uploaded, a
        # minute or two after the start (9 Dec: a 23:00:07 start was called
        # missed at 23:00:23). So: 3 min of grace after the window, and 6 more
        # once the standby stroke shows the trainee has started.
        window = dt.timedelta(minutes=a.window + START_GRACE_MIN + (STROKE_GRACE_MIN if seen_early else 0))
        if run_id is None:
            for k, mins in enumerate(REPEAT_CUE_MIN):     # not started yet: repeat the start cue
                if k >= repeats and t > armed + dt.timedelta(minutes=mins) and t < armed + dt.timedelta(minutes=a.window):
                    repeats = k + 1
                    alert("session_due", "--rings", "3")
        if run_id is None and t > armed + window:
            write_slot(a.standby, "STANDBY")
            say("MISSED")
            return
        if run_id is not None and t > started + planned + GRACE:
            say(f"ABANDONED run {run_id}")
            clamps("off", "--speak")
            feet_back(a)
            return
        time.sleep(a.poll)


def stroke_within(seconds, poll):
    """True if a STANDBY run's single rep arrives within seconds from now."""
    since = now()
    end = since + dt.timedelta(seconds=seconds)
    while now() < end:
        runs = new_runs(since - dt.timedelta(hours=6)) or []
        if any(is_state_run(r) and ts(r["TrainerSegment"][0]["createdAt"]) > since for r in runs):
            return True
        time.sleep(poll)
    return False


def cmd_drill(a):
    """False alarm: rings as if a session were due, with STANDBY still
    loaded. One stroke within the window proves readiness (READY);
    otherwise MISSED and 15 minutes of debt."""
    alert("session_due", "--rings", "3")
    if stroke_within(a.seconds, a.poll):
        say("READY")
        background("speak", "--text", "Good. Just checking. That one wasn't real.")
    else:
        say("MISSED")
        if not DRY:
            subprocess.run([sys.executable, os.path.join(HERE, "vk_orders.py"), "add-debt", "15", "drill missed"],
                           capture_output=True, timeout=60)


def cmd_offer(a):
    """Debt exchange (SPEC.md §4c): one stroke in STANDBY within the window
    accepts. Prints ACCEPTED or DECLINED."""
    # The waiting STANDBY run's record was created when the trainer fetched
    # it, before the offer, so look for its single rep's result arriving now.
    since = now()
    end = since + dt.timedelta(seconds=a.seconds)
    while now() < end:
        runs = new_runs(since - dt.timedelta(hours=6)) or []
        if any(is_state_run(r) and ts(r["TrainerSegment"][0]["createdAt"]) > since for r in runs):
            say("ACCEPTED")
            return
        time.sleep(a.poll)
    say("DECLINED")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    pa = sub.add_parser("arm")
    pa.add_argument("--at", required=True, help="HH:MM Europe/London, or now (no heads-up)")
    pa.add_argument("--warn-min", type=float, default=3, help="heads-up ring this many minutes before (0 = none)")
    pw = sub.add_parser("watch")
    pw.add_argument("--armed-at", required=True, help="ISO time the session was written")
    pw.add_argument("--poll", type=int, default=15)
    pw.add_argument("--mode", choices=["paced", "distraction"], help="speak orders/teases during it")
    pw.add_argument("--window", type=float, default=RESPONSE_WINDOW.total_seconds() / 60,
                    help="minutes to start before MISSED (pop quiz: 2)")
    po = sub.add_parser("offer", help="wait for a one-stroke acceptance (a STANDBY run)")
    po.add_argument("--seconds", type=int, default=60)
    po.add_argument("--poll", type=int, default=5)
    pr = sub.add_parser("replay", help="the same session again at once (then watch --window 2)")
    pr.add_argument("--double", action="store_true", help="double or nothing: pass -30 min, fail +30")
    pf = sub.add_parser("fake-bedtime", help="DONE shown, then a short session 8-12 min later")
    pf.add_argument("--session", required=True)
    pf.add_argument("--done", required=True)
    pd = sub.add_parser("drill", help="false alarm: one stroke within --seconds proves readiness")
    pd.add_argument("--seconds", type=int, default=120)
    pd.add_argument("--poll", type=int, default=5)
    for s in (pa, pw, pr):
        s.add_argument("--session", required=True)
        s.add_argument("--standby", required=(s is not pr))
    for s in (pa, pw, po, pd, pr, pf):
        s.add_argument("--dry-run", action="store_true", help="never write VK slot")
    a = p.parse_args()
    global DRY
    DRY = a.dry_run
    {"arm": cmd_arm, "watch": cmd_watch, "offer": cmd_offer, "drill": cmd_drill,
     "replay": cmd_replay, "fake-bedtime": cmd_fake_bedtime}[a.cmd](a)


if __name__ == "__main__":
    main()
