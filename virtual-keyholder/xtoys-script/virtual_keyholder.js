// Virtual keyholder - XToys custom JavaScript (ES5 only).
// All e-stim profiles from STIM_PROFILES.md. Driven by the Shared Webhook:
//   {"action":"play","profile":"<name>","p1":..,"p2":..,"p3":..}
//   {"action":"stop"}
// A new "play" ends any profile still running. 100% = the ABox dial setting.

var CHANNEL = "part-estim-a";
var MAX_PCT = 85;              // absolute cap
var MAX_PCT_TRAINING = 50;     // P1/P2, which run during a session
var WINDOW_START_H = 0;        // no time restriction (trainee decision, 3 Dec)
var WINDOW_END_H = 24;
var TEST_CAP_PCT = 30;         // test mode: allowed outside the window, but capped
var TEST_MINUTES = 15;         // test mode switches itself off after this
var testUntil = 0;

// ---------------------------------------------------------------- helpers
function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
function rnd(a, b) { return a + Math.random() * (b - a); }
function num(v, dflt) { var n = Number(v); return isNaN(n) || v === "" || v === null ? dflt : n; }

// Progress markers: XToys logs "Set Variable (vk_status=...)" for these.
function mark(msg) {
  try { setVariable("vk_status", String(msg)); } catch (e) {}
}

var lastGo = "";          // ignore replays of a command already handled
var MAX_AGE_MS = 60000;   // ignore commands older than this (e.g. replayed after a reconnect)
var firstOutputMarked = false;

var runSeq = 0;          // increases with every play; older runs see it and stop
var capPct = MAX_PCT;    // per-run cap (lowered for training profiles)

function setPct(p) {
  p = clamp(Math.round(p), 0, capPct);
  if (!firstOutputMarked && p > 0) { firstOutputMarked = true; mark("output " + p + "%"); }
  try {
    callAction({ "type": "updateComponent", "channel": CHANNEL, "action": "setVolume",
                 "rampTime": 0, "percentVolume": String(p) });
  } catch (e) {
    mark("setPct error: " + (e && e.message ? e.message : String(e)));
    throw e;
  }
}

function inTest() { return Date.now() < testUntil; }

function inWindow() {
  if (inTest()) { return true; }
  var d = new Date();
  var h = d.getHours() + d.getMinutes() / 60;
  return h >= WINDOW_START_H && h <= WINDOW_END_H;
}

function abortToken() { return String(getVariable("vk_abort")); }
function newRun() { runSeq += 1; return { id: runSeq, abort: abortToken(), t0: Date.now() }; }
function stopped(run) { return run.id !== runSeq || abortToken() !== run.abort; }

// Sleep in 100 ms slices so stop/replacement is noticed quickly.
function wait(ms, run) {
  var end = Date.now() + ms;
  while (Date.now() < end) {
    if (stopped(run)) { return false; }
    sleep(Math.min(100, end - Date.now()));
  }
  return !stopped(run);
}

// Hold a level for ms.
function hold(pct, ms, run) { setPct(pct); return wait(ms, run); }

// Linear ramp a -> b over ms, updating every stepMs.
function ramp(a, b, ms, run, stepMs) {
  stepMs = stepMs || 200;
  var steps = Math.max(1, Math.round(ms / stepMs));
  for (var i = 0; i <= steps; i++) {
    setPct(a + (b - a) * (i / steps));
    if (i < steps && !wait(ms / steps, run)) { return false; }
  }
  return true;
}

// One wave: up, down, rest.
function wave(peak, upMs, downMs, restMs, run) {
  return ramp(0, peak, upMs, run) && ramp(peak, 0, downMs, run) && hold(0, restMs, run);
}

// ---------------------------------------------------------------- rewards
// R1 Earned glow. p1 = average grade of the graded segments.
function glow(run, grade) {
  grade = clamp(num(grade, 85), 0, 100);
  var peak = clamp(20 + (grade - 85), 20, 35);
  var durMs = clamp(2 + (grade - 85) * 0.27, 2, 6) * 60000;
  if (!ramp(0, peak, 30000, run)) { return; }
  var t = Date.now();
  while (Date.now() - t < durMs - 50000) {
    var phase = ((Date.now() - t) % 8000) / 8000 * 2 * Math.PI;
    setPct(peak + 4 * Math.sin(phase));
    if (!wait(400, run)) { return; }
  }
  ramp(peak, 0, 20000, run);
}

