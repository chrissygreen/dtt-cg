# Virtual Keyholder — Design Spec (draft 3)

A service that acts as the trainee's keyholder every night: it locks the
Lockbox (LKBX), plans Deepthroat Trainer (DTT) sessions one at a time from the
previous results, wakes the trainee when a session is due, keeps a hidden
goal and a hidden debt, and decides each morning whether the trainee is
released or faces a punishment session.

Stock firmware on every device. All value is in the orchestration, which runs
on the R+D Dashboard API plus a phone alarm. E-stim (DG-Lab Coyote 3) is a
later iteration (§11).

## 0. Current rules (v2, from Tuesday 8 December 2026)

These override anything below that disagrees. Aim: **a balance of enjoyment
and challenge**, with little impact on sleep.

**Training nights:** every evening spanned by a marker event on the
trainee's calendar (§11e; no weekday or weekly limit). Other nights: no
lock, no training, no checks.

| Time | What happens |
|---|---|
| 20:00 | Lock-in (every training night, punishment nights included). The lock is set to end at 06:00 (07:30 on a punishment night); the extension is sent straight away, while the box is online |
| 20:00–22:30 | Training. **2–3 sessions, about 60–75 minutes of training in total**, at random times within the evening. The hidden goal is set so it can be met within that |
| ~22:00 | If there is debt, the **last session of the evening is the redemption** (long-ish, achievable, high pass marks). Passed → all debt cleared |
| By 22:30 | Training finished. "Done for tonight". **Nothing overnight: no alarms, no wake-ups** |
| Failed or skipped redemption (decided by ~22:30) | The lock is extended straight away to the **07:30 cap**; the **debt doubles** and carries over; the next training night is a **punishment night** (20:00 lock-in as usual, harder goal within the same 75-minute cap, lock held to the 07:30 cap overnight) |
| 06:00 / 07:30 | The lock ends by itself. No morning session |

**Difficulty:**
- Aim for average grades of **85–90%** (fewer failures; the challenge comes
  from variety, surprises and the occasional hard segment).
- **Freeform:** normally 60 s at **100–120 strokes per minute**; faster than
  120 only rarely (at most 1 Freeform segment in 6). Remember its stroke
  threshold rises during the segment (§12a).
- **Endurance:** normally **60–120 s** holds; longer holds only rarely (at most
  1 Endurance segment in 6). Long holds are manageable but dull.
- Keep sessions varied: Repetition and Bounce carry most of the volume;
  surprises, decoy nights and bonus credits stay, to keep it enjoyable.

**Why:** night 1 (1–2 Dec) needed 5 sessions (~2 hours), an early-morning
redemption and a lock to 07:30, which was too demanding to repeat weekly.

## 1. Decisions

| Topic | Decision |
|---|---|
| Firmware | Stock firmware on trainer and Lockbox |
| Accounts | One account (the trainee's). No keyholder account |
| Lock type | Self-lock, started by the service |
| Lockout | Must not rely on honour. Give Up Control is the intended mechanism; its effect on API tokens is still to be tested (§13) |
| Nightly cycle | Lock from 20:00 to 06:00 Europe/London (07:30 on punishment nights); training 20:00–22:30 only (§0) |
| Goal | Hidden, randomised each night |
| Number of sessions | Hidden; capped at 2–3 sessions / ~60–75 min of training per night (§0) |
| Planning | On the fly: each session is planned from the previous results |
| Gaps between sessions | Random within the evening; no night-time sessions (§0) |
| Session length | Random, 15–25 minutes, always with a warm-up and a cool-down |
| Depth | **Fixed** at the current level; everything else varies (zone, speed, reps, hold time, segment count and mix, session length, pass marks) |
| End-of-night signal | The trainer shows a session named "Done for tonight" |
| Protected sleep | The whole night: no alarms or sessions after 22:30 (§0) |
| Wake-ups | None (§0) |
| Failed segment | +60 minutes of debt, including push segments |
| Three strikes | +180 minutes (3 failures); that segment is not repeated |
| Deliberate stop / abandoned session | Punished: +60 minutes per segment not completed |
| Missed session | +60 minutes per session |
| XP | Dashboard `points`; 1 XP = 1 minute off the debt |
| Morning | No morning session. Redemption is the last session of the evening (§0); a failed redemption extends the lock to the 07:30 cap |
| Beyond 07:30 | Never. Remaining debt carries over to the next training night |
| Failed punishment session | Carries over |
| Punishment session | Remedial drill scaled to debt, no XP credit, tougher next night |
| Emergency unlock | On in the lock template, with a penalty when used (§4a-2). The hardware backplate remains the last resort |
| Lock time display | Hidden (`isTimeDisplayed: false`); confirmed hidden on the trainee's dashboard too |
| Who sets limits | Keyholder settings only; the trainee cannot change them |
| Alerts (iteration 1) | Phone alarm with sound and vibration through MacroDroid (free, Android), set in advance, "I'm awake" callback; ntfy as backup |
| Physical feedback | None in iteration 1: debt and the punishment session carry the consequences. E-stim (DG-Lab Coyote 3) in a later iteration (§11) |
| Travel | Phone hotspot serves the trainer and Lockbox; going offline is penalised |
| Response window | Acknowledge within 10 minutes; complete by due + 20 minutes + session length |
| Late lock-in | +60 minutes after a 10-minute grace period |
| Hosting | Serverless scheduled function (e.g. Cloudflare Workers), every 1–2 minutes, always on |

## 2. Platform facts this design relies on

### Trainer (DTT)
- Grade in every mode = % of time inside the target zone.
- Results: `GET /api/v1/dtt/sessions` (newest first, `limit`/`offset`, no date
  filter). Per segment: `type`, `passed`, `percentGrade`, `points`,
  `durationMeasured/Target`, `repsMeasured/Target`, `speedMeasured/Target`,
  `targetDepth`, `targetWindow`, `longestDeepthroat`, `strokeLength`,
  `distanceTravelled`, `order`. Each **attempt** is its own record: a failed
  pass/fail attempt and its retry both appear (same `order`). A session
  record appears with no segments as soon as a session starts, so starts
  and abandoned sessions are visible (observed 2026-12-01; confirm on more
  sessions).
- Plans: `PATCH /api/v1/dtt/templates/{id}` replaces the whole segment list
  (1–100 segments); `POST /api/v1/dtt/templates/{id}` activates it.
  Activating switches the dashboard's schedule type (`auto` = AI Schedule,
  `weekly`) to `single`. There is no create endpoint, so the service rewrites
  one pre-made slot template, **`VK slot`**.
- **Per segment:** `type`, `duration` (reps for Repetition/Bounce, seconds for
  Endurance/Freeform), `speed` (1–1000), `repeat`, `passFailEnabled`,
  `passGradeThreshold`, `failureText`.
- **Per template only:** `targetDepth` (% of calibrated range), `targetWindow`,
  `handsFreeMode`, `name`, `message`. Depth and zone size vary per *session*.
- The device downloads the active template at session start (Preflight).
  Offline, it replays its cached last session and queues results.
- Three strikes on stock firmware restarts the same session after 5 s
  (`software/firmware/src/state/machine.h`), so on-device pass/fail is not
  used (§8).
- `GET /api/v1/dtt` gives each trainer's `lastVisited` (last connection).

### Lockbox (LKBX)
- Self-lock via API: `POST /api/v1/lkbx/session/current` with
  `action: lock` and `lockSettingsId`. The duration comes from the lock
  template; it cannot be set at start.
- Self-lock time can only be **extended**: `PATCH .../session/current` with
  `durationChange` > 0. Shortening is refused (403).
- A self-lock ends on its own when its timer runs out. It cannot be
  abandoned or unlocked remotely.
- The lock is `pending` (no start or end date) until the box confirms it is
  locked; only then does the countdown start. This shows whether the
  trainee locked in.
- Lock template options available: `isTimeDisplayed`,
  `isEmergencyUnlockEnabled`, `isDeepthroatEnabled` +
  `deepthroatTimeReduction` (built-in XP deduction), `dtt_condition_*`
  (built-in training-time condition), shame add-time, freeze,
  `requiresUnlockPermission`, breaks, random duration.
- Changes reach the box live while it is online; while offline the box keeps
  counting down and syncs on reconnect.

### General
- Session starts are visible in the API as session records with no
  segments; failed attempts are separate records (same `order`).
- Ultra required for API tokens and advanced template features.
- 60 requests/minute per token. No webhooks: everything is polled.
- The dashboard's own email and push notifications cannot be sent through
  the API, so they are not used for alerts.

## 3. Components

```
 Serverless scheduled function (every 1–2 min), trainee's token
 ├─ Night controller   lock-in at 20:00, 05:45 decision, 06:00–07:00 punishment
 ├─ Planner            next session from previous results (on the fly)
 ├─ Template writer    PATCH + activate VK slot ("Session" / "Not yet" / "Done for tonight")
 ├─ Poller             new results, device online status, lock state
 ├─ Evaluator          pass/fail, failures, misses, stops, XP
 ├─ Debt ledger        hidden debt and carry-over
 ├─ Alerter            phone alarm (MacroDroid webhook) + acknowledgement, ntfy backup
 └─ Store + audit log  every decision with its reason and random seed
```

The service's settings (goal ranges, ceilings, limits, penalties) are the
keyholder settings. Nothing in the trainer, Lockbox or dashboard shows the
goal, the number of sessions or the debt.

## 4. The night

```yaml
timezone: Europe/London
lock_window: { start: "20:00", end: "06:00" }
last_session_must_end: "05:45"
punishment_window: { start: "06:00", end: "07:00" }
always_available: { start: "20:00", end: "00:00" }
protected_sleep_hours: 4        # placed at random inside 00:00–06:00
max_wakeups_per_night: 3        # keyholder setting
```

1. **20:00, lock-in.** The service starts a self-lock from the nightly lock
   template (10-hour duration, emergency unlock off, time hidden, built-in XP
   deduction off). It stays `pending` until the box confirms.
   - Confirmed within the 10-minute grace period: fine. The timer
     runs from confirmation, so a late lock-in also ends later.
   - Not confirmed: late lock-in, +60 minutes debt, and the alerter nags
     until it is.
2. **Night planning.** The service draws tonight's hidden goal (§6), places
   the protected sleep block (start between 00:00 and 02:00), and sets
   `VK slot` to "Not yet".
3. **Sessions** (§5) follow at random times until the goal is met or no
   session fits before 05:45. Then `VK slot` becomes "Done for tonight".
4. **05:45, decision.**
   - Goal met and debt ≤ 0: nothing to do. The lock ends at 06:00.
   - Otherwise: the lock is extended to 07:00 and the punishment session is
     written to `VK slot` for 06:00 (§9).
5. **07:00.** The lock ends. Remaining debt carries over (§7).

Because the lock can only be extended, the 05:45 extension must be sent
before 06:00. If the service is down, the lock simply ends at 06:00 (fails
safe); the missed decision is applied the next night.

## 4a. Morning, redemption and carry-over (current rules, replace §4 steps 4–5)

Runs only on training nights before a workday. **Hard cap: 07:30** (work;
set by the trainee on 2 Dec, replacing 08:00); the lock is never extended past it. **One redemption session only.**

| Time | Check |
|---|---|
| 05:40 | Goal met and debt 0 → nothing; the lock ends when its timer does. Otherwise make sure the lock runs to **07:00** (add time only if it would end earlier) and write the **redemption session** |
| 05:40–06:45 | Redemption: long (~40 min incl. warm-up and cool-down), achievable (segments 2 steps below current level) but high pass marks (88–90%). The trainee may start as soon as it is written. Pass/fail is judged by the service, not the device (§8) |
| 06:50 (or as soon as the result is in) | **Passed** → all debt cleared; the lock ends ~07:00. **Failed, incomplete or skipped** → see below |

**Failed redemption (more costly than before):**
- the lock is extended to the 07:30 cap;
- **the debt doubles** and carries over;
- the next training night is a **punishment night**, whatever the debt:
  20:00 lock-in as usual, a harder goal (not more training) and the lock
  held to the **07:30 cap** overnight.

Other rules:
- The redemption must finish before 06:50 so a failure is caught while the
  lock is still running: a self-lock can only be extended while it runs.
- **Carry-over** keeps until the next training night, however many days
  away (no training nights are scheduled in between).
- Debt is only cleared by a passed redemption or the debt exchange (§4c,
  at most 90 minutes a night). XP counts towards the hidden
  goal and does not offset debt.
- Debt can always be rebuilt from the API (every failed attempt and every
  session start is recorded); the hidden goal lives only in the service's
  store. If the store is lost, the fallback goal is "at least 2 sessions with
  every graded segment passed".
- **Schedule:** training nights follow the marker events on the trainee's
  calendar (§11e); the next is Tuesday 8 December. Nights without training have no lock and no checks.

## 4a-2. Emergency unlock

Software emergency unlock is **enabled** on the lock template. Using it ends
the lock immediately and the Lockbox cannot lock again for 24 hours. The
service detects it (no active lock, or an emergency end in the lock record)
and applies, together:

- **Debt:** the larger of +3 hours or doubling the current debt
  (`debt = max(debt + 180, debt × 2)`).
- **Cooldown night:** training is still required on the night the box cannot
  lock; failures and missed sessions still add debt.
- **Next lockable night** is a punishment night (20:00 lock-in, harder goal,
  lock held to the 07:30 cap).
- **All banked bonus credits are lost.**

The service never starts or extends a lock after an emergency unlock; the
next lock-in happens after the cooldown.

