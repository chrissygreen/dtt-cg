"""Virtual keyholder night games (SPEC.md §4c): keyholder moods, pop quizzes,
the debt exchange and streaks.

State is kept in ~/.vk_state.json (VK_STATE to override). The mood is secret
until bedtime: commands print only what the keyholder needs to act on.

    python3 vk_rules.py night-start [--punishment]   # draw the mood, plan quizzes and offers
    python3 vk_rules.py offer --debt-min 240 [--estim]   # the next debt-exchange offer, if any
    python3 vk_rules.py offer-result accepted|declined --cleared 30
    python3 vk_rules.py quiz-result passed|failed|missed
    python3 vk_rules.py night-end clean|broken       # update the streak; prints reward and mood
    python3 vk_rules.py show                          # streak and credits only
    python3 vk_rules.py passed                        # a clean pass: the mark moves up, secretly
    python3 vk_rules.py adj                           # pass_adj for the next session (secret)
"""

import argparse
import datetime as dt
import json
import os
import random
import secrets

STATE = os.environ.get("VK_STATE", os.path.expanduser("~/.vk_state.json"))
MAX_CREDITS = 3

# Mood: the keyholder's secret disposition for the night. It changes odds,
# never the ceilings (sleep, 07:30 cap, 75 minutes of training, intensity caps).
MOODS = {
    "strict":     {"weight": 30, "pass_adj": +2, "gap_scale": 0.8, "quizzes": (1, 2),
                   "offers": (0, 1), "treat_scale": 0.0, "reminder_scale": 1.0},
    "capricious": {"weight": 25, "pass_adj": 0, "gap_scale": 1.0, "quizzes": (0, 2),
                   "offers": (1, 2), "treat_scale": 1.0, "reminder_scale": 1.0},
    "generous":   {"weight": 20, "pass_adj": -2, "gap_scale": 1.2, "quizzes": (0, 1),
                   "offers": (1, 2), "treat_scale": 2.0, "reminder_scale": 0.5},
    "bored":      {"weight": 25, "pass_adj": 0, "gap_scale": 1.3, "quizzes": (2, 3),
                   "offers": (0, 1), "treat_scale": 0.5, "reminder_scale": 2.0},
}
PUNISHMENT_MOODS = ("strict", "capricious", "bored")

# Debt exchange: (minutes of debt cleared, price as [(profile, seconds)]).
# "clamps" is paid in the nipple clamps (vk_orders.py clamps on --proof),
# any other profile in e-stim (only offered on e-stim nights).
EXCHANGE = {
    "strict":     [(20, [("thrust", 180)]), (30, [("irritant", 90), ("thrust", 150)]), (20, [("clamps", 360)])],
    "capricious": [(15, [("thrust", 180)]), (30, [("thrust", 120)]), (60, [("thrust", 120)]),
                   (45, [("irritant", 90), ("thrust", 180)]), (30, [("clamps", 480)])],
    "generous":   [(45, [("thrust", 120)]), (60, [("irritant", 60), ("thrust", 120)]), (45, [("clamps", 300)])],
    "bored":      [(30, [("irritant", 90), ("thrust", 120)]), (30, [("thrust", 180)]), (30, [("clamps", 600)])],
}
EXCHANGE_CAP_MIN = 90        # most debt the exchange can clear in one night
ACCEPT_WINDOW_S = 60         # accept with one stroke on the trainer (a STANDBY run)

# Pop quiz: a short surprise session, 5 rings, start within 2 minutes.
QUIZ = {"window_min": 2, "pass": "+1 bonus credit", "fail_debt": 30, "missed_debt": 30,
        "not_after": "22:00", "clear_of_session_min": 10}

# Streak rewards, by the streak length reached tonight. No reward ever ends
# or shortens a lock.
STREAK_REWARDS = {2: "surprise treat (R4) at bedtime",
                  3: "bedtime ration doubled (max 15 min); +1 bonus credit if e-stim is off",
                  5: "+1 bonus credit"}
STREAK_BEYOND = (7, "+1 bonus credit")  # every clean night from 7 on
P_KNIFE_EDGE = 0.3   # a short graded session at 20:00, before the lock-in photo is accepted
ORDERS = os.environ.get("VK_ORDERS", os.path.expanduser("~/.vk_orders.json"))


def load():
    try:
        with open(STATE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"streak": 0, "best_streak": 0, "credits": 0, "nights": []}


def save(s):
    with open(STATE, "w") as f:
        json.dump(s, f, indent=1)
    os.chmod(STATE, 0o600)


def tonight(s):
    return s.setdefault("tonight", {})


def night_start(a, s):
    seed = secrets.randbits(32)
    r = random.Random(seed)
    pool = PUNISHMENT_MOODS if a.punishment else tuple(MOODS)
    mood = r.choices(pool, [MOODS[m]["weight"] for m in pool])[0]
    m = MOODS[mood]
    s["tonight"] = {"date": dt.date.today().isoformat(), "seed": seed, "mood": mood,
                    "quizzes_left": r.randint(*m["quizzes"]), "offers_left": r.randint(*m["offers"]),
                    "exchanged_min": 0, "events": [], "raised": 0,
                    "knife_edge": r.random() < P_KNIFE_EDGE}
    print(f"mood drawn (secret); quizzes planned: {s['tonight']['quizzes_left']}; "
          f"exchange offers planned: {s['tonight']['offers_left']}")
    if s["tonight"]["knife_edge"]:
        print("KNIFE EDGE: a --quiz session at 20:00 before the lock-in photo is accepted; fail +30 min")
    print("planner: pass_adj", m["pass_adj"], "gap_scale", m["gap_scale"],
          "treat_scale", m["treat_scale"], "reminder_scale", m["reminder_scale"])


