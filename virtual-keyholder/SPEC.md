# Virtual Keyholder — Design Spec (draft 1)

A service that acts as the trainee's keyholder: it plans Deepthroat Trainer
(DTT) sessions, reads the results, adapts difficulty, and adjusts the Lockbox
(LKBX) lock time. Phase 1 needs no firmware change; it runs entirely on the
R+D Dashboard API.

## 1. Goals and decisions

| Topic | Decision |
|---|---|
| Training goal | Overall improvement across all four modes, weighted towards weaknesses |
| Feel | A virtual keyholder: sessions vary unpredictably; some segments deliberately push boundaries |
| Frequency | Default 2 sessions per evening/overnight window; adjustable up or down, several sessions per day allowed |
| Timing | Sessions happen inside scheduled windows (evening/overnight); daytime is a break, not a miss |
| Who sets limits | Keyholder/partner only. The trainee cannot change limits, templates or schedule |
| Bad sessions | Pass/fail is part of the response |
| Lock penalty | 1 hour per failed segment (default) |
| Lock reward | 1 XP earned = 1 minute off the lock |
| Missed sessions | Supported but **off by default**; configurable penalty per missed window |
| Daily cap | None |
| Failure visibility | Count every failure if the API allows it (see §6) |

## 2. Platform facts this design relies on

- Grade in every mode = % of time inside the target zone (`timeInsideWindow /
  (timeInsideWindow + timeOutsideWindow)` in the firmware).
- Results: `GET /api/v1/dtt/sessions` (newest first, `limit`/`offset`, no date
  filter). Per segment: `type`, `passed`, `percentGrade`, `points`,
  `durationMeasured/Target`, `repsMeasured/Target`, `speedMeasured/Target`,
  `targetDepth`, `targetWindow`, `longestDeepthroat`, `strokeLength`,
  `distanceTravelled`, `order`.
- Plans: `PATCH /api/v1/dtt/templates/{id}` replaces the whole segment list
  (1–100 segments) and `POST /api/v1/dtt/templates/{id}` activates it. No
  create endpoint, so the service rewrites one or more pre-made "slot"
  templates.
- **Per-segment settings:** `type`, `duration` (reps for Repetition/Bounce,
  seconds for Endurance/Freeform), `speed` (1–1000), `repeat`,
  `passFailEnabled`, `passGradeThreshold`, `failureText`.
- **Per-template only:** `targetDepth` (% of calibrated range), `targetWindow`,
  `handsFreeMode`, `name`, `message`. Depth and zone size therefore vary per
  *session*, not per segment.
- The device downloads the active template only at session start (Preflight).
  Offline, it replays its cached last session and queues results.
- Lock: `PATCH /api/v1/lkbx/session/current` with `durationChange` (seconds,
  +/-) and `targetUserId`. Shortening requires the **keyholder's** token.
  Changes reach the box live (MQTT).
- Control: the trainee's account has **Give Up Control** enabled (Permanent),
  so only the keyholder can edit toys, templates or settings.
- Limits: Ultra token required; 60 requests/minute; no webhooks (poll).

## 3. Architecture

```
            ┌──────────── Virtual Keyholder service (keyholder's token) ───────────┐
 Scheduler ─┤ Planner (difficulty + randomness) → Template writer (PATCH+activate) │
            │ Poller → Result store → Evaluator → Consequence engine (lock time)   │
            │ Audit log + keyholder notifications                                  │
            └──────────────────────────────────────────────────────────────────────┘
                     │ Dashboard API                         │ Dashboard API
                  DTT (fetches template at session start)  LKBX (live)
```

- **Result store** keeps every session permanently (own history).
- **Seeded randomness:** each planned session stores its random seed, so the
  keyholder can audit or replay exactly why a session looked the way it did.

## 4. Schedule and boundary times

```yaml
timezone: Europe/London
windows:                     # sessions are only due inside a window
  - days: [mon, tue, wed, thu, fri, sat, sun]
    opens: "19:00"
    closes: "03:00"          # crosses midnight; belongs to the evening it opened
sessions_per_window: 2       # keyholder can change; may differ per day
min_gap_minutes: 20          # rest between sessions inside a window
max_session_minutes: 45      # planner never builds a longer session
missed_window_penalty_hours: 0   # 0 = off (default); e.g. 4 to enable
```

- **Session N+1 is planned as soon as session N's results arrive.** During a
  window the poller runs every 2 minutes; outside windows every 30 minutes.
- **Replay guard:** if a session is started before the next plan is active
  (or offline, from the cache), its results are matched to the template
  version it ran. Replays are recorded but do not count towards progression
  or rewards. Failures in a replay still count.
- **Last-chance window:** if the window will close before the remaining
  sessions plus gaps fit, the planner shortens them rather than dropping one.
- **Daytime:** outside windows no session is due. A session done outside a
  window is accepted, logged, and counted, but never required.
- **Missed window** (when enabled): fewer completed sessions than
  `sessions_per_window` when the window closes → penalty per missing session.

## 5. Planner — difficulty and randomness

### 5.1 Skill model
For each mode (Repetition, Bounce, Endurance, Freeform) track a level for each
setting: `duration`, `speed`, plus session-wide `targetDepth` and
`targetWindow`. A setting's level maps to a value through step sizes:

| Setting | Step | Harder when |
|---|---|---|
| duration (reps) | +10% | higher |
| duration (seconds) | +10% | higher |
| speed | +5% | higher |
| targetWindow | −0.25 cm | smaller |
| targetDepth | +5 points | higher |

All values are clamped to the keyholder's ceilings (§7).

### 5.2 Progression (staircase)
Evaluated per mode after each counted session, on the average grade of that
mode's **main** segments over its last 3 counted sessions:

| Condition | Action |
|---|---|
| average ≥ 88% and all segments completed | raise one setting one step (rotate duration → speed → window; depth every 3rd raise) |
| 70–88% | hold |
| < 70% | lower the setting last raised by one step |
| abandoned session | lower one step; no raises for the next 2 sessions |
| no counted session for 7+ days | lower one step per week missed |
| every 4th week | deload: one step down everywhere for the week |

At most one raise per mode per session. Push segments (§5.4) never raise or
lower levels on their own.

### 5.3 Session shape (randomised)
Each session draws from these rules with its seed:

1. **Warm-up** (always): one easy segment, 2 steps below level, random mode.
   Used as a readiness check: >15 points below its usual grade → the session
   is "off day" and its main segments are not used to lower levels.
2. **Main block:** 2–5 segments (random). Mode chosen with weights inversely
   proportional to each mode's recent grade (weakest mode most likely), with
   at least 2 different modes per session. Each segment's value jitters ±1
   step around the level.
3. **Push segment** (random, ~20% of sessions, never in the last session of a
   window): one segment 2–3 steps above level on one setting, still inside
   ceilings. Depth pushes are allowed at most once per week.
4. **Order:** main and push segments shuffled; warm-up first, cool-down last.
5. **Cool-down** (≈50% of sessions): one easy segment.
6. **Session-wide depth and zone:** drawn per session around the current
   levels (±1 step), occasionally (~15%) a harder-depth session.
7. **Volume:** total duration kept under `max_session_minutes`.

Anti-anticipation:
- Neutral names on the device (`name: "Session"`, segments unnamed) and
  hands-free mode on, so the screens give away little in advance.
- Randomised completion message and failure texts from a keyholder-written
  list.
- No fixed weekly pattern; the only fixed points are the windows.

### 5.4 Pass/fail
- Main and push segments have pass/fail on. Threshold drawn per segment from
  a keyholder range (default 65–80%), pushes default 50–60%.
- Warm-up and cool-down: pass/fail off.
- On-device behaviour (unchanged firmware): a failed segment repeats until
  passed; three failures in a row restart the whole session.

## 6. Counting failures (open: depends on the API)

The device uploads one result per (session, segment) and the server upserts,
so retries after a failure most likely **overwrite** each other: the API may
only ever show the final, passed attempt.

| Option | How | Sees every failure? | Firmware change |
|---|---|---|---|
| A. Test first | Run a deliberate fail-then-pass session and inspect the API | Tells us whether B/C are needed | No |
| B. Virtual pass/fail | Pass/fail off on device; the service applies the threshold to the final grade and schedules the failed segment again in the next session | Yes, but retries happen next session, not immediately | No |
| C. Attempt counter | Our firmware adds `attempt` to each upload, or uploads each failed attempt as its own record | Yes, with immediate on-device retry | Yes (small) |

Plan: do A first. If failures are hidden, use **B** in phase 1 and **C** once
we run our own firmware.

## 7. Keyholder ceilings (trainee cannot change)

```yaml
ceilings:
  target_depth_max: 85         # % of calibrated range
  target_window_min_cm: 1.5
  speed_max: { repetition: 40, bounce: 30 }
  freeform_rpm_max: 60
  endurance_seconds_max: 120
  session_minutes_max: 45
  sessions_per_window_max: 4
  push_steps_max: 3
```

## 8. Consequence engine (lock time)

Applied once per counted or replayed result, in one `durationChange` call per
session (keeps within the rate limit and keeps the audit trail readable).

| Event | Default | Configurable |
|---|---|---|
| Failed segment | +60 min | yes |
| XP earned | −1 min per XP | yes |
| Missed session in a window | 0 (off) | yes |
| Abandoned session | 0 min automatically; flagged to keyholder | yes |
| Deliberate stop | never penalised automatically; flagged to keyholder | no |

- **XP = the segment's `points` from the API.** (Points for Repetition are
  `repetitions × 2 × accuracy`; other modes' formulas are not documented, so
  watch the first weeks and rescale per mode if one mode earns far more.)
- Net change per session = penalties − rewards. The lock can never go below
  1 second via `durationChange`; reaching zero means the service would
  `unlock`, which stays a **keyholder decision**, not automatic.
- No daily cap, as decided. Instead: a keyholder alert when the lock grows by
  more than a chosen amount in a day (default 24 h), so nothing large happens
  unseen.

## 9. Safety rules

- The trainee can always stop a session. Stopping is logged and shown to the
  keyholder; it is never punished automatically.
- Nothing ever exceeds the keyholder's ceilings, including push segments.
- Depth never rises straight after a failure, an off day, or a gap.
- Push segments are not placed in the last session of a window (fatigue).
- Every change (plan, level, lock time) is written to the audit log with its
  reason and seed.

## 10. Phases

1. **API only (no firmware change):** scheduler, planner, poller, store,
   evaluator, consequence engine, audit log. Run failure test (§6 A).
2. **Own firmware:** attempt counter (§6 C); close device-side escape routes
   (Wi-Fi reset and skip presses only with keyholder approval; record
   abandoned and offline sessions).
3. **Live layer (optional):** phone app over Bluetooth for live adjustment and
   performance-linked punishment through the second output, with hard
   device-enforced limits.

## 11. Open questions

1. Which XP does the keyholder mean: dashboard `points`, or our own measure?
2. Push segments: same lock penalty when failed, reduced, or none?
3. How should a 3-strike session restart count: one failure, three failures,
   or an abandoned session?
4. Window times and timezone to use as defaults.
5. Missed-window penalty value for when it is switched on.
6. Where it runs: a small always-on server, a cloud function on a schedule, or
   a home machine.
