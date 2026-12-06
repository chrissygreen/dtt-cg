# E-stim profiles (ABox MK2 via XToys Audio E-Stim)

All intensities are **% of the XToys output**, and 100% equals whatever the
**ABox dials** are set to. The dials are set beforehand (XTOYS_SETUP.md) so the
service's maximum (85%) is the most the trainee is willing to receive. Times
are exact; "random" means drawn uniformly from the range each time, with the
seed logged.

Patterns faster than about one change per second (metronomes, stutters,
pulses) must run **inside the XToys script** (local timing); the service
only sends `action=play&profile=<name>&<params>`. Slow envelopes (glows,
waves) could also be driven by webhook calls, but the script is preferred.
`profiles.json` holds the same definitions in machine-readable form.

## Global limits

Revised 3 Dec 2026 at the trainee's request: punishment and training
profiles were too mild.


| Limit | Value |
|---|---|
| Absolute maximum | 85% |
| During a training session | 50% maximum (gag reflex, balance in heels) |
| Allowed hours | 18:00–22:30 |
| Punishment stimulation per evening | ≤ 8 min of active output |
| Pleasure stimulation per evening | ≤ 25 min |
| MagBound period active | nothing at all |
| `stop` | ends any profile immediately, always allowed |

## Rewards

### R1 Earned glow
- **When:** after a session in which every graded segment passed, starting
  ~10 s after the verdict (T1) resolves to a pass.
- **Strength and length follow the session's average grade** (g, graded
  segments only):
  - peak P = 20% + (g − 85), clamped to 20–35%;
  - duration D = 2 + (g − 85) × 0.27 min, clamped to 2–6 min.
- **Envelope:** ramp 0 → P over 30 s; hold with a slow "breathing" swell of
  ±4% (sine, 8 s period); ramp P → 0 over 20 s.
- Lost entirely if the session had any failed attempt (see X1).

### R2 Bedtime ration
- **When:** 22:15–22:30 on every training night, if earned.
- **Minutes** M = min(15, evening XP ÷ 200), rounded down; halved after a
  failed redemption; none if the goal was missed.
- **Envelope:** repeating waves: rise 0 → W over 6 s, fall W → 0 over 6 s,
  rest 3 s (15 s per wave). W starts at 25% and rises 1% per minute, to 40%.
- Ends with a 30 s fade from the last wave's level to 0.

### R3 Edge and deny
- **When:** at the start of the bedtime ration on nights with a bonus credit
  or an average grade ≥ 93% (replaces the first 5 minutes of R2), and
  occasionally as a surprise treat (R4).
- **Cycle** (5 cycles): ramp from 15% to a peak over 45 s; hold the peak 10 s;
  **abrupt stop**; silence random 20–40 s. Peak = 45% on cycle 1, +2% each
  cycle (max 53%).
- **Deny:** the 5th cycle stops at 80% of its ramp (no hold), then 60 s of
  silence before R2 continues.

### R4 Surprise treat
- **When:** at most once per evening, on about 1 night in 3, during a rest gap
  between sessions, unannounced.
- **Envelope:** 60–90 s glow at 25% (10 s ramp up, 10 s ramp down), followed
  by 3 waves as in R2 at W = 30%.

## Tension and uncertainty

### T1 The verdict
- **When:** as soon as a session's results arrive (≈2 min after it ends), for
  every scored session.
- **Suspense:** rise 10% → 30% over 20 s (same for pass and fail).
- **Pass:** cross-fade over 3 s into R1 (earned glow).
- **Fail:** hard cut to 0, 2 s silence, one 1.5 s burst at 70%, then nothing
  (followed by the punishment the failure earned, if any).

### T2 Debt tax (nothing is paid off)
- **When:** at 22:00, if there is any debt, whether or not it is later cleared.
  Paying the tax **does not reduce the debt**.
- **Number of jolts** N = number of hours of debt, rounded up, at least 1,
  at most 8.
- **Timing:** N moments drawn at random within the next 20–30 minutes (at
  least 60 s apart), never during a session (a jolt due during a session waits
  until 30 s after it ends).
- **Each jolt:** 0.2 s onset ramp to 65%, held 1.8 s, cut to 0.

### A1 Ring (session due)
- **When:** a heads-up of 2 rings 3 minutes before a session is due (get
  ready); 5 rings when it is written to `VK slot` and can be started (start
  now); 3 more rings if it has not started 10 minutes later. Sent by
  `vk_watch.py` itself, alongside the message in the Claude session. Group `alerts`; same on punishment
  nights.
- **Pattern:** a classic telephone "brring-brring": each brring is 0.4 s of
  rattle (50 ms at 45% / 50 ms off), 0.2 s between the two, then a 2 s
  pause. One ring = 3 s; default 5 rings (15 s). Any other profile or `stop`
  ends it.
- **Tested 6 Dec 2026** (live, 3 rings): felt like a telephone ring at the
  right level and stopped on its own.