// R2 Bedtime ration. p1 = minutes (0-15).
function bedtime(run, minutes) {
  var m = clamp(num(minutes, 0), 0, 15);
  var t = Date.now(), w = 25;
  while (Date.now() - t < m * 60000 - 30000) {
    w = Math.min(40, 25 + (Date.now() - t) / 60000);
    if (!wave(w, 6000, 6000, 3000, run)) { return; }
  }
  ramp(Math.min(w, 20), 0, 30000, run);
}

// R3 Edge and deny: 5 cycles; the 5th stops at 80% of its ramp.
function edge(run) {
  for (var c = 1; c <= 5; c++) {
    var peak = Math.min(53, 45 + 2 * (c - 1));
    if (c < 5) {
      if (!ramp(15, peak, 45000, run) || !hold(peak, 10000, run)) { return; }
      if (!hold(0, rnd(20000, 40000), run)) { return; }
    } else {
      if (!ramp(15, 15 + (peak - 15) * 0.8, 36000, run)) { return; }
      hold(0, 60000, run);
    }
  }
}

// R4 Surprise treat: 60-90 s glow at 25%, then 3 waves at 30%.
function treat(run) {
  var ms = rnd(60000, 90000);
  if (!ramp(0, 25, 10000, run) || !hold(25, ms - 20000, run) || !ramp(25, 0, 10000, run)) { return; }
  for (var i = 0; i < 3; i++) { if (!wave(30, 6000, 6000, 3000, run)) { return; } }
}

// ---------------------------------------------------------------- tension
// T1 Verdict. p1 = 1 pass / 0 fail, p2 = average grade (for the glow).
function verdict(run, passed, grade) {
  if (!ramp(10, 30, 20000, run)) { return; }
  if (num(passed, 0) === 1) {
    grade = clamp(num(grade, 85), 0, 100);
    var peak = clamp(20 + (grade - 85), 20, 35);
    if (!ramp(30, peak, 3000, run)) { return; }
    glow(run, grade);
  } else {
    if (!hold(0, 2000, run)) { return; }
    hold(70, 1500, run);
  }
}

// T2 Debt-tax jolt (the service schedules N of them; nothing is paid off).
function jolt(run) { ramp(0, 65, 200, run, 50) && hold(65, 1800, run); }

// T3 Reminder: double tap.
function reminder(run) { hold(40, 400, run) && hold(0, 300, run) && hold(40, 400, run); }

// ---------------------------------------------------------------- training (max 50%)
// P1 Metronome. p1 = beats per minute (100-120), p2 = 1 insistent, p3 = minutes (max 35).
function metronome(run, bpm, insistent, minutes) {
  bpm = clamp(num(bpm, 110), 60, 140);
  var beatMs = 60000 / bpm, endAt = Date.now() + clamp(num(minutes, 25), 1, 35) * 60000, n = 0;
  var loud = num(insistent, 0) === 1;
  while (Date.now() < endAt) {
    n += 1;
    var accent = loud && n % 4 === 0;
    var on = accent ? 250 : 150;
    if (!hold(accent ? 50 : 40, on, run) || !hold(0, beatMs - on, run)) { return; }
  }
}

// P2 Distraction. p1 = minutes (max 35).
function distraction(run, minutes) {
  var endAt = Date.now() + clamp(num(minutes, 25), 1, 35) * 60000;
  while (Date.now() < endAt) {
    if (!hold(rnd(30, 50), rnd(1000, 4000), run) || !hold(0, rnd(6000, 30000), run)) { return; }
  }
}

// ---------------------------------------------------------------- punishments
// X1 Denial: the start of a glow, a hard stop, 2 s, one burst.
function denial(run) { ramp(0, 25, 3000, run) && hold(0, 2000, run) && hold(60, 1000, run); }

