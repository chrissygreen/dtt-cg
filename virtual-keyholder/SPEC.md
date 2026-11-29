# Virtual Keyholder — Design Spec (draft 2)

A service that acts as the trainee's keyholder: it plans Deepthroat Trainer
(DTT) sessions, reads the results, adapts difficulty, and adjusts the Lockbox
(LKBX) lock time. Phase 1 needs no firmware change; it runs entirely on the
R+D Dashboard API.

## 1. Goals and decisions

| Topic | Decision |
|---|---|
| Training goal | Overall improvement across all four modes, weighted towards weaknesses |
| Feel | A virtual keyholder: sessions vary unpredictably; some segments deliberately push boundaries |
| Session length | 15–30 minutes in total, **always** including a warm-up and a cool-down |
| Frequency | Default 2 sessions per window; adjustable up or down; several per day allowed |
| Window | 20:00–06:00 Europe/London (follows GMT/BST); daytime is a break |
| Who sets limits | The keyholder only. The trainee cannot change limits, templates or schedule |
| Bad sessions | Pass/fail is part of the response |
| Failed segment | +1 hour, including failed push segments |
| Three strikes | Counts as 3 failures (+3 hours); that session is not repeated |
| Deliberate stop | Punished (see §8) |
| Missed session | +1 hour per session missed when a window closes |
| Reward | 1 XP (dashboard `points`) = 1 minute off the lock |
| Lock reaches zero | Unlocks automatically |
| Daily cap | None |
| Failure visibility | Count every failure (see §6) |
| Hosting | Always on; choice still open (see §11) |

## 2. Platform facts this design relies on

### Trainer (DTT)
- Grade in every mode = % of time inside the target zone.
- Results: `GET /api/v1/dtt/sessions` (newest first, `limit`/`offset`, no date
  filter). Per segment: `type`, `passed`, `percentGrade`, `points`,
  `durationMeasured/Target`, `repsMeasured/Target`, `speedMeasured/Target`,
  `targetDepth`, `targetWindow`, `longestDeepthroat`, `strokeLength`,
  `distanceTravelled`, `order`.
- Plans: `PATCH /api/v1/dtt/templates/{id}` replaces the whole segment list
  (1–100 segments); `POST /api/v1/dtt/templates/{id}` activates it. There is
  no create endpoint, so the service rewrites pre-made "slot" templates.
- **Per segment:** `type`, `duration` (reps for Repetition/Bounce, seconds for
  Endurance/Freeform), `speed` (1–1000), `repeat`, `passFailEnabled`,
  `passGradeThreshold`, `failureText`.
- **Per template only:** `targetDepth` (% of calibrated range), `targetWindow`,
  `handsFreeMode`, `name`, `message`. Depth and zone size vary per *session*,
  not per segment.
- The device downloads the active template at session start (Preflight).
  Offline, it replays its cached last session and queues results.
- **Three strikes (stock firmware):** after the third failure of a segment the
  device shows "YOU FAIL" for 5 s, then goes back to Preflight, downloads the
  active template again and **restarts the session**
  (`software/firmware/src/state/machine.h`). The firmware already counts
  failures per segment (`session.segmentFailureCounts`) but does not upload
  that count.
- Advanced template features (more than 3 segments, repeat, pass/fail,
  hands-free) depend on the **editing account's** Ultra subscription, not the
  trainee's.

### Lockbox (LKBX)
- **Lock types:**

  | Type | Who can edit, shorten or unlock remotely |
  |---|---|
  | Keyholder lock | The keyholder only |
  | Test lock | Any authorised user; no stats or leaderboard |
  | Self-lock | Nobody. Cannot be edited, shortened, abandoned or unlocked remotely (the API allows the owner to *extend* only) |
  | Local lock (started on the device) | Cannot be changed from the dashboard at all |

  **So the virtual keyholder must run a keyholder lock.** A self-lock would
  block rewards and automatic unlocking, and could only take penalties.
- Keyholders must be assigned **before** a lock starts; they cannot be added
  to a running self-lock.
