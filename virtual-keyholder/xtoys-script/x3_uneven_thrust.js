// Virtual keyholder - XToys custom JavaScript (ES5 only, per the XToys guide).
// Profile X3 "Uneven thrust" (STIM_PROFILES.md). Paste into the script's
// Custom JavaScript (the JS button in the script editor toolbar).
//
// Started by a Global Trigger that sets the variable vk_x3_go (see the recipe).
// Stopped at any time by setting vk_abort (the "stop" webhook action).

// --- Settings -----------------------------------------------------------
// The E-Stim output's channel name. Find it in the script's full Export,
// in the "channels": {} section (for example "generic-1-a"). Replace below.
var CHANNEL = "REPLACE_WITH_CHANNEL_NAME";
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

// True if a stop was requested after this run started.
function aborted(startedAt) {
  var a = Number(getVariable("vk_abort") || 0);
  return a > startedAt;
}

// Sleep in small slices so a stop is noticed within ~100 ms.
function waitMs(ms, startedAt) {
  var end = Date.now() + ms;
  while (Date.now() < end) {
    if (aborted(startedAt)) { return false; }
    sleep(Math.min(100, end - Date.now()));
  }
  return true;
}

// --- X3 Uneven thrust ----------------------------------------------------
// Onset 55% -> 85% over 15 s; thrust pulses 180-300 ms at 300-1000 ms gaps;
// 25% chance of a doubled beat (second pulse 120 ms later); a 2.5-4 s deep
// push at 75% every 10-15 s (first one after the onset); 5 s fade-out.
function runX3() {
  var t0 = Date.now();
  if (!inWindow()) { console.log("X3 refused: outside 18:00-22:30"); return; }
  var seconds = clamp(Number(getVariable("vk_x3_seconds") || 120), 10, MAX_SECONDS);
  var dur = seconds * 1000;
  var nextPush = t0 + 15000 + rnd(0, 5000);
  console.log("X3 start, " + seconds + " s");

  while (Date.now() - t0 < dur) {
    var el = Date.now() - t0;
    var left = dur - el;
    var level = el < 15000 ? 55 + 30 * (el / 15000) : 85;
    if (left < 5000) { level = level * (left / 5000); }

    if (Date.now() >= nextPush && left > 6000) {
      setPct(75);
      if (!waitMs(rnd(2500, 4000), t0)) { break; }
      setPct(0);
      nextPush = Date.now() + rnd(10000, 15000);
      if (!waitMs(rnd(300, 1000), t0)) { break; }
      continue;
    }

    setPct(level);
    if (!waitMs(rnd(180, 300), t0)) { break; }
    setPct(0);

    if (Math.random() < 0.25) {              // doubled beat
      if (!waitMs(120, t0)) { break; }
      setPct(level);
      if (!waitMs(rnd(180, 300), t0)) { break; }
      setPct(0);
    }

    if (!waitMs(rnd(300, 1000), t0)) { break; }
  }
  setPct(0);
  console.log(aborted(t0) ? "X3 stopped early" : "X3 done");
}

registerTrigger({ "type": "variableChange", "variable": "vk_x3_go" }, function () { runX3(); });