### C1 Kit check (count the pulses)
- **When:** at lock-in and 1–3 times per e-stim night between sessions
  (SPEC.md §11c). Group `alerts`.
- **Pattern:** 2 s steady hum at 20%, 1 s silence, N pulses (3–9) of 0.5 s
  at 50%, one every 2 seconds, 1 s silence, the same 2 s hum. The trainee
  replies with N within 3 minutes.
- **Tested 6 Dec 2026:** with pulses 1.5 s apart a cut at 8.5 s let one
  extra pulse through; at 2 s spacing (whole-second cut) the count was right.

### V1 Voice buzz
- **When:** with every spoken line (`say`; SPEC.md §11d).
- **Pattern:** 0.1 s lead-in, then 0.3 s at 18% / 0.2 s off (two pulses a
  second, about one per word) for words ÷ 2 seconds, rounded up.
- **Tested 6 Dec 2026:** a 2.4 s cut-off never fired (fractional timer);
  changed to whole seconds.

### T3 Reminders
- **When:** 2–4 per evening, at random times between sessions (not within
  5 minutes of a session starting or ending).
- **Pattern:** double tap: 0.4 s at 40%, 0.3 s gap, 0.4 s at 40%.

## During training

The service sees that a session has started when its record appears in the
API (up to ~2 min late) and that it has ended when results arrive, so
training profiles run **from detected start until results arrive**, capped
at the planned session length + 5 min. Maximum 50% throughout.

### P1 Metronome (pacing)
- **When:** on sessions the planner marks as "paced" (about 1 in 4), mostly
  Freeform- or Repetition-heavy ones.
- **Pattern:** one pulse per beat at the session's target pace (100–120 beats
  per minute; Freeform target strokes per minute, else 110). Each pulse:
  150 ms at 40%.
- **Insistent variant** (if the previous session's Freeform was below target):
  every 4th beat is a 250 ms accent at 50%.

### P2 Distraction
- **When:** on sessions marked "distraction" (about 1 in 5; never in a
  redemption, never on the same session as P1).
- **Pattern:** random bursts 1–4 s long at 30–50%, separated by random gaps of
  6–30 s, for the length of the session.
- Counts as a difficulty modifier, not a punishment.

## Punishments

### X1 Denial
- **When:** a session with any failed attempt (replaces R1), and after a
  failed redemption.
- **Pattern:** 3 s ramp 0 → 25% (the start of a glow), then a hard stop,
  2 s silence and one 1 s burst at 60%; nothing more for that session. After a failed redemption the bedtime ration
  (R2) is halved.

### X2 Irritant (stutter)
- **When:** each failed graded attempt (after T1's fail branch).
- **Duration:** 45 s, +20 s for each further failed attempt in the same
  session (max 90 s).
- **Pattern:** 250 ms on at 50% / random 80–500 ms off, repeated; every 6–10 s
  a 1.5 s sustained buzz at 55% replaces one on-pulse.

### X3 Uneven thrust (strong metronome)
- **When:** a missed session (120 s), a stopped/abandoned session (120 s), a
  failed redemption (180 s), and in place of X2 for the 3rd failed attempt of
  an evening (90 s).
- **Onset:** intensity rises from 55% to the cap (85%) over the first 15 s.
- **Rhythm (modelled on physical thrusting, revised 3 Dec):** each "in"
  stroke is a pulse 350–600 ms long with an 80 ms swell (60% of the level,
  then the full level); the pull back is a gap of 600–1300 ms, about 40–55
  strokes a minute. 1 in 6 strokes starts a **flurry** of 2–3 quicker strokes
  (220–320 ms, gaps 280–420 ms); 1 in 10 is followed by a **pause** of
  1.5–2.5 s; 1 in 8 lands **harder** (+8%, still within the cap). Every
  10–15 s a 2.5–4 s **deep push** at 75% replaces a stroke (first after the
  onset).
- **End:** last 5 s fade from the current level to 0.

### X4 Short sharp correction
- **When:** being late to start a session after the 30-minute window, and
  ignoring a reminder period (with alarms, later).
- **Pattern:** one 1.5 s burst at 75%; up to 3 in a row, 8 s apart.

## Mapping events to profiles

| Event | Profiles |
|---|---|
| Session passed (all graded segments) | T1 → R1 |
| Failed graded attempt | T1 (fail) → X2 (X3 90 s on the evening's 3rd failure) → X1 for that session |
| Missed session | X3 120 s |
| Stopped / abandoned session | X3 120 s |
| Late session start | X4 |
| Redemption passed | T1 → R1 (6 min) |
| Redemption failed or skipped | X1 + X3 180 s; R2 halved |
| Debt at 22:00 | T2 (debt unchanged) |
| Session due | A1: 2 rings 3 min before; 5 rings when it can be started; 3 more if not started after 10 min |
| Between sessions | T3 (2–4 per evening), R4 (≈1 night in 3) |
| Session marked paced / distraction | P1 / P2 during it |
| 22:15–22:30 | R3 (if earned) then R2 |