WORDS = {30: "thirty seconds", 45: "forty-five seconds", 60: "one minute", 90: "ninety seconds",
         120: "two minutes", 150: "two and a half minutes", 180: "three minutes",
         300: "five minutes", 360: "six minutes", 480: "eight minutes", 600: "ten minutes"}
NAMES = {"thrust": "thrust", "irritant": "the irritant", "clamps": "the clamps"}


def price_words(price):
    return " and then ".join(f"{WORDS.get(v, f'{v} seconds')} of {NAMES.get(p, p)}" for p, v in price)


def offer(a, s):
    t = tonight(s)
    left = EXCHANGE_CAP_MIN - t.get("exchanged_min", 0)
    if t.get("offers_left", 0) <= 0 or a.debt_min <= 0 or left <= 0:
        print("no offer")
        return
    r = random.Random(t["seed"] + t["offers_left"])
    options = EXCHANGE[t["mood"]]
    if not a.estim:
        options = [o for o in options if all(p == "clamps" for p, _ in o[1])]
    if not options:
        print("no offer")
        return
    cleared, price = r.choice(options)
    cleared = min(cleared, left, a.debt_min)
    t["offers_left"] -= 1
    t["pending_offer"] = {"cleared": cleared, "price": price}
    print(f"OFFER clear {cleared} min of debt for: "
          + " then ".join(f"{p} {v}s" for p, v in price)
          + f". Accept with one stroke within {ACCEPT_WINDOW_S} s.")
    print(f'voice: vk_events.py exchange_offer --var cleared={cleared} --var "price={price_words(price)}"')


def offer_result(a, s):
    t = tonight(s)
    o = t.pop("pending_offer", None)
    if not o:
        raise SystemExit("no pending offer")
    if a.result == "accepted":
        t["exchanged_min"] = t.get("exchanged_min", 0) + o["cleared"]
        print(f"debt -{o['cleared']} min once the price has been paid: "
              + "; ".join(f"vk_orders clamps on --proof --speak --minutes {v // 60}" if p == "clamps"
                          else f"vk_events {p} p1={v}" for p, v in o["price"]))
    t["events"].append({"offer": o, "result": a.result})
    print(f"offer {a.result}")


def quiz_result(a, s):
    t = tonight(s)
    t["quizzes_left"] = max(0, t.get("quizzes_left", 0) - 1)
    t["events"].append({"quiz": a.result})
    if a.result == "passed":
        s["credits"] = min(MAX_CREDITS, s.get("credits", 0) + 1)
        print(f"quiz passed: +1 bonus credit ({s['credits']} banked)")
    else:
        print(f"quiz {a.result}: +{QUIZ['fail_debt'] if a.result == 'failed' else QUIZ['missed_debt']} min debt")


def night_end(a, s):
    t = s.get("tonight", {})
    if a.result == "clean":
        s["streak"] = s.get("streak", 0) + 1
        s["best_streak"] = max(s.get("best_streak", 0), s["streak"])
        n = s["streak"]
        reward = STREAK_REWARDS.get(n) or (STREAK_BEYOND[1] if n >= STREAK_BEYOND[0] else None)
        if reward and "credit" in reward:
            s["credits"] = min(MAX_CREDITS, s.get("credits", 0) + 1)
        print(f"streak {n} (best {s['best_streak']})" + (f": {reward}" if reward else ""))
    else:
        print(f"streak broken at {s.get('streak', 0)}")
        s["streak"] = 0
    if t:
        print(f"tonight's mood was: {t.get('mood')}")
        s.setdefault("nights", []).append({k: v for k, v in t.items() if k != "seed"})
        s.pop("tonight", None)


def passed(a, s):
    t = tonight(s)
    t["raised"] = t.get("raised", 0) + 1
    print("mark raised (secret)")


def adj(a, s):
    """The next session's --pass-adj: mood + raised after passes + the
    ratchet (one per failed attempt, from the mirror ledger)."""
    t = tonight(s)
    try:
        tally = json.load(open(ORDERS)).get("night", {}).get("tally", 0)
    except (OSError, ValueError):
        tally = 0
    mood = MOODS.get(t.get("mood"), {}).get("pass_adj", 0)
    print(min(mood + t.get("raised", 0) + tally, 6))


def show(a, s):
    print(f"streak {s.get('streak', 0)} (best {s.get('best_streak', 0)}), credits {s.get('credits', 0)}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    ns = sub.add_parser("night-start")
    ns.add_argument("--punishment", action="store_true")
    of = sub.add_parser("offer")
    of.add_argument("--debt-min", type=int, required=True)
    of.add_argument("--estim", action="store_true", help="e-stim is on tonight (else clamp prices only)")
    orr = sub.add_parser("offer-result")
    orr.add_argument("result", choices=["accepted", "declined"])
    qr = sub.add_parser("quiz-result")
    qr.add_argument("result", choices=["passed", "failed", "missed"])
    ne = sub.add_parser("night-end")
    ne.add_argument("result", choices=["clean", "broken"])
    sub.add_parser("show")
    sub.add_parser("passed")
    sub.add_parser("adj")
    a = p.parse_args()
    s = load()
    {"night-start": night_start, "offer": offer, "offer-result": offer_result,
     "quiz-result": quiz_result, "night-end": night_end, "show": show,
     "passed": passed, "adj": adj}[a.cmd](a, s)
    save(s)


if __name__ == "__main__":
    main()