// X2 Irritant (stutter). p1 = seconds (45-90).
function irritant(run, seconds) {
  var endAt = Date.now() + clamp(num(seconds, 45), 10, 90) * 1000;
  var nextBuzz = Date.now() + rnd(6000, 10000);
  while (Date.now() < endAt) {
    if (Date.now() >= nextBuzz) {
      if (!hold(55, 1500, run)) { return; }
      nextBuzz = Date.now() + rnd(6000, 10000);
    } else if (!hold(50, 250, run)) { return; }
    if (!hold(0, rnd(80, 500), run)) { return; }
  }
}

// X3 Uneven thrust. p1 = seconds (max 180).
function thrust(level, inMs, run) {
  setPct(level * 0.6);
  if (!wait(80, run)) { return false; }
  return hold(level, inMs - 80, run) && hold(0, 0, run);
}

function unevenThrust(run, seconds) {
  var dur = clamp(num(seconds, 120), 10, 180) * 1000;
  var t0 = Date.now(), nextPush = t0 + 15000 + rnd(0, 5000), ok = true;
  while (ok && Date.now() - t0 < dur) {
    var el = Date.now() - t0, left = dur - el;
    var level = el < 15000 ? 55 + 30 * (el / 15000) : 85;
    if (left < 5000) { level = level * (left / 5000); }
    if (Date.now() >= nextPush && left > 6000) {
      ok = hold(75, rnd(2500, 4000), run) && hold(0, rnd(700, 1300), run);
      nextPush = Date.now() + rnd(10000, 15000);
      continue;
    }
    if (Math.random() < 1 / 6) {
      var n = Math.random() < 0.5 ? 2 : 3;
      for (var i = 0; ok && i < n; i++) { ok = thrust(level, rnd(220, 320), run) && wait(rnd(280, 420), run); }
      ok = ok && wait(rnd(500, 900), run);
      continue;
    }
    ok = thrust(level + (Math.random() < 1 / 8 ? 8 : 0), rnd(350, 600), run) && wait(rnd(600, 1300), run);
    if (ok && Math.random() < 0.1) { ok = wait(rnd(1500, 2500), run); }
  }
}

// X4 Short sharp correction. p1 = repeats (1-3).
function correction(run, repeats) {
  var r = clamp(num(repeats, 1), 1, 3);
  for (var i = 0; i < r; i++) {
    if (!hold(75, 1500, run)) { return; }
    if (i < r - 1 && !hold(0, 8000, run)) { return; }
  }
}

// ---------------------------------------------------------------- dispatcher
var PROFILES = {
  "glow": glow, "bedtime": bedtime, "edge": edge, "treat": treat,
  "verdict": verdict, "jolt": jolt, "reminder": reminder,
  "metronome": metronome, "distraction": distraction,
  "denial": denial, "irritant": irritant, "thrust": unevenThrust, "correction": correction
};
var TRAINING = { "metronome": true, "distraction": true };

function play() {
  var go = String(getVariable("vk_go"));
  var name = String(getVariable("vk_profile") || "");
  mark("got " + name + " " + go);
  if (go === lastGo) { mark("ignored duplicate " + go); return; }
  lastGo = go;
  var age = Date.now() - Number(go);
  if (!isNaN(age) && age > MAX_AGE_MS) { mark("ignored stale " + go + " age " + Math.round(age / 1000) + "s"); return; }
  var fn = PROFILES[name];
  if (!fn) { mark("unknown profile " + name); return; }
  if (!inWindow()) { mark("refused " + name + " (time window)"); return; }
  var run = newRun();
  capPct = TRAINING[name] ? MAX_PCT_TRAINING : MAX_PCT;
  firstOutputMarked = false;
  mark("start " + name + " " + go + " cap " + capPct);
  try {
    fn(run, getVariable("vk_p1"), getVariable("vk_p2"), getVariable("vk_p3"));
    mark((stopped(run) ? "stopped " : "done ") + name + " " + go);
  } catch (e) {
    mark("error " + name + ": " + (e && e.message ? e.message : String(e)));
  } finally {
    if (run.id === runSeq) { capPct = MAX_PCT; try { setPct(0); } catch (e2) {} }
  }
}

registerTrigger({ "type": "variableChange", "variable": "vk_go" }, function () { play(); });

setVariable("vk_status", "script loaded");