## 4b. Gambles

All four are active. Each draw is random, stored with its seed, and revealed
only as described.

| Gamble | Rule | When the trainee learns of it |
|---|---|---|
| **Double or nothing** | Sometimes offered after a failed attempt (default 1 in 3). Accept → a harder bonus segment is added to the next session: pass it and that failure's debt is cancelled; fail it and that debt doubles. Declining or ignoring leaves the debt as it is | Offer shown in the `VK slot` screen text ("Not yet" / "Session" name or completion message), later by phone notification; accepted by replying before the next session |
| **Secret rule of the night** | Some nights (default 1 in 3) one hidden rule applies, e.g. one segment counts double, Freeform pass marks +5, a failed attempt costs 90 min, or the first session's XP counts double towards the goal | Revealed in the morning report |
| **Wheel at lock-in** | A random night type at lock-in: standard (most likely), decoy (easy night), marathon (fewer, longer sessions), punishment-lite (higher goal) | Never stated; felt through the night |
| **Bonus credits** | Beating the night's goal by a margin (default 25%) banks a credit; a credit cancels one future failed attempt (oldest first). Maximum 3 banked | Mentioned in the morning report |

- Gambles never override the keyholder ceilings, the protected sleep block
  or the 07:30 cap.
- Double or nothing is never offered on a redemption session.
- Errand tasks were considered and dropped for now.

## 4c. Night games: moods, pop quizzes, debt exchange, streaks

`vk_rules.py` keeps their state (`~/.vk_state.json`, 0600). They never
override the ceilings: training stays within 20:00–22:30 and about 75
minutes, nothing overnight, the 07:30 cap, intensity caps and punishment
limits.

### Keyholder mood (secret until bedtime)
Drawn at lock-in, separately from the night-type wheel (§4b): the wheel
sets the night's structure, the mood sets the keyholder's disposition. It
is revealed in the bedtime report.

| Mood | Weight | Pass marks | Gaps | Pop quizzes | Exchange offers | Treats | Reminders |
|---|---|---|---|---|---|---|---|
| Strict | 30 | +2 | ×0.8 | 1–2 | 0–1, poor rates | none | normal |
| Capricious | 25 | ±0 | ×1.0 | 0–2 | 1–2, random rates | normal | normal |
| Generous | 20 | −2 | ×1.2 | 0–1 | 1–2, good rates | ×2 | ×0.5 |
| Bored | 25 | ±0 | ×1.3 | 2–3 | 0–1 | ×0.5 | ×2 |

Punishment nights draw only strict, capricious or bored. The pass-mark
adjustment never applies to the redemption (`planner.py --pass-adj`).

### Pop quiz
- A short surprise session (a warm-up and one graded segment;
  `planner.py --quiz`), at a random moment between sessions: not within
  10 minutes of a session's due time and not after 22:00.
- No heads-up: the slot is armed with 5 rings (A1) and a message; start
  within **2 minutes** (`vk_watch.py watch --window 2`).
- Passed: **+1 bonus credit** (max 3 banked). Failed: +30 min debt. Missed:
  +30 min debt. Counts towards the hidden goal like any session.

### Debt exchange
- Offered between sessions only when there is debt, e-stim is on and the
  punishment group is enabled; nothing may be due within 15 minutes.
- The offer names the debt cleared and the e-stim price, e.g. "Clear 30
  minutes of debt for 3 minutes of thrust." Rates depend on the mood.
- **Accept with one stroke on the trainer within 60 seconds** (the waiting
  STANDBY rep; `vk_watch.py offer`). No stroke = declined, no penalty.
- The price is paid at once, through the normal profiles and limits
  (cooldown, 15 punishments a night). Removing the electrodes during it is
  allowed but forfeits the exchange.
- At most **90 minutes** of debt cleared by exchange per night. This is the
  only way besides a passed redemption to clear debt.

### Streaks
A **clean night**: every session started on time and completed, no missed
or abandoned session, the redemption (if any) passed, no emergency unlock,
every kit check (§11c) passed. Anything else breaks the streak.

| Streak reached | Reward |
|---|---|
| 2 | Surprise treat (R4) at bedtime |
| 3 | Bedtime ration (R2) doubled, max 15 minutes; +1 bonus credit instead on an e-stim-off night |
| 5 | +1 bonus credit |
| 7 and every clean night after | +1 bonus credit |

The streak and the best streak are reported each bedtime. **No reward ever
ends a lock early or shortens one.**

## 5. Sessions, gaps and alerts

### Gaps
After each session's results arrive, the planner picks when the next one is
due:

| Gap | Share | Range |
|---|---|---|
| Back to back | ~1/3 | 0–5 minutes |
| Short | ~1/3 | 20–60 minutes |
| Long | ~1/3 | 1–3 hours |

- The first session's due time after lock-in is random too.
- Nothing is due inside the protected sleep block.
- After midnight, each due session counts as a wake-up; none beyond
  `max_wakeups_per_night`.
- Gaps shrink as 05:45 approaches so the remaining sessions still fit.

### Template states shown on the trainer

The trainer runs in hands-free mode and reads `VK slot` only when it
fetches: at the start of each run, including the automatic re-fetch 10 s
after a run's final page. The service decides what runs next by what is in
the slot at that moment.

| `VK slot` | Contents | When | Effect if started |
|---|---|---|---|
| **STANDBY** "Not yet" | 1 Repetition rep, hands-free, not graded | Between sessions | Waits in the segment until one stroke; not counted |
| **ARMED** "Session" | The planned session | Session is due | Counted |
| **DONE** "Done for tonight" | 1 Repetition rep, hands-free, not graded | Goal met or no time left | Waits; nothing required |

`planner.py --state standby|done` writes the STANDBY and DONE templates.
Confirmed by the trainee (6 Dec): a single slow Repetition rep waits for
the stroke in hands-free mode; it does not time out.

**Rules**
1. **Lock-in:** write STANDBY. The trainer cycles into it and waits.
2. **Due at T:** write ARMED, then alert: a message in the Claude session
   and, on an e-stim night, the A1 telephone ring: 2 rings 3 minutes before
   T (get ready), 5 rings at T (start now), 3 more after 10 minutes if not
   started. Later: the phone alarm.
3. **One stroke:** STANDBY's rep completes, its result uploads, the final
   page times out, and the trainer fetches ARMED and starts it hands-free.
4. **Start detected:** a new "Session" record created after T appears in
   `GET /dtt/sessions`. The service writes STANDBY straight away. The
   running session is already in the trainer's memory, so it continues; its
   automatic re-fetch at the end gets STANDBY, not a repeat.
5. **Results arrive:** score, update debt and goal, plan the next due time,
   send any e-stim. The trainer is already waiting in STANDBY.
6. **Goal met or time out:** write DONE.

**Exceptions**

| Event | Rule |
|---|---|
| Stroke in STANDBY with nothing due | Re-fetches STANDBY and waits. Logged as an early stroke, no penalty |
| ARMED, no start within 20 minutes | Missed: back to STANDBY, +60 debt, plan the next session |
| Started, no results by planned length + 10 minutes | Abandoned: +60 per graded segment not completed |
| A second start of the same session (step 4 failed, or an offline stored copy) | Replay: recorded, not counted |
| Trainer offline at step 3 | It runs its stored copy; treated as a replay and the alert is repeated |

**Timing:** poll the API every 15 s while ARMED or RUNNING, every 60 s in
STANDBY (well inside 60 requests a minute). Step 4 has the whole session
(at least 15 minutes) to happen.

**Automatic checking:** `vk_watch.py` runs in the background all evening, so
the trainee never reports in. `arm --at HH:MM` writes the session at its due
time and exits (the keyholder then alerts); `watch` polls every 15 s, writes
STANDBY as soon as the run starts, and exits on COMPLETE, MISSED or
ABANDONED, which wakes the keyholder to score and plan. STANDBY/DONE runs
(one segment, one rep) are ignored. Checked against the 2 Dec data: the
session record is created at the start of the run, about two minutes before
the first segment result. The record's `name` is the slot's *current* name,
not the name at the time of the run, so runs are matched by `settings_id`
and `created_at`.

**To test before relying on it** (first chance: Tuesday 8 Dec, full run-through
with `vk_watch.py`):
1. A mid-session swap of `VK slot`: do the running session's remaining
   segments still upload normally?
2. Confirm the session record appears at the start of the run (the 2 Dec
   data says so) for a run started from STANDBY.

If test 1 fails, swap only after the last result, in the 10–15 s before the
re-fetch. That needs polling every few seconds near each session's end,
which only the always-on service can do.

### Alerts and response
1. **Alarm set in advance.** As soon as the next session is planned, the
   service calls the phone's MacroDroid webhook with the due time. A
   MacroDroid macro schedules the alarm on the phone, so it still goes off
   if the phone is offline at that moment. A changed plan re-sends the time;
   "Done for tonight" cancels it.
2. **Alarm.** At the due time the phone plays an alarm on the **alarm audio
   channel** (allowed through Do Not Disturb by default), full volume,
   looping, **with vibration**, and shows an **"I'm awake"** button. Tapping
   it stops the alarm and calls the service's acknowledgement endpoint.
3. **Backup.** If there is no acknowledgement after 3 minutes, the service
   also sends an ntfy notification at max priority every minute until
   acknowledged.
4. Response window: acknowledge within 10 minutes, complete by due time +
   20 minutes + the session's planned length.
   - Not acknowledged in time: +60 minutes debt (slow acknowledgement).
   - No results by the deadline: missed session, +60 minutes.
- MacroDroid setup (about three macros: set alarm, cancel alarm,
  acknowledge): webhook trigger; alarm stream, maximum volume, vibration on;
  battery optimisation off for MacroDroid. Check the free tier's macro and
  webhook limits.
- The webhook URL and the acknowledgement endpoint are secrets: anyone who
  knows them could set or silence alarms. The acknowledgement carries a
  per-alarm token.
- ntfy setup: a long random topic name (public ntfy.sh topics are readable
  by anyone who knows the name), DND override allowed for that topic.
- **Alarm silenced without acknowledging** (e.g. MacroDroid disabled): the
  response window still applies, so it ends as slow acknowledgement and a
  missed session.

## 6. Hidden goal

Both the **type** of goal and its **target** are drawn at random each night
from keyholder settings, and never shown:

```yaml
goal:
  types:                       # one is drawn each night, by weight
    xp:              { weight: 1, range: [1600, 2400] }    # dashboard points earned
    sessions_passed: { weight: 1, range: [2, 2] }          # sessions with every graded segment passed
    minutes_in_zone: { weight: 1, range: [28, 38] }        # sum of grade × measured duration
    mix:             { weight: 1, picks: 2 }               # two of the above, both required
  raise_after_punishment_night: 1   # step(s) added to every range after a punishment night
```

- Starting ranges come from the baseline in §9.5: one ~20-minute session at
  the current level earns about 1,000 XP and about 17 minutes in the zone,
  so two sessions a night are roughly 2,000 XP and 34 minutes. The ranges
  sit around that, so a typical night is achievable but not certain, and
  are re-tuned as levels rise.
- The number of sessions follows from the goal; the maximum per night is
  random within the keyholder range, so neither the goal nor the count can
  be learned.
- Carried-over debt (§7) and "tougher next night" raise the next night's goal.

## 7. Debt ledger

| Event | Debt |
|---|---|
| Failed segment (incl. push) | +60 min |
| Three strikes on a segment | +180 min (3 failures), segment dropped |
| Deliberate stop / abandoned session | +60 min per planned segment with no result |
| Missed session | +60 min |
| Late lock-in | +60 min (default) |
| Coyote tampering (later iteration: app limit below minimum, channel muted, electrodes off) | +60 min |
| Slow acknowledgement | +60 min (default) |
| Device offline during the window | treated as missed sessions for the time offline |
| XP earned (normal sessions) | −1 min per XP |
| XP earned (punishment session) | 0 (no credit) |

- Debt is hidden. Lock time does not change during the night.
- A stop cannot be told apart from a flat battery or crash: both count.
- **Carry-over:** the punishment hour clears up to 60 minutes of debt; any
  remainder carries to the next night, added to its starting debt and its
  goal. Failed punishment segments add to the carry-over.
- **Built-in XP deduction is off** on the nightly lock template: it would
  shorten the lock and release the trainee before 06:00. XP offsets debt in
  the service instead.

## 8. Pass/fail (stock firmware)

Observed on 2026-12-01: every attempt is uploaded as its own record, so
failures are visible either way. The remaining difference is what happens
after three strikes: on stock firmware the device restarts the whole session
within about 5 seconds, far faster than the service can swap in a new plan.

| Option | Retry | Every failure counted | Three strikes |
|---|---|---|---|
| **On device** (`passFailEnabled` on) | Immediate, on the device | Yes | Device restarts the same session (the service cannot prevent it) |
| **By the service** (`passFailEnabled` off; service compares `percentGrade` with a hidden threshold) | In a later session | Yes | Segment dropped after its third failure; session not repeated |

**Decision needed** (§14). Until then the design assumes **by the service**,
which matches "that session is not repeated". Either way:
- each failed attempt costs 60 minutes of debt; three strikes on a segment
  cost 180 minutes;
- thresholds: main segments 80–85%, push segments 70–75%, punishment drill
  85%; warm-up and cool-down are not graded (from the baseline, §9.5).

## 9. Planner

### 9.0 How the firmware turns settings into difficulty
- Grade = % of time inside the zone, so **zone width (`targetWindow`) is the
  strongest lever**; speed and volume matter less while the zone is wide.