- API: `PATCH /api/v1/lkbx/session/current` with `durationChange` (seconds,
  +/-) and `targetUserId`; `POST /api/v1/lkbx/session/current` with
  `action: lock|unlock`; `GET /api/v1/lkbx/session/current?targetUserId=`.
  Changes reach the box live.
- **Built-in trainer link:** a lock template can **Enable Deepthroat
  Training**, deducting a set number of minutes per training XP.
- **Give Up Control** (trainee's Settings → Advanced): transfers control of
  all the trainee's devices to the keyholder. Permanent consent means only the
  keyholder can return control.
- Emergency unlock: software unlock on the device can be hidden by the
  keyholder in the lock template; the hardware backplate fail-safe can never
  be disabled. Tamper sensors notify the keyholder.
- Limits: Ultra token required; 60 requests/minute; no webhooks (poll).

## 3. Accounts and control

```
 Trainee account ──partner link + Give Up Control (permanent)──▶ Keyholder account
   owns the DTT and LKBX                                         Ultra subscription
   no editing rights                                             API token used by the service
```

- The service acts **as the keyholder account**, using its token. That account
  needs Ultra (API tokens, and advanced templates on the trainee's behalf).
- Locks are started as **keyholder locks** with the keyholder account in
  `keyholderIds`.
- **XP reward:** the lock template's built-in **Enable Deepthroat Training** is
  set to 1 minute per XP, so the platform applies rewards itself, live. The
  service then handles penalties and unlocking only, and must **not** also
  deduct XP (that would count it twice). If the built-in deduction turns out
  not to work with API-written templates, the service deducts XP instead.

## 4. Architecture

```
            ┌──────────── Virtual Keyholder service (keyholder token) ─────────────┐
 Scheduler ─┤ Planner (difficulty + randomness) → Template writer (PATCH+activate) │
            │ Poller → Result store → Evaluator → Consequence engine (lock time)   │
            │ Audit log + notifications                                            │
            └──────────────────────────────────────────────────────────────────────┘
                     │ Dashboard API                         │ Dashboard API
                  DTT (fetches template at session start)  LKBX (live)
```

- The result store keeps every session permanently.
- Each planned session stores its random seed, so any session can be
  explained and reproduced.

## 5. Schedule

```yaml
timezone: Europe/London
windows:
  - days: [mon, tue, wed, thu, fri, sat, sun]
    opens: "20:00"
    closes: "06:00"            # crosses midnight; belongs to the evening it opened
sessions_per_window: 2         # keyholder can change; may differ per day
min_gap_minutes: 20            # rest between sessions in a window
session_minutes: { min: 15, max: 30 }
missed_session_penalty_minutes: 60
```

- **Session N+1 is planned as soon as session N's results arrive.** The poller
  runs every 2 minutes inside a window and every 30 minutes outside it.
- **Replay guard:** a session started before the next plan is active, or run
  offline from the cache, is matched to the template version it ran. Replays
  earn no progression and no XP reward from the service; their failures still
  count. (Built-in XP deduction cannot tell replays apart; acceptable, or the
  service adds back the minutes.)
- **Fitting the window:** if the remaining sessions plus gaps will not fit
  before 06:00, later sessions shrink towards 15 minutes; none is dropped.
- **Missed session:** when a window closes, each planned session not completed
  adds 60 minutes.
- **Outside windows:** nothing is due. A session done then is accepted and
  counted but never required.

## 6. Counting failures and three strikes

Two problems with on-device pass/fail on stock firmware:
1. Retries after a failure most likely **overwrite** each other in the upload,
   so the API may only show the final attempt.
2. After three strikes the device **restarts the same session** within about
   5 seconds, far faster than the service can swap in a new plan.

| Option | How | Every failure counted? | Three strikes ends the session? | Firmware change |
|---|---|---|---|---|
| A. Test | Deliberate fail-then-pass and three-strike sessions; inspect the API | Shows whether B/C are needed | — | No |
| B. Service pass/fail | Pass/fail off on the device; the service applies the threshold to each segment's grade. A failed segment returns in the next session; its third failure costs the third hour and it is then dropped | Yes | Yes (across sessions, not immediately) | No |
| C. Own firmware | Upload each attempt with its failure count; after three strikes go to the finish screen instead of restarting | Yes, with immediate retries | Yes, immediately | Yes (small: `machine.h` and the upload payload) |

Plan: run A; use B in phase 1; move to C in phase 2. C matches the intended
behaviour exactly: immediate retries on the device, three strikes = +3 hours,
session ends and is not repeated.

## 7. Planner — difficulty and randomness

### 7.1 Skill model
For each mode (Repetition, Bounce, Endurance, Freeform) track a level for each
setting, plus session-wide `targetDepth` and `targetWindow`:

| Setting | Step | Harder when |
|---|---|---|
| duration (reps or seconds) | +10% | higher |
| speed | +5% | higher |
| targetWindow | −0.25 cm | smaller |
| targetDepth | +5 points | higher |

All values are clamped to the keyholder's ceilings (§9).

### 7.2 Progression (staircase)
Per mode, on the average grade of its **main** segments over its last 3
counted sessions:

| Condition | Action |
|---|---|
| average ≥ 88% and all segments completed | raise one setting one step (rotate duration → speed → window; depth every 3rd raise) |
| 70–88% | hold |
| < 70% | lower the setting last raised by one step |
| stopped or abandoned session | lower one step; no raises for the next 2 sessions |
| no counted session for 7+ days | lower one step per week missed |
| every 4th week | deload: one step down everywhere for the week |

At most one raise per mode per session. Push segments never move levels on
their own.

### 7.3 Session shape
Every session is 15–30 minutes (the length itself is random) and always has:

1. **Warm-up** (always first): 1–2 easy segments, 2 steps below level, about
   15–20% of the session's time. Also a readiness check: >15 points below
   its usual grade marks an "off day", and that session's main segments are
   not used to lower levels.
2. **Main block:** as many segments as fit, typically 2–6. Mode chosen with
   weights inversely proportional to each mode's recent grade (weakest most
   likely), at least 2 different modes. Each value jitters ±1 step around the
   level.
3. **Push segment** (~20% of sessions; never in the last session of a window):
   one segment 2–3 steps above level on one setting, inside the ceilings.
   Depth pushes at most once a week.
4. **Cool-down** (always last): 1–2 easy segments, about 10–15% of the time.

Main and push segments are shuffled between the warm-up and cool-down.
Session-wide depth and zone are drawn around the current levels (±1 step),
occasionally (~15%) a harder-depth session.

**Timing estimates:** Endurance and Freeform durations are in seconds. For
Repetition and Bounce the planner estimates seconds per rep from that mode's
history (`durationMeasured / repsMeasured`), with a conservative default until
there is enough history, and keeps the total inside 15–30 minutes.

**Anti-anticipation:** neutral names on the device (`name: "Session"`), hands-
free on, completion and failure texts drawn from a keyholder-written list, and
no fixed weekly pattern; the only fixed points are the windows.

### 7.4 Pass/fail thresholds
- Main segments: threshold drawn from a keyholder range (default 65–80%).
- Push segments: default 50–60%; a failure costs the full hour.
- Warm-up and cool-down: no pass/fail.

## 8. Consequence engine (lock time)

| Event | Default | Applied by |
|---|---|---|
| XP earned | −1 min per XP | Built-in Lockbox setting (service as fallback) |
| Failed segment (incl. push) | +60 min | Service |
| Three strikes | +180 min (3 failures); session not repeated | Service |
| Deliberate stop / abandoned session | +60 min per segment not completed | Service |
| Missed session (window closed) | +60 min per session | Service |

- **Stop vs abandoned:** the API cannot tell a deliberate stop from a flat
  battery or a crash, because the device simply stops uploading. Both count
  the same: each planned segment with no result when the session times out
  (planned length + 30 minutes, or the window closing) counts as failed.
- Penalties for one session are combined into one `durationChange` call.
- **Automatic unlock:** after every change the service reads the active lock.
  If the remaining time is zero or below, it sends `action: unlock`. A
  `durationChange` can never take the duration to zero itself, so the service
  limits a reduction to the time remaining and then unlocks.
- No daily cap. A notification goes out when the lock grows by more than 24
  hours in a day, so large changes are never unseen.

## 9. Keyholder ceilings and safety

```yaml
ceilings:
  target_depth_max: 85          # % of calibrated range
  target_window_min_cm: 1.5
  speed_max: { repetition: 40, bounce: 30 }
  freeform_rpm_max: 60
  endurance_seconds_max: 120
  session_minutes_max: 30
  sessions_per_window_max: 4
  push_steps_max: 3
```

- Nothing ever exceeds the ceilings, including push segments.
- Depth never rises straight after a failure, an off day, or a gap.
- No push segment in the last session of a window (fatigue late at night).
- **Recommendation:** because stopping is now punished, keep the Lockbox's
  software Emergency Unlock enabled in the lock template, so a real emergency
  never depends on the service. The hardware fail-safe always remains.
- Every change (plan, level, lock time, unlock) goes to the audit log with its
  reason and seed.

## 10. Phases

1. **API only:** scheduler, planner, poller, store, evaluator, consequence
   engine, audit log, notifications. Service pass/fail (§6 B). Run test A.
2. **Own firmware:** upload attempt counts; three strikes ends the session;
   close device-side escape routes (Wi-Fi reset and skip presses only with
   keyholder approval; record stopped and offline sessions).
3. **Live layer (optional):** phone app over Bluetooth for live adjustment and
   performance-linked punishment, with hard device-enforced limits.

## 11. API test results (2026-11-29, single trainee account, Give Up Control off)

| Check | Result |
|---|---|
| Read account, templates, active template, active lock | Works |
| Write a DTT template (`PATCH /dtt/templates/{id}`, name and full segment list) | Works |
| Self-lock: add time (`durationChange: +60`) | Works; end date moves |
| Self-lock: remove time (`durationChange: -60`) | Refused, 403 "Self-locks can only be extended, not shortened." |
| Start a lock via API (`POST /lkbx/session/current`, `action: lock`, `lockSettingsId`) | Works (201); tested with `isTestLock: true` |
| Unlock a test lock via API (`action: unlock`) | Works |
| Lock state before the box confirms | `pending`, no `startDate`/`endDate`; becomes `locked` and starts the countdown only when the box reports locking. Usable for lock-in compliance |

Lock fields seen that the design can use: `isDeepthroatEnabled` and
`deepthroatTimeReduction` (built-in XP deduction), `dtt_condition_is_enabled`,
`dtt_condition_goal_seconds` and `dtt_cumulative_seconds` (built-in training-time
condition), `isShameEnabled`/`shameTimeAdd`, `isFrozen`/`freezeReason`,
`requiresUnlockPermission`, `breakPenalty`, `isRandomDuration`,
`isTimeDisplayed`, `revealTimeBeforeUnlock`.

The account's template list contains ~100 AI Schedule-generated templates
("Balanced …"), consistent with the AI Schedule creating sessions in batches.

**Still to test:**
- Give Up Control: do personal API tokens keep working, and can the owner
  still create or revoke tokens? (Postponed: it locks the owner out of the
  dashboard for 72 hours. Ask R+D, or test when convenient.)
- Built-in XP deduction on a self-lock.
- Whether pass/fail retries are uploaded separately or overwrite each other.

## 12. Open questions

1. **Keyholder account:** a dedicated account for the virtual keyholder, or
   the real partner's account? Either way it needs Ultra.
2. **Hosting** (always on):

   | Option | Rough running cost | Notes |
   |---|---|---|
   | Serverless cron (e.g. Cloudflare Workers + D1) | Free tier likely enough; ~US$5/month paid plan | No server to maintain; 2-minute polling fits easily |
   | Small VPS (e.g. Hetzner, DigitalOcean) | ~£4–6/month | Full control; you maintain the OS |
   | Home machine (e.g. Raspberry Pi) | One-off hardware + electricity | Depends on home power and internet |

   Prices are approximate and need checking before deciding. Recommended:
   serverless cron.
3. **Built-in XP deduction:** confirm it works with API-written templates and
   counts replays (affects §3 and §5).
