// Virtual keyholder - XToys custom JavaScript (ES5 only, per the XToys guide).
// Profile X3 "Uneven thrust" (STIM_PROFILES.md). Paste into the script's
// Custom JavaScript (the JS button in the script editor toolbar).
//
// Started by a Global Trigger that sets the variable vk_x3_go (see the recipe).
// Stopped at any time by setting vk_abort (the "stop" webhook action).

// --- Settings -----------------------------------------------------------
// The E-Stim output's channel name. Find it in the script's full Export,
// in the "channels": {} section (for example "generic-1-a"). Replace below.
var CHANNEL = "part-estim-a";   // E-Stim block channel (from the script Export)
var MAX_PCT = 85;            // absolute cap (100% = ABox dial setting)
var MAX_SECONDS = 180;       // longest X3 run
var WINDOW_START_H = 18.0;   // 18:00
var WINDOW_END_H = 22.5;     // 22:30

// --- Helpers ------------------------------------------------------------
function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
function rnd(a, b) { return a + Math.random() * (b - a); }

function setPct(p) {
  p = clamp(Math.round(p), 0, MAX_PCT);
  callAction({
    "type": "updateComponent",
    "channel": CHANNEL,
    "action": "setVolume",
    "rampTime": 0,
    "percentVolume": String(p)
  });
}

function inWindow() {
  var d = new Date();
  var h = d.getHours() + d.getMinutes() / 60;
  return h >= WINDOW_START_H && h <= WINDOW_END_H;
}

// A run remembers vk_abort when it starts; any change means "stop". This works
// whatever units {timestamp} uses. startedAt is the run's token (see runX3).
function abortToken() { return String(getVariable("vk_abort")); }
function aborted(startedAt) { return abortToken() !== startedAt.abort; }

// Sleep in small slices so a stop is noticed within ~100 ms.
function waitMs(ms, startedAt) {
  var end = Date.now() + ms;   // startedAt is the run object {t0, abort}
  while (Date.now() < end) {
    if (aborted(startedAt)) { return false; }
    sleep(Math.min(100, end - Date.now()));
  }
  return true;
}

// --- X3 Uneven thrust ----------------------------------------------------
// Modelled on physical thrusting: each "in" stroke is a pulse 350-600 ms long
// with an 80 ms swell; the pull back is a 600-1300 ms gap (~40-55 per min).
// Unevenness: 1 in 6 strokes starts a flurry of 2-3 quicker, shorter thrusts;
// 1 in 10 is followed by a 1.5-2.5 s pause; 1 in 8 lands harder (+8%).
// Onset 55% -> 85% over 15 s; a 2.5-4 s deep push at 75% every 10-15 s
// (first one after the onset); 5 s fade-out.

function thrust(level, inMs, startedAt) {
  setPct(level * 0.6);                           // swell into the stroke
  if (!waitMs(80, startedAt)) { return false; }
  setPct(level);
  if (!waitMs(inMs - 80, startedAt)) { return false; }
  setPct(0);
  return true;
}

function runX3() {
  var t0 = Date.now();
  var run = { t0: t0, abort: abortToken() };
  if (!inWindow()) { console.log("X3 refused: outside 18:00-22:30"); return; }
  var seconds = clamp(Number(getVariable("vk_x3_seconds") || 120), 10, MAX_SECONDS);
  var dur = seconds * 1000;
  var nextPush = t0 + 15000 + rnd(0, 5000);
  var ok = true;
  console.log("X3 start, " + seconds + " s");

  while (ok && Date.now() - t0 < dur) {
    var el = Date.now() - t0;
    var left = dur - el;
    var level = el < 15000 ? 55 + 30 * (el / 15000) : 85;
    if (left < 5000) { level = level * (left / 5000); }

    if (Date.now() >= nextPush && left > 6000) {     // deep push
      setPct(75);
      ok = waitMs(rnd(2500, 4000), run);
      setPct(0);
      nextPush = Date.now() + rnd(10000, 15000);
      ok = ok && waitMs(rnd(700, 1300), run);
      continue;
    }

    if (Math.random() < 1 / 6) {                     // flurry
      var n = Math.random() < 0.5 ? 2 : 3;
      for (var i = 0; ok && i < n; i++) {
        ok = thrust(level, rnd(220, 320), run) && waitMs(rnd(280, 420), run);
      }
      ok = ok && waitMs(rnd(500, 900), run);
      continue;
    }

    var hard = Math.random() < 1 / 8 ? 8 : 0;        // occasional harder stroke
    ok = thrust(level + hard, rnd(350, 600), run);
    ok = ok && waitMs(rnd(600, 1300), run);
    if (ok && Math.random() < 0.1) {                 // reset pause
      ok = waitMs(rnd(1500, 2500), run);
    }
  }
  setPct(0);
  console.log(aborted(run) ? "X3 stopped early" : "X3 done");
}

registerTrigger({ "type": "variableChange", "variable": "vk_x3_go" }, function () { runX3(); });