- `targetDepth` sets how far each segment progresses from the calibrated rest
  point towards the calibrated deepest point: **30 = 100%** of calibrated
  depth. Beyond that, depth only increases by recalibrating (dashboard only).
  **Decision: depth stays fixed.**
- Endurance holds a band above the calibrated depth as wide as the zone; a
  wide zone makes holds trivial (100% at 180 s with a 2.4 cm zone).
- Freeform's zone is set by the target strokes per minute; a target just
  above the trainee's natural pace makes it near impossible (61% at 170
  against a natural ~165).

### 9.1 Skill model
For each mode (Repetition, Bounce, Endurance, Freeform) a level per setting,
plus session-wide depth and zone:

| Setting | Step | Harder when |
|---|---|---|
| duration (reps or seconds) | +10% | higher |
| speed | +5% | higher |
| targetWindow | −0.25 cm | smaller |
| targetDepth | fixed (decision) | — |

All values are clamped to the ceilings (§10).

### 9.2 Progression: step by margin

Aim for an average grade of **80–85%** (roughly one failed attempt in five).
Step size follows the margin between the grade and that target:

| Margin over the target | Step |
|---|---|
| ≥ 10 points above | 2–3 steps harder |
| 3–10 points above | 1 step harder |
| within ±3 | hold |
| below | 1 step easier (2 after a failure) |

Order of levers: zone width first, then speed, then volume (reps, hold
time). Freeform moves in steps of 5 strokes per minute from its last pass.
Fatigue is used deliberately: longer evening sessions, hard segments late
and sometimes back to back.

The staircase rules below remain for stops, gaps and deloads.

### 9.2a Staircase (stops, gaps, deloads)
Per mode, average grade of its main segments over its last 3 counted
sessions:

| Condition | Action |
|---|---|
| ≥ 88% and all completed | raise one setting one step (rotate duration → speed → window; depth every 3rd raise) |
| 70–88% | hold |
| < 70% | lower the setting last raised |
| stopped or abandoned session | lower one step; no raises for 2 sessions |
| 7+ days without a counted session | lower one step per week |
| every 4th week | deload: one step down everywhere for the week |

### 9.3 Session shape (15–30 minutes, length random)
1. **Warm-up** (always first): 1–2 easy segments, 2 steps below level,
   15–20% of the time. Also a readiness check: >15 points below usual marks
   an "off day", whose main segments are not used to lower levels.
2. **Main block:** 2–6 segments. Modes weighted towards the weakest, at least
   two modes, values jittered ±1 step. Previously failed segments return
   here.
3. **Push segment** (~20% of sessions, never the last of the night): 2–3
   steps above level on one setting, inside the ceilings. Depth push at most
   once a week.
4. **Cool-down** (always last): 1–2 easy segments, 10–15% of the time.

Main and push segments are shuffled. Rep-based durations are timed from each
mode's history (`durationMeasured / repsMeasured`). Neutral names, hands-free
on, failure and completion texts drawn from a keyholder-written list.

### 9.3a Surprise types (one drawn at random per session)

| Type | What it is |
|---|---|
| Spike | One segment 2–3 steps harder than the rest |
| Marathon | One very long hold or high rep count |
| Gauntlet | Two or three hard segments back to back |
| Mirror | The weakest segment from last time, again and harder |
| Decoy | A deliberately easy session before a hard one |

Plus random session length, segment count, mix and order, and failure and
completion texts drawn from a pool. Stock firmware still shows each
segment's details briefly before it starts, even hands-free.

### 9.4 Punishment session (06:00–07:00)
- Warm-up, then a **remedial drill**: the night's failed segments again, one
  step harder, repeated to fill time **scaled to the debt** (more debt,
  longer and harder, up to the full hour minus warm-up and cool-down).
- **No XP credit.** Failures add to the carry-over.
- The next night is **tougher**: goal range raised (§6).
- Cool-down last.

### 9.5 Baseline (2026-12-01)

Manual sessions written to `VK slot` through the API, hands-free:

| Session | Depth | Segments | Graded result | Length | XP |
|---|---|---|---|---|---|
| "Easy" (not run) | 20 | 8 | — | ~16 min planned | — |
| "A bit harder" + surprise | 22 | 9 (incl. surprise 50-rep burst at speed 125) | All passed first time, 91–100% | ~20 min | 1,064 |
| "Harder" + surprise | 24, zone 2.6 | 9 (incl. surprise 180 s hold) | All passed first time, 93–100% ("too easy") | ~21 min | 1,034 |

- Raising depth to 24, narrowing the zone to 2.6 cm and pass marks to
  80–85% changed little: grades stayed at 93–100%. Endurance holds are
  100% even at 180 s; Freeform runs faster than its target (171 vs 150).
- Grades sit at 90–100% at this level, against pass marks of 75–80%:
  the starting level is too easy. Endurance scores 100% (hold of 110 s).
- Freeform improved to 91% (history average 86%); measured 166 strokes per
  minute against a target of 140.
- Timing for planning: Repetition ~1.8 s per rep at speed 105 (~1.6 s at
  125), Bounce ~2.2 s per rep, Endurance and Freeform run to their set
  duration. Freeform `duration` is in minutes.
- The API's template `speed` values (Repetition/Bounce ~100, Endurance ~10,
  Freeform = strokes per minute) do not map directly to measured speeds
  (~30 cm/s for Repetition); levels are kept in template units.

## 10. Keyholder settings and limits

```yaml
ceilings:
  target_depth_max: 85          # % of calibrated range
  target_window_min_cm: 1.5
  speed_max: { repetition: 40, bounce: 30 }
  freeform_rpm_max: 60
  endurance_seconds_max: 120
  session_minutes: { min: 15, max: 30 }
  sessions_per_night_max: 6
  push_steps_max: 3
coyote:                            # later iteration (§11)
  app_limit_min: { a: 60, b: 60 }  # required minimum Comfort Limit in the app; lower = tampering
  wake:
    start_intensity: 5
    step: 3
    max_intensity: 25              # waking never goes above this
    pattern: short pulses, 2 s on / 4 s off
  punish:
    max_intensity: 60              # never above the soft limit
    max_duration_s: 5
    cooldown_s: 120
    per_night_max: 10
  never_during_sleep_block: true   # punishment; wake pulses only when a session is due
```

- Nothing exceeds the ceilings, push segments included.
- Depth never rises straight after a failure, an off day or a gap.
- Every plan, level change, debt change, extension and shock is written to
  the audit log with its reason and seed.

## 11. Physical feedback: DG-Lab Coyote 3 (later iteration)

Not part of iteration 1. Kept here so the design is ready when it is added;
the wake pattern then becomes an extra escalation step after the phone alarm.


Two-channel e-stim, Bluetooth only. The **DG-LAB 4 app** on the trainee's
phone is the bridge: it connects to a **WebSocket relay** and relays commands
to the Coyote over Bluetooth. No hub. DG-Lab publish the relay
(`dungeonlab-open/dglab-websocket-server`) and a TypeScript SDK
(`dungeonlab-open/dglab-kit`), both GPL-3.0. Use the **V4** protocol.

### How V4 works
- A **controller** (our service) connects to the relay and gets an ID; the app
  connects with `?tid=<controller ID>`, paired by scanning a QR code
  (`https://dungeon-lab.cn/s/?v=1&action=socket&url=<encoded wss URL>`).
- The app then sends a device snapshot and live updates; the controller sends
  RPC commands (set/add intensity, temporary intensity, send pulse, clear)
  and gets responses, so every command is confirmed.
- Heartbeat every 30 s. **If the controller disconnects, the relay closes the
  app's connection** (close code 4000); a controller with no app attached
  times out after 5 minutes.

### Consequence for hosting
The controller must stay connected all night, and its ID must not change, or
the trainee would have to re-scan the QR code. So the service runs **its own
V4-compatible relay with the controller built in**, in one always-on
Cloudflare Durable Object:
- a **fixed controller ID**, so the QR code is scanned once and the app can
  reconnect to the same URL;
- the scheduled checks hand commands to the Durable Object, which holds the
  live connection;
- `dglab-kit`'s manual transport mode lets the SDK run on our own socket.

DG-Lab also run a public relay (`wss://trex.dungeon-lab.cn/v4`), but its
controller IDs change per connection and commands would pass through their
server, so it is only useful for a first try.

### What the app reports (usable for rules)

| Field | Use |
|---|---|
| `hasDevice`, `connectState` | Coyote connected to the phone → offline rule (§12) |
| `power` | Battery level → warn before the night; flat during the window counts as offline |
| `channelAStatus` / `channelBStatus` (0 none, 1 open circuit, 2 normal, 3 fault, 4 blocked) | **Electrodes not attached** (open circuit) during the window → treated as offline |
| `isMuted` | Channel muted in the app → tampering |
| `comfortLimit.comfortMax` / `absoluteMax`, `intensityMax` | Limits the **trainee sets in the app** → see below |

### Limits
- The effective maximum is the **app's Comfort/Absolute Limit**, set by
  whoever holds the phone, plus the Coyote's own soft limit. The trainee can
  therefore lower them to escape punishment.
- Keyholder settings define a **required minimum** for the app limits
  (`coyote.app_limit_min`). Limits below it, a muted channel, or an open
  circuit during the window count as tampering: +60 minutes debt and an
  alert.
- The service's own caps (§10) stay below the app limits: waking never above
  `wake.max_intensity`, punishment never above `punish.max_intensity`.
- Electrodes below the waist; never a current path across the chest.

### Waking and punishment
- **Waking:** a gentle pulse pattern starting barely noticeable and stepping
  up slowly until "I'm awake" is pressed (§5), capped at
  `wake.max_intensity`. The DG-LAB app also supports the **Opossum vibration
  controller**, which can be added later for true vibration waking.
- **Punishment:** stronger output within the limits, triggered by (defaults,
  to confirm) failed segment, missed session, slow acknowledgement, tampering
  and debt at 05:45. Applied when results arrive (within ~2 minutes), never
  during a session. Never during the protected sleep block.

### To verify
- The DG-LAB 4 app stays connected all night with the screen off (battery
  optimisation off), and reconnects on its own after a drop.
- Whether the Coyote V3 soft limit can be set through the app over V4, or
  only directly over Bluetooth.

### Licence
`dglab-kit` and the relay are GPL-3.0. Running them privately is fine; if the
service is ever distributed, its source must be offered under GPL-3.0 too
(or the protocol reimplemented from the documentation).

Alternatives considered: PiShock and OpenShock (hub-based; vibration and
shock), Lovense (vibration only), XToys (needs a session kept open). Kept as
fallbacks.

## 11a. MagBound magnetic time lock (later iteration)

Not part of the current iteration. Kept so the design is ready if added.

**Hardware.** MagBound electromagnetic time lock (about 40 kg holding force;
opens when power is lost, fail-open) controlled by a **Smart Timer**:
V1 (ESP8266, 12 V) or V2 "Remote Connect" (ESP32-C3, USB-C, power bank only).
The timer's right-hand accessory jack takes an **external reset button** that
opens the lock and resets the timer. Accessories: wrist cuff, hand pillory,
hand–foot pillory, yoke.

**Local API v1.3.0** (PDF from the vendor's Discord): plain HTTP GET on the
timer (`http://timer.local/` or its IP), **no authentication**, one request at
a time (wait for each response).

| Endpoint | Does |
|---|---|
| `setMagnetLock?t_state=1&i_state=<ms>` | Close and start a countdown (max 24 h); opens at zero |
| `setMagnetLock?t_state=0` | Stop and open |
| `getTimer` | `remaining_ms;lock_state;paused` |
| `isAlive` | "Locked" / "Unlocked" |
| `reset` | Reset countdown and open |
| `setLockMode?l_state=0/1`, `getLockMode` | Block changes; a running countdown can then not be stopped via the API |
| `pause`, `resume` | Pause keeps the lock **closed with no countdown** |

No add/deduct-time endpoint: adjusting means re-issuing `setMagnetLock` with
the new remaining time (behaviour to be tested with nobody attached). No cloud
API in this document; V2 Remote Connect (account at
`dashboard.ageofbondage.com`, expiring **Access Links**) may have a separate
API (ask on the vendor's Discord).

**Alternative firmware:** OpenSmartTimer (AGPL-3.0, release candidate):
local JSON API with start/stop/pause/adjust/lock-controls and live status,
V2 Bluetooth app, and an experimental self-hosted relay with time-limited
partner links.

**Reaching it from the cloud service.** The local API is only reachable on the
timer's network, so a bridge is needed: the trainee's phone running
MacroDroid (webhook from the service → HTTP GET to the timer's IP on the
phone's hotspot or home Wi-Fi). A V2 cloud API, if available, would remove
the bridge.

**Uses considered:** keyholder-set restraint periods between sessions;
failures add minutes to the next period (within a cap), strong sessions
remove minutes; lock mode during a period.

**Rules (hard limits):**
- **Never use `pause`** (indefinite closure if the connection or service fails).
- Every period is a fixed countdown within a keyholder cap (e.g. 10–30 min),
  only while awake in the evening; never overnight.
- Lock mode only with the **external reset button and the power bank within
  reach**; using either is never penalised.
- Private networks only (hotspot/home), never hotel or public Wi-Fi: the API
  has no authentication.
- Status shows only that the magnet is powered, not that the trainee is
  restrained: compliance is honour-based or by private photo.
- Wrists only; hands in front or behind, including behind the back during
  training (as with the tie), standing in heels allowed (trainee, 11 Dec);
  nothing on the neck or chest; never above head height (sudden release);
  not bearing body weight.
- Power bank only, never mains.

## 11b. XToys as the device platform (preferred route for later iterations)

XToys (`xtoys.app`) is a browser-based platform that drives a very wide range
of devices (Lovense and other vibrators, DG-Lab Coyote, PiShock, OpenShock,
OSSM, E-Stim Systems 2B, audio-driven e-stim boxes, Intiface/Buttplug) and
runs user-built **scripts**. Findings below come from the help text built into
the app (checked 3 Dec 2026); XToys publishes no separate developer docs.

**Inbound webhook (service → XToys):**
- Generate a **Webhook ID** in XToys settings; scripts that use webhooks
  react to it while running.
- Plain HTTP GET, actions and parameters defined by the script, e.g.
  `https://xtoys.app/webhook?id=<ID>&action=set-intensity&intensity=50` or
  `...&action=temporary-on&seconds=5&intensity=100`. A WebSocket form exists
  at `wss://webhook.xtoys.app/<ID>`.
- The Webhook ID works like a password: anyone with it can trigger devices.
  Store it as a secret; never put it in chat or the repository.
- Scripts can also define **outbound webhooks** (XToys → service), usable for
  acknowledgements or device feedback.
- No Premium requirement for webhooks was found in the app text (Premium
  covers things like faster message updates, more video guests, extra voices).

**How the service would use it:** one integration for all physical feedback.
The service sends simple events (`wake`, `punish` with a level, `reward`,
`stop`); a keyholder-written XToys script maps them to devices, with
intensity limits set in the script and on the devices. This replaces the
DG-Lab relay design in §11 for the Coyote (XToys connects to it over the
phone's Bluetooth).

**Terms of service (important):** XToys prohibits using its services "in
combination with any bondage activities or devices" and controlling
"bondage‑related toys or equipment in any manner (including … magnetic locks,
time locks …)"; escapable mock self-bondage is allowed. Therefore:
- XToys must **never** control the MagBound lock (§11a); the service drives it
  directly through the phone bridge.
- A MagBound restraint period and an XToys e-stim action must never overlap.
- Whether chastity/Lockbox nights count as "bondage activities" under these
  terms is for the trainee to judge (XToys' own catalogue lists chastity cages
  with e-stim functions).

**Device split:**

| Device | Controlled by |
|---|---|
| DTT trainer, Lockbox | Service (R+D API) |
| ABox MK2, Coyote (later) | XToys script, triggered by the service's webhook calls |
| MagBound (later) | Service directly, via the phone bridge; never XToys |

**Constraints:** XToys must stay open and connected on the device running it
(background tabs can be throttled; acceptable because v2 training ends by
22:30); it is a third-party service that sees the events; no official,
versioned API, so behaviour can change.

### How it is built (tested 3 Dec 2026)

- **Private Webhook**, not Shared: the script's Private Webhook block receives
  `POST https://webhook.xtoys.app/<private ID>` with `{"action": ...}`. A
  Shared Webhook in "User Defined (Host)" mode connected but never delivered
  messages; "Hardcoded (Guest)" failed to connect. The private ID is the
  secret (no token): kept in a 0600 file / the service's secret store, never
  in chat or the repository (regenerate it after testing, as it was shown in
  chat during setup).
- **Profiles are XToys Jobs and Steps, not JavaScript.** JavaScript actions
  (`callAction`) run at script load but have no effect from a webhook-triggered
  callback, so the script contains no working JavaScript.
- **Timers:** fixed decimal timers are exact (0.05 s and up). Random time
  ranges like `(0.3-0.5)` are rounded to whole seconds and a range below 1 s
  becomes 0 and never fires, freezing the step with the output on. So random
  timing is built from **fixed-decimal step variants picked at random** with
  `Go To step "(A|B|C)"`, which works.
- **Expressions with variables work** in intensities and timers
  (`{vk_lvl}*0.6`, `min({vk_lvl}+2, 85)`, `min(max({vk_p1}, 10), 180)`).
- **Every profile has a backstop timer job** (`<JOB>_T`) that ends it at 0%,
  so no step can hold output beyond the profile's maximum length.
- **Decisions are made by the service**, not in XToys: one webhook action per
  profile (`thrust`, `glow`, `verdict_pass`/`verdict_fail`,
  `metronome`/`metronome_insistent`, ...); `correction` is sent up to 3 times
  8 s apart. `stop` stops every job and sets 0%.
- The script is generated by `xtoys-script/build_jobs.py` and imported with
  Import/Export; `xtoys.py` sends the actions.
- Keep the XToys tab in the foreground: the socket dropped several times when
  it wasn't. The Audio E-Stim maximum is set in XToys as a second cap (85).
- XToys' terms prohibit use with bondage devices (MagBound must never be
  controlled through XToys).

### Per-night switch and event mapping

E-stim is **optional per night**: `virtual-keyholder/night.json` (not
committed; copy `night.example.json`) holds
`{"estim": {"enabled": false, "groups": {"rewards", "tension", "training",
"punishment"}}}`. Disabled is the default; the trainee confirms on the night.
`vk_events.py` maps keyholder events to profiles (session passed → verdict and
glow; failed attempt → verdict fail then irritant, or thrust on every 3rd
failure of the evening; missed/abandoned session → thrust 120 s; late start →
correction; redemption passed → verdict and 6-minute glow; redemption failed →
denial then thrust 180 s; debt tax → jolts spread over 20–30 min; between
sessions → sometimes a reminder or treat; paced/distraction sessions →
metronome/distraction; bedtime → edge if earned, then the ration). When
disabled, or a group is off, events are logged and nothing is sent; `stop` is
always sent.

**Punishment night** (`"punishment_night": true`, set when debt carries over;
override with `"estim": {"punishment_mode": false}`):

| Area | Normal night | Punishment night |
|---|---|---|
| Failed attempt | irritant 45–90 s; thrust on every 3rd failure of the evening | irritant 1.5× longer (max 90 s); thrust on every 2nd failure |
| Missed / abandoned session | thrust 120 s | thrust 180 s |
| Late start | 1 correction | 2 corrections, 8 s apart |
| Passed session | verdict → glow by grade | verdict → short low glow only (2 min, 20%) |
| Session due | A1 ring: 2 rings 3 min before, 5 at the due time, 3 more after 10 min if not started | same |
| Between sessions | reminder ~45%, treat ~15% | reminder ~75%, no treats |
| Debt tax | at 22:00 | also at lock-in, for the carried debt |
| During training | paced ~25%, distraction ~20% of sessions | distraction ~40%, paced ~20% |
| Bedtime | edge if earned, then the ration | no edge; ration halved |

### ABox MK2 (E-Stim Systems)

- The ABox MK2 is an **audio-driven** e-stim box: it has no Bluetooth, Wi-Fi
  or API. It is driven by a **line-in** (or its microphone) and four manual
  controls.
- XToys drives it through its **"Audio E-Stim"** output: XToys generates the
  stereo e-stim audio on the device it runs on, whose headphone output (or a
  USB-C audio adapter) is cabled to the ABox line-in.
- **Intensity is bounded by hardware:** the ABox's own level controls and the
  device's volume set the maximum; XToys/the service only vary the signal
  below that. Set the ABox levels before every session.
- **Use a dedicated device** (an old phone or tablet) for XToys and the ABox.
  Any other sound on that device (notifications, the alarm, calls, media)
  would go straight to the electrodes. The trainee's own phone keeps the
  alarm (MacroDroid) and ntfy.
- Electrode placement below the waist; never a current path across the chest.
- The general e-stim rules in §11 (waking pulses capped low, punishment
  within limits, nothing during sleep, never during a session unless designed
  for it) apply.

## 11c. Kit check: count the pulses (C1)

Proves the e-stim kit is still on: only someone wearing it can count the
pulses.

**Signature (no other profile resembles it):**
1. a 2 s **steady hum** at 20% (no other profile holds a steady low level
   and stops);
2. 1 s silence;
3. **N identical pulses**, 0.5 s at 50%, one every 2 seconds (slower and
   more regular than anything else: the metronome is 150 ms ticks, the
   reminder is two taps, the ring is a rattle);
4. 1 s silence and the same 2 s hum, which means "the count is over".

N is 3–9, random (`vk_events.py kit_check`; N is stored in
`~/.vk_check.json`, never printed). Every new profile stops whatever is
running, so nothing overlaps it, and it is never sent during a session or
within 60 s of other e-stim. The keyholder also sends "Count." in the
Claude session (later spoken, §15).

**Reply:** the number, within 3 minutes (in the Claude session for now;
later by voice).

| Result | Consequence |
|---|---|
| Correct | Nothing |
| Wrong | One re-check with a new N straight away |
| Wrong twice, or no reply | Treated as undeclared removal: +60 min debt, the streak breaks, and e-stim punishments that night are replaced by debt (+30 min each) |
| "Kit off" declared beforehand | No check, no penalty (removing the electrodes is never punished); e-stim punishments are replaced by debt until "kit on" |

**When:** 1–3 times per e-stim night at random, between sessions, and once
at lock-in.

**Limits:** the XToys screen shows the output level and the ABox has
lights, so someone watching them could count without wearing the kit. The
dedicated device should stay in the kit case or face down; the check
proves wearing only together with that.

## 11d. Spoken keyholder (design)

**Setup:** two XToys devices. The phone runs "Virtual keyholder v2" and
drives the ABox; a laptop with headphones and a microphone runs a second
script, **"VK voice"** (Text to Speech and Speech Recognition blocks, no
toy). Both listen on the same Private Webhook; `{"action": "speak", "text":
"..."}` is spoken on the laptop and ignored by the phone's script. To test:
that one Private Webhook delivers to both devices at once (fallback:
MacroDroid "Speak text" on the phone).

**Tested 6 Dec 2026:** `speak` reached the laptop and was spoken. The Text
to Speech block must be connected (green) in the XToys session, and Chrome
only allows speech after a click on the page; the script speaks "Voice
ready" at start as a check. The webhook socket reconnected several times
at start-up with both devices on the same Private Webhook; once running,
both received every message (two speak + ring pairs a minute apart, all
delivered), so one Private Webhook serves both devices.

Speech never goes through the e-stim device: its audio output drives the
ABox at an uncontrolled level. A per-word voice buzz on the phone was built
and dropped (6 Dec): its whole-second cut-off still did not fire (12–13
pulses instead of 6), and with a real voice it is not needed.

**Voice (chosen 6 Dec):** the Chromebook runs "VK voice" with the Local
engine and the voice **"Chrome OS US English 6"**. Local voices belong to
the device (ChromeOS, Windows and Android lists do not overlap), so "VK
voice" stays on the Chromebook; a cloud engine (Amazon Polly, Microsoft
Cognitive Services) would be needed for the same voice on any device. XToys
offers no rate, pitch or volume control and no per-message voice choice:
delivery is shaped by the wording only ("..." for a teasing pause, full
stops for clipped orders).

**Character:** stern and teasing: in charge and enjoying it.

**Phrase bank:** `phrases.json`, spoken by `vk_voice.py MOMENT --live`:
52 moments, about 575 lines (including about 45 outfit lines and about
150 throat-training lines) plus 43 openers and closers that frame 15 of the
moments at random. Lines come from the moment's shared lines plus the
night's mood. Anti-repetition: shuffle bags that persist across nights
(every line is used before any repeats; the half used most recently goes to
the back of the refilled bag), with separate bags for openers and closers.
The trainee does not read the bank.

**Wired in (automatic):** `vk_events.py` speaks with every event and
`vk_watch.py` speaks during sessions; the voice runs on e-stim-off nights
too (`"voice": {"enabled": false}` in night.json silences it).

| When | Spoken |
|---|---|
| Lock-in | lock-in line (punishment-night version), sometimes an outfit inspection |
| 3 min before / due / +10 min | warning / "start now" / last call, with the rings |
| During a session | a verdict on about 1 graded segment in 3 as its result arrives ("Better." / "Weak. Do it properly."); during paced or distraction sessions an order or tease every 3–6 minutes |
| Failed attempt | verdict line, then punishment start, a taunt partway (40 s or longer) and an end line |
| Missed / abandoned / late | its line, then the punishment lines |
| Passed / redemption passed | verdict line, then a reward line at the glow's start and sometimes one partway |
| Between sessions | a tease 60% of the time, 40% of those about the outfit |
| Kit check | "Count." with the pulses; result lines for correct, wrong, failed, kit off/on |
| Quiz, exchange, streak, emergency unlock | their own lines (exchange: amount and spoken price from `vk_rules.py offer`) |
| Bedtime | done for tonight, reward lines, the mood reveal, a goodnight |

**Outfit comments:** lines per item (chastity, corset, stockings,
suspenders, panties, gloves, heels, boots for the 5-inch stacked-heel
leather knee boots, and the skirt on or off) plus general outfit lines,
used only for the items listed in night.json `"outfit"` (private, not
committed) and the skirt as `vk_orders.py` last ordered it. They
replace some teases, punishment taunts and pacing orders and sometimes
follow the lock-in line.

**Throat-training lines:** about 150 lines in seven groups (good, weak,
holds, pacing, teases, punishment, reward), each at three levels:
suggestive, frank and crude. The mix is about 50/35/15 by default, 30/45/25
for weak segments and 20/45/35 for punishments. They stand in for a share
of the generic lines (half of in-session verdicts, 40% of pacing orders,
30% of teases, 20–35% of punishment lines, 25–40% of reward lines), and the
watcher says a hold line on half of the endurance segments as they begin.

**What it says:** short lines only. It announces rings and quizzes ("Now.",
"Two minutes."), kit checks ("Count."), exchange offers (price and amount),
verdicts and the bedtime report. It never reads out session contents or
length. Phrase banks per mood, so the words hint at the mood. Nothing is
spoken 22:30–06:30.

**Replies by voice (to test):** the laptop's "VK voice" has the
microphone. XToys' Speech Recognition block can trigger
actions on recognised phrases ("accept", "kit off", numbers). The Private
Webhook block has the option **"Script can send outbound messages"**;
outbound messages reach clients connected to the webhook **by websocket**
(`wss://webhook.xtoys.app/<private ID>`). So the keyholder's watcher keeps
a websocket open and receives the trainee's spoken replies. Test: one
phrase ("test") recognised on the XToys device and received by the watcher.
Speech recognition runs on the XToys device, whose audio output feeds the
ABox; its microphone input is separate, so this is safe to test.

## 11e. Calendar-driven scheduling (design)

Google Calendar is connected to this account, so training nights can follow
the trainee's real availability.

- **Access:** the Google Calendar connector on the trainee's claude.ai
  account. The training calendar belongs to a separate Google account and
  is shared into the connected account with "Make changes to events"
  (writer access confirmed 6 Dec). Its ID is kept out of this public repo
  (`~/.vk_calendar_id` and the keyholder's notes).
- **Reads:** busy events only, from the calendars the trainee names.
- **Writes:** only to one new calendar that the trainee creates and shares
  with nobody (several existing calendars are shared with other people, so
  nothing is ever written to them). Event titles are discreet (e.g. "Busy"):
  training nights, lock-in at 20:00 and the e-stim reply deadline at 19:45.
- **Source of truth: a marker event** on the trainee's main calendar (an
  all-day, possibly multi-day event; which calendar and title are in the
  keyholder's private notes, not in this public repo). **Every evening it
  spans is a training night** when the next day is also inside the event
  (the last day is travel home). No other rule (weekday or nights per week)
  limits this. Created 6 Dec: the first night, Tue 8 Dec.
- **Event written:** "Busy", 19:45–22:30, 30-minute popup reminder,
  description `vk:training-night` (how the keyholder recognises its own
  events), no notifications to anyone.
- **Planning:** every Sunday at 18:00 for the coming weeks, and whenever a
  marker event is added or changed. The trainee gets the nights in the
  calendar, never the session plan.
- **Carry-over and punishment nights** attach to the next scheduled night.
- **Travel:** an all-day or multi-day travel event switches that night to
  travel mode (§12).
- **Changes:** a calendar conflict found more than 24 hours before a night
  moves it automatically. A change asked for with less notice than that
  counts as a missed night (+60 min debt), unless it is a genuine
  emergency.
- **Still to confirm:** the Sunday cadence and the 24-hour rule.

## 11f. Orders, evidence, week messages and stories

**Evidence only.** Every order is checked against evidence: a photo the
keyholder inspects, a trainer result or a pulse count. Nothing is taken on trust. The uniform is fixed; boots or heels
are worn whenever standing.

**Limits.** Orders of any kind (dress, poses, photos, replies) only in the
session window, 20:00–22:30. Outside it, the morning after included,
everything is read only: messages that ask for no action, at any time
outside 22:30–06:30. Photos never show the face. "Not safe" cancels any order for free, as do the emergency
exceptions in §0. Week messages go only to the trainee's private
calendar (§11e) and the chat; no other calendar is touched. Debt is never
shown to the trainee and is never asked about.

**Night plan** (`vk_orders.py plan-night`, secret): lock-in inspection at
20:00; 1–2 spot checks 20:35–21:55 (moved 10 minutes if a session is
running); and a late inspection 22:05–22:20 on half the nights. The skirt starts on
or off at random and changes 1–3 times during the evening, each change
ordered with a photo.

**Photo orders** (`vk_orders.py request KIND`) draw at random:
- a fresh code word, on paper in the (gloved) hand, on the thigh above the
  stocking top, tucked into a stocking top, corset or boot, or on the
  floor;
- kneeling (footwear on or off, at random) or standing (footwear always on;
  an order to stand after a barefoot kneel puts it back on first);
- a view, always neck down with the face out of shot: mirror, seams from
  behind, corset lacing, heels close up, suspender clasps, gloves, from
  above (lap and knees) or the side;
- sometimes: a number of fingers, an object in shot (something red, a
  spoon, the remote, a clock), the trainer screen or the Lockbox display;
- sometimes on spot checks, a timed hold: the same pose photographed again
  5 minutes later with a second word spoken only then.
Photos are never explicit: outfit, pose and proof only. Deadlines: 5 minutes
at lock-in, 10 otherwise. A failed or missed photo adds 30 minutes of debt.

**Nipple clamps** (two strong clamps, no strings; night.json
`"kit": ["clamps"]`), ordered by `vk_orders.py clamps on`:
- When: with the 3-minute heads-up before about a third of sessions (off
  when the run ends), for about a third of failed-attempt punishments, and
  as a debt-exchange price (5–10 minutes clears 20–45 minutes; the only
  price on e-stim-off nights).
- Proof: a photo within 5 minutes, both clamps in shot, code word on paper
  in a gloved hand, neck to waist, face out of shot. A missed or wrong
  photo costs 30 minutes like any other.
- Caps (strong clamps): at most 10 minutes on (6 for a punishment), at
  least 15 minutes off between, 3 times a night, never on after 22:25. Every "on" starts
  its own timer that orders them off. Taking them off early (numbness,
  white tips, "not safe") is never penalised.
- While they are on, some pacing, hold and punishment lines become a
  reminder to press on them. Nipple play ("pinch and twist while you hold that depth")
  stands in for some lines in sessions and punishments at three levels; it
  cannot be evidenced, so it is never penalised.

**Heels off for a session** (`vk_orders.py feet off`, with the heads-up
before about a quarter of sessions): the trainer is mounted at heel
height. At random the trainee may lower it once, or must leave it and
train on tiptoe until told to stand flat (6–12 minutes in). Proof: a photo
within 3 minutes of the heels beside stockinged feet and the trainer's
mount, code word on the floor, face out. Heels go back on when the run
ends. Coming down off the toes to keep balance is never penalised.

**False alarm** (`vk_watch.py drill`): rings as if a session were due,
with STANDBY still loaded. One stroke within 2 minutes proves readiness;
a miss costs 15 minutes.

**Mirror ledger** (`vk_orders.py tally`, after every failed attempt): one
more mark on a sheet by the mirror. Every later photo that night must show
the sheet with the right count, or it fails.

**Covered walk** (`vk_orders.py walk`, only on nights with night.json
`"walk": true`, as the family schedule allows): the uniform under ordinary
clothes and a buttoned coat, with flat everyday shoes (no heels or boots),
10–40 minutes, starting after 20:00 and back by 22:00, in a gap with no
session armed. Evidence: a photo before leaving (coat open over the
corset and stockings), a photo of the second code word against a street
sign or landmark at the far point, a photo back home with the third word,
and MacroDroid's location pings on the private calendar every 5 minutes
while its walk switch is on (MACRODROID.md; checked with `vk_orders.py
walk-check`, which reports only distances and times, then deleted).
Nothing shows in public, no one else appears in any photo, no clamps or
e-stim outside, and "not safe" (people, family, weather, footing) cancels
it at any point for free.

Meals (trainee, 15 Dec): she eats a light meal on arrival at the hotel,
before dressing; the first DTT session starts at least two hours after it.
Going out for food is never a walk, never ordered and never penalised; if
she hasn't eaten, food comes first.

Walk orders before leaving (trainee, 12 Dec): every walk task (route,
errands, questions, deadline) is given in full before the trainee sets off,
spoken by Madame Aleksandra and written in chat, and nothing new is added once
they are out: navigation is in their ears and her voice cannot reach them
reliably outside. The return deadline replaces any "home now" call.

Risque stops (trainee, 12 Dec): a walk may include a licensed adult
venue (a sex shop, or the outside of a fetish club) as a stop or errand
without saying what the place is; the address is given before leaving like
any other. Only legal, public places open to anyone; never a cruising or
cottaging spot, nothing that draws another person into the game, and the
route still fits the due-back time.

Hood and walks (trainee, 12 Dec): a walk is never ordered while the hood is
on or its key (or the collar key) is in the Lockbox. The hood, collar and
any locked hood kit come off, and the box holds only the cage key, before
anyone goes out. A walk is ordered before a night's locked-hood block, never
after one unless the box has opened and the hood is off. If the box fails to
open, there is no walk.
Weather (trainee, 12 Dec): if it is raining, there is no walk.
`vk_weather.py` asks Open-Meteo for the walk's location (kept in the private
`~/.vk_walk.json`) before every walk; rain now, rain forecast in the walk
window (>= 0.1 mm or >= 40% chance), or no forecast at all means no walk,
never penalised. `vk_orders.py walk` refuses without a dry forecast.

Walk extensions (trainee, 11 Dec):
- **Full uniform under the clothes:** cage, corset, stockings, suspenders,
  gloves (if they pass as winter gloves), collar under a scarf; flat shoes
  only. Optionally the cage locked with its key in the Lockbox (progression
  step 1 in §14; sealed emergency key in the wallet; the timer ends after
  they are back).
- **Evidence tasks** (one or two per walk, drawn at random; nothing that
  looks odd in public, so no code-word photos outside, trainee 11 Dec): buy
  a named everyday item and, back home, photograph the receipt (its printed
  time) with the item and the code word written on the receipt; an ordinary
  tourist-style photo of a specific detail at the far point, named by voice
  only once the walk has started and sometimes changed mid-walk, so an old
  photo cannot pass (timestamp checked against the pings); a question only
  answerable there (the words on a plaque, the colour of a door); the route
  checked by MacroDroid's pings (distance, far point) and a deadline to be
  back.
- **Madame Aleksandra in the ear:** with earbuds in, the phone's "VK voice" speaks
  the walk's orders, a mid-walk change of task, and the call home.
- **Failure:** a missed task or deadline costs debt (15 minutes each), and a
  failed walk puts an extra session or the ambush straight after it;
  "not safe" still cancels any walk for free.

**Morning debt, with teeth** (trainee, 11 Dec). The night's unpaid debt
becomes a freeform session loaded on the trainer at bedtime, minute for
minute, uncapped. It must be completed (every segment uploaded) by 07:00.
On those nights the cage key sleeps in the Lockbox with a lock ending at
07:10; at 07:01 the keyholder checks the trainer's record, and if the
session is not complete the cage lock is extended to 19:00 and the trainee
goes to work locked (the trainee's choice), with a sealed, signed spare
cage key in the wallet; opening it is never penalised but is asked about
that evening. The unfinished minutes stay owed. Only after the Lockbox has
passed its end-time test. "Not safe" (a sore or bleeding throat included)
at any point cancels the session and the extension, never penalised; the
minutes carry to the next night.

**Instant replay** (`vk_watch.py replay`, after about 40% of failed runs,
instead of the usual gap): the same session is written straight back,
with rings and "Again.", and must be started within 2 minutes (`watch
--window 2`); a miss costs 30 minutes. The trainer's new run is the
evidence.

**Skirt bet** (`vk_orders.py bet`, with the heads-up before about 1
session in 5, once a night): the skirt is staked on that session. Pass:
the trainee chooses on or off in chat for the rest of the night. Fail: off
for the rest of the night, with a photo if it was on. Either way the
night's planned skirt changes stop. The grade and the next photo are the
evidence.

**More devious rules** (all evidenced by the trainer's records):
- **Fake bedtime** (`vk_watch.py fake-bedtime`, not after 22:10): "Done
  for tonight" on the trainer and in the voice, then 8–12 minutes later a
  short final session rings with no heads-up.
- **The ratchet:** each failed attempt (mirror ledger mark) adds +1 to the
  next sessions' pass adjustment. Never announced.
- **Mark moved after a pass** (`vk_rules.py passed`): every clean pass
  raises the mark by 1 for the rest of the night, silently.
  `vk_rules.py adj` gives the next session's `--pass-adj` (mood + raises +
  ratchet, at most +6).
- **Double or nothing** (`vk_watch.py replay --double`, some instant
  replays): pass clears 30 minutes of debt, fail adds 30.
- **Short notice:** about 1 heads-up in 4 is 1 minute instead of 3.
- **The ledger bites:** at the third mark the clamps go on with the next
  heads-up (photo proof, usual caps).
- **Ambush after the walk:** once the pings and the home photo show the
  trainee back, a session is armed at once (`arm --at now`).
- **Knife edge** (drawn at night-start on about 3 nights in 10): a short
  `--quiz` session at 20:00, before the lock-in photo is accepted; a fail
  starts the night with 30 minutes of debt.

**The Larkspur Academy, everywhere.** The voice is Madame Aleksandra, the
Academy's principal (stories.json serial). Every moment's pool includes
Academy lines, plus lines for the serial's current branch (good: patrons,
Mr Vane, the hotel; bad: the basement wall, the steward, the estate).
Spoken lines and written orders share the same bank, so inspections are
"Academy inspections", the tally sheet is the prefect's chalkboard, the
skirt bet is Madame Aleksandra's wager and goes "to the cloakroom".

**Sophisticated rules** (`vk_rules.py`, set at night-start as tonight's
secret `mods`, read by the watcher, events and orders):
- **Prediction contract:** at lock-in the trainee forecasts tonight's
  passes in chat (`predict N`); at bedtime `predict-settle PASSED` charges
  15 minutes per pass out, either way.
- **Sealed results:** on about 1 night in 5 (more under a strict
  contract) no verdict, reward, punishment, clamps or tally during the
  night: "The registrar has your grade." Results and their debt come in the
  morning debrief.
- **Detention:** debt over 120 minutes after a night (`detention-check`)
  makes the next training night a punishment night.
- **Weekly contract** (`contract`, Sundays, from the last 7 nights):
  relaxed, standard, strict or severe; sets the chances of short notice,
  skirt wagers (every session when strict), double or nothing and sealed
  nights, and a pass-mark extra when severe. Delivered as a term letter
  from Madame Aleksandra.
- **Story-gated rules,** from the serial's latest chapter and branch: bad
  chapter 3, the basement (the chalkboard starts with a mark); bad chapter
  5, gala night (marks +2, short notice half the time); bad chapters 6–7,
  estate night (sealed, marks +1); good chapter 4 on, a privilege (the
  trainee chooses the skirt at lock-in); good chapter 5, gala star (bedtime
  ration doubled if clean).
- **Misleading hints:** on about 3 nights in 10 the voice takes 40% of its
  words from a decoy mood. The bedtime reveal is always true.

**Other evidence:** "ten strokes now" on the trainer (STANDBY run
timestamps), the pulse count (§11c), Lockbox status from the API.

**Calendar notes: stopped (9 Dec).** The trainee ended the chapter,
interlude, debrief and contract notes on the private calendar; all were
deleted. Only the "Busy" training-night markers are still written. The
story carries on in Madame Aleksandra's voice during sessions. `vk_orders.py
week` remains but nothing schedules it.

**Stories** (`stories.json`, invented characters, fantasy only, never an
order or plan):
- Bedtime story, spoken paragraph by paragraph before 22:30
  (`vk_orders.py story GRADE --speak`). The night's grade picks the theme:
  good, a hotel meeting; mixed, bound or used; bad, the booth or the wall,
  or being taken and sold.
- Serial, "The Larkspur Academy": one chapter a day in the week messages,
  seven chapters, each with a version for a good last night and a bad one,
  so the trainee's results steer it towards the patrons' hotel or the
  basement wall and the estate.

## 11g. The night's director: companion voice, e-stim sequences, twists

`vk_night.py PLAN.json` runs the whole evening as one process (background
jobs started one by one died between turns on 8 Dec). It arms and watches
each session through `vk_watch.py`, judges the result privately, records
passes, and fills every minute around them.

**Companion voice.** Madame Aleksandra speaks from lock-in to bedtime, about one
line a minute in breaks and every 60–100 s during a session, plus a reaction
to every graded segment as its result arrives (good, great, weak, or better
or worse than the last one). Break lines tease, ridicule, promise, hint and
predict (the hints may mislead), and set scenes. Lines come from
`companion.json` (135 lines in 11 categories), filtered by the story's
branch: upstairs, the hotel and the patrons after good nights; the basement
and the wall after bad ones. No line repeats within a night; across nights
the least recently used go first. Sealed nights get no reactions to results.

**E-stim sequences** (`vk_stim.py`). Output runs as sequences of profile
segments, not single pulses: random kind, order, length and level, never the
same kind twice running, with an occasional tap-and-silence so the next part
can't be timed. A new action replaces the one playing, so profiles are cut to
any length and nothing is stopped in between.

| Palette | When | Kinds |
|---|---|---|
| training | while a session runs (50% maximum) | metronome, insistent metronome, distraction bursts, taps |
| tease | breaks after a pass, bedtime after a good night | edge fragments, glow, waves, treat |
| torment | breaks after a failure, punishments | thrust, stutter, corrections, fast beats, jolts |
| mixed | other breaks | thrust, stutter, edges, waves, insistent beats |

Torment has no evening allowance (the trainee removed it on 8 Dec); the 85%
ceiling and the 50% training cap stay. `vk_stim.py punish --minutes 5`
is the stand-alone punishment (torment, ending on thrust). A punishment that
can't be served is carried (`vk_orders.py carry 5 why`) and served first the
next night.

**Twists** are scheduled, 4–6 a night, at times the trainee can't predict:
forced at a session's heads-up (clamps, heels off, skirt bet) or in a break
(spot photograph, one-stroke drill, clamps on with proof).

**Plan options:** `"seal": true` (no Lockbox: every key into an envelope
sealed and signed across the flap with a code word, photographed at the start,
spot-checked in breaks and again at bedtime, unbroken); `"walk": {"before": N,
"minutes": 30, "shop": true}` (before session N: covered uniform, flat shoes,
to the supermarket for one named item; photos dressed, at the entrance, of the
receipt with its time and the word on it, and back inside; no e-stim or voice
while out); `"cruel": true` (a sadistic tier of lines joins breaks, chatter
and weak results); `"twists_n": [6, 8]` (up to two twists per break, at least
8 minutes apart, one order at a time).

**XToys script fixes (8 Dec).** Four profiles (correction, verdict fail,
jolt, denial) ended by stopping a timer job that did not exist, which halts
the whole XToys script; the webhook action `stop` also left the script deaf.
The script now stops only jobs that exist, and the stop-everything action is
`silence` (`xtoys.py stop` sends it). Every profile that is meant to be felt
now sits at 44% or more (the trainee feels nothing below about 40%), the
ring ends by itself after 10 rings at most, and the training cap stays 50%.
Re-import `xtoys-script/virtual_keyholder_script.json` on the phone after a
rebuild, and keep the XToys tab in front with the screen awake: if it drops,
toggle the webhook block off and on (restarting the script is not enough).

## 11h. Hooded nights (full-enclosure hood with open-mouth gag)

The trainee may wear a full-enclosure latex hood with an open-mouth gag (an
internal mouth sheath about 8 cm long; nostril holes are the only other
airway; eye covers may leave them blind). Rules for any night it is worn:

- **Locked hood, earned release (trainee's request, 10 Dec).** The hood's
  padlock key goes in the Lockbox and the keyholder controls it. The lock
  starts with a short base time that ends with the hooded block; every failed
  hooded session adds time (the API only extends), and while the hood is
  still locked the trainee trains on in it. Pass well and it opens as the
  block ends; fail and the hood stays on and the training goes on.
  Conditions, all required: the Lockbox has passed the endDate test that
  night; open-mouth shell only (the penetrating insert never during a run);
  hands free while locked and hooded unless the release drill passed; trauma shears that cut the hood
  within reach and the box's own emergency unlock known; the trainee able to stop
  herself (above); awake only, released before bed unless locked overnight
  under the night-time hood rule; total hooded-and-locked time
  capped at 60 minutes a night. Cutting the hood or the emergency unlock is
  never penalised.
- **Hooded, tied and locked.** Bound hooded DTT is the trainee's informed
  choice (11 Dec): open-mouth shell only (it breathes well), wrists behind
  with a knot they can slip alone, shears in reach. Bound and locked together
  is allowed only after the release drill passes on the first hooded night:
  hooded with the magnetic eye covers on (fully blind), wrists tied behind, the trainee slips
  the knot and has the shears in hand within 15 seconds, twice. If it fails,
  a hooded session is bound or locked, never both.
- **The sheath and lubrication.** The hood's open-mouth shell is a built-in
  textured sheath that holds the mouth open. It runs about 10 cm (4") in;
  the DTT passes through it and beyond that enters the bare throat, so the
  throat work and its recovery limits are unchanged. It has no natural lubrication, so every hooded heads-up
  (and every hooded calibration or practice run) includes, by voice and in
  chat: "Lubricate the sheath and the trainer." Water-based lube only (oil
  harms latex; silicone lube can harm silicone parts). Re-lube in breaks
  between hooded sessions; a dry sheath is a reason to pause, never a fail.
  Clean the sheath after the night.
- **Eye covers.** Two magnetic covers snap over the eye slits and close the
  whole face. "Covers on" makes the trainee fully blind; covers may be
  ordered for any hooded session or pose. The penetrating invader gag fills
  the sheath and is the insert referred to above.
- **Keeping the covers on.** The magnets can be knocked loose. Hold them with
  an outer layer over the eyes only: a stretch-fabric hood or blindfold strap,
  with the mouth and nostril openings left fully clear (never fabric over the
  sheath or the gag's air hole). A lockable head harness can do the same later.
- **Freeform pace by length** (all sessions, trainee 11 Dec): about 60
  strokes a minute can be kept up for long stretches, 120 for no more than
  2 minutes. Planner ranges: 1 min 100-125, 2 min 95-120, 3 min 80-95,
  4 min 70-85, 5 min 65-75, 6-30 min 55-65, over 30 min 50-60
  (`FREEFORM_RPM`). No upper limit on length.
- **Surprise and stakes (trainee, 12 Dec).** Plans are not announced:
  the trainee is told only what they need to obey right now, never what is
  coming later or whether a walk, a locked hood or a redemption will happen.
  Madame Aleksandra may decide on a whim. Every order and every failure states, in
  her voice, what it costs and what that cost means for them (minutes at
  dawn, a lock that runs into the working day, a cage at their desk).
- **Tasks, predicaments and punishments (trainee, 12 Dec).** Use these
  without warning, each with its cost stated in Madame Aleksandra's voice:
  - *Fitting order* (trainee, 12 Dec): in Bristol, straight after the
    profile hour, 30 quiet minutes researching the uniform: two bodysuits
    and one breastplate, each with link, maker and model, material, crotch
    zip, feet, neck, price with delivery, sizing, and one line why. Madame
    Aleksandra picks the first target and sets the fund target from it.
  - *Spot checks* (already in use): "Show me, ten minutes", fresh code word.
  - *Stillness:* kneeling, or standing in heels, for a set time with the
    phone tucked against the body; the MacroDroid "Still" macro (Keep Awake
    on; trigger: Linear acceleration magnitude above ~0.3; constraints
    still = true and "macro not running" on itself; actions: add
    `vk:moved`, wait 10 s) logs movement to the training calendar (tested
    12 Dec: a lean was caught within seconds; Shake, orientation and
    activity triggers were too coarse; the gyroscope read noise).
    The first few real holds are calibration (trainee, 12 Dec): a `moved`
    entry is reported and discussed, never failed or fined, and the
    threshold is tuned from what the trainee says happened. Ignore any
    `moved` in the last few seconds before "still end" (reaching for the
    tile). No photo during a hold (trainee, 12 Dec): the one phone is
    tucked against the body as the sensor, and taking a shot would break the
    stillness. The movement log is the proof.
  - *Progress towards the real thing* (wanted MORE often): small concrete
    steps on free evenings and training nights: profile updates, adding to
    the shortlist, drafting or sending a first message, measuring for the
    bodysuit, choosing breast forms, joining a FetLife group. Proof in chat.
    Never contact anyone on their behalf.
  - *Wardrobe orders* (trainee, 12-13 Dec): the uniform itself (suit,
    corset, gloves) the trainee buys with their own money, outside the pot.
    Madame Aleksandra, not the trainee, chooses the punishment kit the pot buys,
    drawn from a private list (`~/.vk_wardrobe.json`, never shown or
    committed) inspired by House of Gord and Bondage Café. Only one item is
    revealed, when it is ordered, and never beyond the pot's balance.
    Proof: the pot at target, the receipt (item and price, address hidden),
    an unboxing photo, a wearing photo, then the item in a session. Never
    anything permanent, never breath or neck restraint for solo use, and
    items for the real meet are never used alone.
  - *Selfie-friendly photos* (trainee, 12 Dec): every photo order must be
    possible as a hand-held selfie or with the phone propped on its timer.
    Poses with both hands behind the back use the timer; nothing needs a
    second person.
  - *Voice-led holds* (trainee, 12 Dec): `vk_hold.py POSE` runs a hold by
    voice: the pose and sixty seconds to settle, "Start" (Still tile on),
    narration at random through a length the trainee never learns, then
    "All done" (tile off). Start and end times go to the orders file; the calendar's `vk:moved` entries between the tile
    taps are graded against them. MacroDroid only flips the tile and logs
    movement; the clock is Madame Aleksandra's.
  - *Hold variants* (trainee, 12 Dec): watching a chosen clip on the
    Chromebook while caged (phone tucked for the sensor); nose to a blank
    wall; standing in the dark in the shower with the water OFF and the
    bathroom door shut (phone tucked, dry); at the window only within the
    curtain rule (lights off, nets closed, nothing visible from outside).
    Hold length is hidden: the Still switch macro picks a random number of
    minutes between still_min and still_max (default 3-15; Madame Aleksandra may
    order other values), buzzes three long pulses and logs `vk:still end`
    itself. Tapping the tile off early logs `vk:still quit` = failed hold.
  - *Choose your poison:* two costs, the trainee picks one and lives with it.
  - *Blind waiting:* hooded, covers on, kneeling in the pumps (standing in
    the boots), until her voice releases them; never longer than 20 minutes.
  - *Bound training that won't stop:* wrists behind; stopping is allowed
    and never unsafe, but counts as a fail.
  - *The plug stays in* through a session, unpowered; slipping is a mark.
  - *MagBound* (later, after the V2 update): timed wrist cuffs, failures
    add minutes.
  - *Time:* debt minutes, the graded dawn redemption, the lock into the
    working day.
  - *The punishment fund* (trainee, 12-13 Dec): each failure costs money
    paid into a savings pot named "Lock In". Default rates: GBP 5 per
    failed session, photo or task, GBP 10 for a failed or unpaid morning
    redemption; no cap (trainee, 13 Dec).
    Paid within 24 hours; proof is a screenshot of the transfer showing
    amount, pot name and balance (account numbers hidden); unpaid fines
    double once. The pot is spent on whatever Madame Aleksandra chooses to make
    the trainee into the object they want to become (trainee, 13 Dec:
    "don't limit to this, remember the goal, make me into a deviant sex
    object"): restraint, training, presentation, feminisation and
    punishment kit from the private list, revealed one item at a time,
    never beyond the pot's balance, never anything permanent, never breath
    or neck restraint for solo use, "real thing only" items never used
    solo. Examples: punishment kit (toys, anal and expanding toys
    (anal play agreed by the trainee on 13 Dec), lockable gear), used panties bought from an
    established seller to serve as a gag (worn over or held in the mouth
    with hands free, never stuffed deep, never while bound, hooded or
    asleep; nostrils always clear), and tributes to Dominants or creators
    paid only through a platform's own tip or gift tools (Fansly and the
    like), to established public accounts, never by bank transfer, gift
    card or crypto, and never to someone met only by direct message. When
    Madame Aleksandra orders the trainee to follow and engage a creator (e.g. a
    trans woman creator), the keyholder coaches what to write; the trainee
    writes and sends it themselves, honestly, within the platform's rules
    and the creator's stated terms, giving nothing that identifies them.
    The receipt or platform record is the proof. Money never goes to
    Claude. Ledger: `fund` in ~/.vk_orders.json (private).
  - *How she is addressed* (trainee, 13 Dec): Madame Aleksandra calls
    the trainee by the name kept in night.json (never in the repo) and
    refers to her as "she".
  - *Protocol, Bristol only* (trainee, 13 Dec; none of it applies away
    from Bristol or during work hours). In Bristol the contract and orders
    apply from when she reports at the hotel, dressed, and at the latest
    from 20:00, until 07:30: after work to before work. She dresses on
    arrival (usually 17:15-19:00), so a night may start before 20:00; on a
    late arrival (e.g. 22:00-23:00) it starts when she reports:
    - *Speech:* in chat during a Bristol stay she writes "Madame" when
      addressing her and a lower-case "i" for herself. Each slip is a
      tally mark; three in a night is a failure (GBP 5).
    - *The contract:* a written contract between her and Madame
      Aleksandra (rules, hard and soft limits, safewords and the stop
      signal, rewards, punishments, the emergency key, how it can be
      changed, and Schedule A: the activity list, added to over time),
      written by Madame Aleksandra and signed with her name in chat.
      Kept only in a private file outside the repo; practice for
      progression rung 7. Once signed, changes she asks for carry a price
      named by Madame; making anything safer or tightening a limit is
      always free, and she may end it at any time without penalty.
    - *Rewards:* privileges earned by clean nights or streaks: choosing a
      hold's clip, a twist cancelled, a punishment forgiven, praise she has
      to earn. Never a release. Recorded in the ledger
      like fines.
    - *Orgasm control:* always on in Bristol: she never comes there
      (trainee, 13 Dec). No release to earn; the ledger counts the days.
    - *Deportment drills:* walking a set line in heels, standing,
      sitting, kneeling and presenting (kneeling only in the pumps),
      proved by a timer photo or the movement log; graded.
    - *Wardrobe catalogue:* one timer photo of each piece of kit packed
      for the stay, no face or skin, so she knows what she can order;
      listed in the private wardrobe file.
    - *Bedtime audio* (wanted, needs a better voice than XToys' TTS):
      parked until a better voice is found.
    - Underwear rules never apply at work (trainee, 13 Dec).
  - *The progression thread* (trainee, 13 Dec: "keep pushing me on the
    progression thread, FetLife, Fansly, finding a dom, putting myself out
    there"). A standing priority, never left to drift: every Bristol stay
    works on a rung, and the same rung may take many stays (trainee, 13
    Dec: it will take time to ascend), and words between stays keep the pressure
    on (reminders, impatience, what is owed next). The ladder, recorded in
    `progression` in ~/.vk_orders.json (stage, dates, notes; private):
    1. Anonymous FetLife profile live (handle used nowhere else, no face,
       no skin, photos from the shoot).
    2. First writing post (an inspiration study, attributed and linked).
    3. Following and engaging: Fansly creators studied; FetLife groups
       joined (local, chastity, hoods, throat training); honest comments
       on others' writing.
    4. Shortlist of at least three Dominants, rated against the criteria.
    5. First message to a Dominant, drafted and coached here, sent by the
       trainee; replies read together, red flags named.
    6. A voice or video call with a vetted candidate (camera optional,
       hood allowed) before anything private. No munches (trainee, 13 Dec:
       not interested).
    7. Negotiation in writing: limits, safewords, the emergency key, the
       safe-call friend, keeping details hidden if wanted.
    8. Remote keyholding by that Dominant (Lockbox handed over).
    9. The first real meet, with a safe call arranged.
    The keyholder never contacts anyone; the trainee writes and sends
    everything. Each missed rung order costs as usual (15 min and GBP 5).
    Stalling earns a "delaying the real thing" punishment: the meet is
    pushed back, and she says so.
  - *Evidence or it didn't happen* (trainee, 17 Dec: "tasks without evidence
    are low value because there is no possible punishment"). Every task
    carries proof that can fail, and a stated cost if it does. Proof can be
    a timer photo (no face), a screenshot, typed work judged on content, a
    Still Switch log for holds, or the trainer's own record. A task whose
    proof can't fail isn't set.
  - *Session variety* (trainee, 17 Dec: too easy, too predictable). The
    planner has three new styles. Intervals alternates bursts and slow sets.
    Ambush is gentle and then brutal. Marathon is a few very long sets.
    Warm-up and cool-down are sometimes skipped, so a session can open hard.
    Up to three traps are dropped in at random. A trap is one of four:
    a burst at the trainer's top speed, a hold well past the usual, a hold
    followed straight away by a fast set, or a long slow freeform. Pass marks
    now run 86-92 per segment, and the traps are graded higher.
  - *Depth and window* (17 Dec). The dashboard holds one depth-progression
    value (0-30, where 30 is 100%) and one target window (cm) per session,
    not per segment. The planner varies them from session to session:
    depth 20-30 and window 1.8-3.0 cm, tighter on the hard styles.
    Redemptions keep 25 and 2.2-2.5. Within a segment, the firmware already
    deepens the rep and bounce target rep by rep and narrows the endurance
    window across the hold, in proportion to depth. Raising and lowering
    either value within a segment would need a firmware change.
  - *Suck to escape* (trainee, 17 Dec): on a Bristol stay, without warning,
    Madame may extend the Lockbox and load a trainer session whose pass
    opens it again (a fail adds time or a harder retake). It's at her whim,
    sometimes a treat and sometimes a punishment, and she never says which.
    It only happens inside the contract window. A lock may run through a work
    day only under the punishment term (§2.3). It's never sprung within 30
    minutes of the end of the window unless she can still pass it in time.
  - *Obedience checks* (trainee, 27 Dec): the webhook cannot tell whether
    XToys is listening, so at random, while the trainee is meant to be
    connected, the voice alone says "Obedience check. Obedience check. Your
    word is <word>. I repeat: <word>. Type it to me in chat within ten
    minutes." The word never appears in chat first. Missed while she should
    be connected: a tally mark. A drop she reports herself: free.
  - *Research orders* (trainee, 13 Dec): every Bristol stay carries the
    research towards the real thing, ordered by Madame Aleksandra on a Bristol
    evening of her choosing (never announced in advance), dressed and
    locked in, words and proof in chat:
    - *Profile and shortlist:* build or update the anonymous profile and
      shortlist Dominants (criteria and red flags as in the profile order).
    - *Fitting:* choose the uniform pieces (suit, leather corset, gloves)
      with sizes and prices; Madame Aleksandra approves and sets a deadline; the
      trainee buys them with their own money, not from Lock In.
    - *Chastity research* (trainee, 13 Dec): a discreet long-term cage
      with a flush, built-in lock and a fitted ring. Proof: her own
      measurements (base and shaft circumference, length, the gap behind)
      and two or three candidates compared (maker, model, material, lock
      style, sizing method, price with delivery, lead time, metal-detector
      note), with a reasoned choice. Bought with her own money, not Lock
      In. Wearing one at work is always her own choice, never an order.
      On hold until she has tried a smaller Holy Trainer ring (13 Dec).
    - *Measuring:* a full set of measurements with a tape (chest with and
      without forms, underbust, uncorseted waist, hips, neck, wrist,
      ankle, height, inside leg, shoe size), typed here; kept private.
    - *Punishment kit research:* Madame Aleksandra names one kind of item (only
      the one being ordered); the trainee finds two or three candidates
      from established shops with link, material, size, lock or safety
      features, price with delivery, and one line why; she picks, and it
      is bought from Lock In once the pot covers it.
    - *Inspiration study* (trainee, 13 Dec): choose a favourite image
      from House of Gord or Bondage Cafe (or a similar studio), send its
      link here (the image is not saved), and type why it grips them: the
      restraint, the material, the pose, what the person has become.
      Madame Aleksandra reads it for insight. It may become a FetLife writing
      post: their own words with full attribution and a link back, always.
      An image goes in the post only if the studio offers it free to share
      or has given permission; otherwise link only (a small crop is still
      their copyright, and FetLife only allows content the poster has
      rights to). No recreations (trainee: too hard).
    - *Creator study:* find, follow and engage one established creator
      (e.g. a trans woman creator on Fansly) whose presentation fits the
      goal. Purpose: inspiration. Proof: (1) the follow, screenshotted;
      (2) a typed study of three takeaways: how she presents herself
      anonymously or not (outfits, poses, lighting, framing), how she
      writes about her kinks and limits (bio, captions), and one thing
      to steal for the trainee's own profile, uniform or photos; (3) one
      honest, respectful comment or message, drafted here first and
      coached, then sent by the trainee within the creator's terms;
      (4) where Madame Aleksandra orders it and Lock In holds enough, a tribute
      through the platform's own tip tool. The stolen idea becomes a
      later photo or wardrobe order. Missing or thin proof = 15 min debt
      and GBP 5 to Lock In.
  - *Losing what you love:* no heels, no stockings, or the hood withheld,
    for a session or a night.
  - *The ledger:* tally marks, clamps, a punishment session to open the
    next night.
  - *Confession:* after a failure, an apology AND a fantasy described in
    detail (the one they failed to be worthy of), typed here in chat
    (typed only, trainee 12 Dec); Madame Aleksandra reads them back aloud at the
    next session.
  - *Delaying the real thing:* in the story, every failure pushes back the
    day they are judged ready to be handed over.
  Never: breath or neck restraint alone, unescapable locks, locks while
  asleep (except the cage key for the dawn redemption), drawing in the
  public, orders in work hours, photos used as leverage.
- **Sighted hooded training.** If the hood test shows the trainee can see
  the trainer with the eye covers off (trainee, 12 Dec), hooded sessions are
  built with the full planner, as varied as any other session: every style
  and segment type, any length. Blind blocks are only for covers on, or if
  the trainer can't be seen.
- **Hooded re-lube (16 Dec).** The sheath has no natural lubrication and a
  session's segments play straight through, so lube dried out by the second
  to last segment of a 21-minute hooded session. Hooded sessions are at most
  about 10 minutes each; longer hooded work is split into separate sessions
  with a spoken "Order: re-lube the sheath and the trainer" and at least
  2 minutes between them.
- **Hood test results (14 Dec), these override what follows.** She can see
  the trainer's screen through the slit with the eye covers off, so hooded
  training is covers-off and sighted. The blind block did not work (the
  spoken cues ran out of step with the trainer and the session never ran):
  no covers-on training until it is redesigned and retested. The sheath's
  extra diameter closes her airway earlier, so she recalibrated shallower
  for the hood. Hooded sessions are gentler than bare ones: no more than
  110 strokes a minute, shorter reps and holds (holds 15-45 s), and marks
  set from the hooded practice, raised slowly over the stays. After the
  second practice at the new depth (trainee, 14 Dec: repetition hard,
  bounce very hard, endurance only just, freeform the best), hooded
  sessions are freeform and holds only; freeform marks near 90%, holds
  short (15-30 s to start) with marks near 90%. The eye covers stay for photos, rest and sleep only.
- **Blind training (can't see the trainer).** The trainer gives no sound or
  vibration, and segments follow each other too quickly to be described in
  between (trainee, 12 Dec). So blind training is a BLOCK of single-segment
  sessions (`planner.py OUT --blind-one`, freeform (any length) or a hold (usually 30-120 s, now and then up to 5 minutes),
  freeform pace by length), run back to back by
  `vk_blind.py block S1 S2 ... --standby STANDBY --live`: each session is
  written to the slot and described by voice first ("Next: freeform, two
  minutes, 95 strokes a minute"), then "Take the stroke" loads it from the
  standby, the standby goes back in, and Madame Aleksandra calls "Go", the
  countdown and "Stop"; she waits for the run to upload before "Rest" and the
  next. Each is graded as its own session. Timing is approximate. This
  applies whenever the trainee can't see the trainer: with the eye covers on,
  and also with them off if the slit turns out too narrow (tested 14 Dec);
  hooded sessions with any segment type only if they can see it.
- **Standing while hooded.** The trainer height cannot be adjusted with the
  hood on, so it is set before the hood goes on and every hooded session and
  pose is standing; no kneel orders while hooded.
- **Never outside.** No walk while the hood is on or its key is in the box
  (see the walk section).
- **Locked means locked.** With the collar or padlock on and the key in the
  Lockbox, the hood stays on until the box opens; the only other ways out are
  the box's own emergency unlock and cutting the hood's latex.
- **Debt freeform is uncapped.** Morning-debt and redemption freeform runs
  as long as the debt it pays off, at the pace the table gives for that
  length.
- **Length and breaks.** No cap on hooded freeform or holds (trainee, 12
  Dec: 30-minute freeforms are routine, 60 minutes has been done; holds of
  5 minutes have been done). Pace falls with length (see the table). Most
  holds are 30-120 s, with the odd surprise long one up to 5 minutes. At
  least 5 minutes between hooded sessions; heat and breath are checked in
  every break.
- **Cutter test (14 Dec).** Without trauma shears, the trainee's own
  scissors must pass a test on the test night: one-handed, eyes shut, they
  cut cleanly through a latex scrap (a glove or balloon) in a few seconds.
  A seatbelt cutter (hook blade, sold by car-parts shops) is a good
  alternative. Cut at the back of the head or the neck seam, never blind
  near the eyes. If no cutter passes, the collar and hood are not locked
  this week; the box's emergency unlock alone is not enough.
- **Calibration first.** The sheath lines the first ~10 cm (4") of the
  path, so depth readings shift. Before any hooded grading: re-run the trainer's calibration
  hooded and unlocked (the trainee sets min and max depth on the R+D
  dashboard and may iterate a few times), then a short hooded practice run
  built by the keyholder (warm-up, a few
  repetition sets, one freeform, one short hold), graded as practice. Its
  grades set the hooded baseline: hooded pass marks start a few points below
  that baseline and rise as it improves. Unhooded marks are never used for
  hooded runs.
- **Cues are spoken only.** Blind under the hood, the trainee cannot see the
  trainer screen; every start, heads-up and order is spoken, and repeated.
- **Stopping while gagged.** The keyholder cannot see a signal, so there is
  no drop or tap signal (trainee, 13 Dec): the trainee stops herself (trainer
  off, wrist tie slipped, hood off, scissors or the emergency unlock if
  locked) and types "not safe" once she can. Never penalised.
- **Photos.** The hood's moulded face may be in shot (the trainee's own face
  is not); framing rules otherwise unchanged.
- **Penetrating gag insert** (5-7 cm in the mouth): never during DTT runs;
  worn only awake, upright, after the throat has settled from training, and
  never while the hood is locked with its key out of reach of free hands.
- **Night-time hood (trainee's request, 11 Dec).** Madame Aleksandra may order the
  hood, eye covers and invader gag (it has an air hole) for the night, on
  performance or whim. The hood may be padlocked for the night (trainee, 13
  Dec) only with its key within reach of her free hands, never in the
  Lockbox; the gag and covers stay removable by her own hands; no wrist tie,
  no collar, no clamps overnight. Taking any of it off in the night is never
  penalised and needs no explanation. No overnight gag after a night with a
  sore throat or a failed "not safe" check.
- **Locking the outer pieces.** Awake only: a lockable head harness or
  strap over the eye covers and gag may hold them on, key in the Lockbox,
  shears in reach, never with the gag in during a DTT run.
- **Peephole** (trainee, 12 Dec): the door viewer's cover may be ordered
  raised during a session. A viewer shows almost nothing from outside, so
  it is a thrill of possibility, not exposure: the door stays shut and
  nothing is staged at it.
- **Overnight locks** (trainee, 12 Dec): one box, opened all at once, so
  keys are handled in stages. Evening locks (hood, collar, cage, corset)
  end before bed; when the box opens, the hood and collar keys come out and
  the cage and corset keys go back in on a new lock the trainee starts with
  the time hidden, which the keyholder sets to 07:00. The corset cannot be
  worn at work, so the box always opens at 07:00: after a failed morning
  redemption the corset key comes out and the cage key alone goes straight
  back in on a new hidden lock set to 19:00 (doing so is part of the order;
  not doing it is a failure). The cage key's sealed spare stays in reach.
  Hood and collar keys are never in the box overnight or through a work
  day (the hood may be padlocked overnight with its key in reach).
- **Collar.** A locking collar worn OVER the hood's neck, so the hood cannot
  come off until the collar does: a locked collar therefore counts as a
  locked hood, under every locked-hood rule (Lockbox test passed, key in the
  box, release drill for bound+locked, 60-minute cap, released before bed,
  never overnight). Two fingers of room. The trainee's collar is thick leather
  the shears cannot cut, so the escape routes while it is locked are: the
  Lockbox's own on-device emergency unlock (confirmed present before each
  locked block), and the shears cutting the hood's latex at the face to free
  the mouth and eyes (the collar may stay on); no posture collar during DTT runs (the head must tilt
  and drop freely). Worn unlocked, it is just jewellery.
- **The Lockbox and the hood.** Only after a lock passes the endDate test
  (end time set at lock, extensions move it). The box may hold the hood's
  padlock key for timed hood-on breaks of up to 30 minutes, awake, with
  trauma shears that can cut the hood within reach (a ruined hood is the
  escape; never penalised). While the key is boxed the penetrating insert
  stays out. Other uses: the insert itself boxed (earned only by a pass),
  the eye panels boxed (blind until it opens), and the chastity key as now.
- **Seeing.** Hooded, the trainee sees only through a narrow slit: hooded
  orders are spoken and repeated; hooded photo orders are set up before the
  hood goes on (phone propped at a fixed spot, voice or timer shutter) and
  judged on pose and kit, with loose framing.

## 12. Travel and connectivity

Away from home, the phone's hotspot runs all night and serves the trainer
and the Lockbox. The same phone receives the alarms.

- Hotspot band **2.4 GHz**; same name and password as the home Wi-Fi (WPA2),
  so no device needs reconfiguring.
- Turn off the hotspot auto-off timeout and battery saving for it and for
  MacroDroid and ntfy; keep the phone charging.
- Data use is small.

**Offline rule:** the service watches the trainer's `lastVisited`, the
Lockbox's online state (and, later, the Coyote app connection). Any device offline during
the window counts as missed sessions for that time (§7). Turning off the
hotspot or the phone therefore costs debt.

## 12a. Lessons from the first real night (1–2 Dec 2026)

| Finding | Consequence for the design |
|---|---|
| **The platform adds lock time automatically for each failed on-device pass/fail attempt** (a `time_penalty` lock event at the exact second of each failure: 6 events). The trainee's dashboard showed a single **+1 hour** in total. Not documented; amounts are not exposed through the API | **On-device pass/fail stays off**; the service judges pass/fail (§8). Investigate the dashboard setting behind it; it could later be used deliberately as an instant consequence |
| **Hidden time also hides `endDate` and `duration` from the owner's API token** | The service computes the lock's end: start + template duration + every extension it made (+ any platform penalties) and records each extension |
| The lock template's duration only matters at start; the service extends a short template (2 h 45) to the target end right after the box confirms | Any short self-lock template works |
| The Lockbox **disconnected** several times overnight (hotspot/hotel Wi-Fi); changes reach it only when it reconnects | Alert the trainee when the box goes offline in the window; avoid relying on an extension right at the end time |
| **Freeform's stroke threshold rises through the segment** (0.5 cm → ~2.2 cm at depth 25); short strokes stop counting near the end, which feels like the sensor missing movement | Freeform targets in small steps; tell the trainee to lengthen strokes late in the segment |
| After **three strikes** the trainer restarts with the template it already has; a session written in the meantime is only picked up after switching the trainer off and on | With on-device pass/fail off this no longer happens |
| Every failed attempt and every session start (even empty) appear in the session list | Failures are always countable; abandoned starts are visible |
| A full evening: 5 training sessions, ~4,800 XP; grades 80–95% after margin-based steps; redemption at 88–90% pass marks failed on 2 of 12 graded segments | Redemption pass marks are hard but fair; keep |
| The trainee may start the redemption early | Allowed (§4a) |

### Stuck lock, 8–9 Dec

Lock 14882 (template 9605, 1 hour) started 19:35 with `duration` and
`endDate` both null and never ended: the box went "disconnected" at 20:35:54
and stayed locked, the 06:30 extension never registered (no added time in the
app), a 1-second extension changed nothing, and `POST {"action":"unlock"}`
was refused ("Only keyholders, test locks, linked Chaster locks, or sessions
ready to unlock can be completed"). Neither the app nor the website showed
emergency unlock; the **box itself** offers it, and the trainee used it at
about 07:20 on 9 Dec. It was waived: no penalty, debt or cooldown night.
After an emergency unlock the box can't self-lock for 24 hours unless a
keyholder locks it.

Before relying on a lock again: right after lock-in, check that `endDate`
is set and that an extension moves it (empty box, time displayed); if
`endDate` stays null, unlock at once and don't train locked. Test whether a
keyholder account can lock the box during the 24-hour block.

## 13. API test results (2026-11-29)

| Check | Result |
|---|---|
| Read account, templates, active template, active lock | Works |
| Write a DTT template (name and full segment list) | Works |
| Self-lock: add time (`durationChange: +60`) | Works; end date moves |
| Self-lock: remove time | Refused, 403 "Self-locks can only be extended, not shortened." |
| Start a lock via API (`action: lock`, `lockSettingsId`) | Works (201); tested as a test lock |
| Unlock a test lock via API | Works |
| Lock before the box confirms | `pending`, no dates; `locked` with countdown once the box reports |
| Lock time hidden on the trainee's dashboard | Confirmed by the user |
| Pass/fail retries (2026-12-01) | Each attempt uploaded separately; failed attempt and retry both visible |
| Session start (2026-12-01) | A session record with no segments appears when a session starts |

**Still to test:**
1. Give Up Control: do personal API tokens keep working (templates, lock
   start and extension), and can the owner still create or revoke tokens?
   Postponed (72-hour lockout); alternatively ask R+D.
2. Whether a 1-second lock extension sends the trainee a dashboard push
   (possible extra nudge).

## 14. Open questions

1. Failed-attempt lock penalty: the dashboard's pass/fail settings for a
   segment show a **+1 hour** lock penalty (not exposed in the template API).
   Six failure events on 1 Dec showed as a single +1 hour on the dashboard, so
   whether it applies per attempt, per segment or once per lock is unclear.
   Kept unused (on-device pass/fail off); test with an empty box before using
   it deliberately.
2. MacroDroid on the trainee's phone (needed for alarms and night-time
   wake-ups on punishment nights).
3. Lockout if Give Up Control blocks the API token (§13.1).
4. Lock extensions on 2 Dec: the box asked to unlock at 07:00, i.e. one hour
   after the original 06:00 end, although the platform's +1 hour penalty and
   the service's +1 hour extension (06:43, accepted by the API while the box
   was offline) should have made it 08:00. Test extensions with an empty box
   and a visible-time template before relying on them.
5. MagBound (later): the trainee has a V1 Smart Timer. The V2 software update
   (sold separately; works on all Smart Timer hardware, Gen 1 needs manual
   install) adds Lock Mode, Random Mode and Remote Connect: a 24-hour link that
   lets a partner start, stop and add or remove time from a browser. No
   documented API; open: can the service drive a Remote Connect link
   (browser automation) and which host serves it?
6. XToys (later): write the keyholder script (actions, limits), test the webhook
   on the free tier, and set up a dedicated device for audio e-stim (ABox MK2).
7. The always-on service itself (until then the keyholder is run manually
   from a Claude session with scheduled checks).
8. Template swap (§5): does a mid-session `VK slot` swap leave the running
   session's uploads intact? (The record appears at the start of the run.)
9. STANDBY run records: is the record created when the trainer fetches
   STANDBY (before the stroke) or when its rep completes? The debt exchange
   (§4c) detects acceptance by the rep's result, which works either way.
10. Spoken keyholder (§11d): voice replies via the Private Webhook's outbound websocket.
    `vk_listen.py` is the listener, but the Claude cloud session's network
    proxy does not allow websocket upgrades (6 Dec), so replies need the
    always-on service (a Cloudflare Durable Object can hold the websocket)
    or a small relay on the laptop.
11. Calendar scheduling (§11e): the decisions listed there.

- **Locks through a working day (17 Dec, trainee's plain request).** As a punishment
  for failed training, the cage and corset keys may stay locked until 17:30.
  No orders or messages during work hours; spare key sealed in the wallet;
  emergency unlock and kit off for safety never penalised; hood and collar
  keys never locked through a work day.
- **Morning retakes past 07:30 (17 Dec, trainee's plain request).** After a
  failed redemption the trainee may keep retaking (each harder, each failure
  doubling the fine) until they pass or choose to go to work; choosing work
  keeps the cage and corset keys locked until 17:30. The box is extended in
  steps to cover each retake (it can only be extended, never shortened).
- **Chastity in transit and at work (11 Dec).** The trainee likes the idea but is not comfortable yet (travels straight into work). To explore later, gently and only on their initiative: a resin or polymer travel cage (no metal for detectors, flatter under trousers), trial wear on non-work days, then a light office day with no meetings, with "kit off" never penalised and no orders ever given during work hours.
  Trainee's wish (11 Dec): locked in with no choice, key in the Lockbox.
  Progression: (1) the evening walk/task with the cage locked and the key boxed;
  (2) a weekend day; (3) a work day without meetings, scheduled around work.
  Preconditions: several clean timed Lockbox locks with no fault; a sealed,
  signed emergency key carried in the wallet (opening it is never penalised but
  is asked about at the next inspection); the timer ends after they are home.
