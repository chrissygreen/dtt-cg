# XToys + ABox MK2 setup and test

Iteration: e-stim through XToys (spec §11b). XToys runs on a **dedicated
device** whose audio output feeds the ABox. The virtual keyholder triggers it
with webhook calls through `xtoys.py`.

## What you need

- E-Stim Systems ABox MK2, its leads and electrodes.
- A **dedicated** old phone or tablet (not your everyday phone): any other
  sound on it (notifications, alarms, calls, media) would reach the electrodes.
- An audio cable from that device's headphone output (or a USB-C audio
  adapter) to the ABox **line-in**.
- A free XToys account.

## 1. Prepare the dedicated device

1. Remove or silence everything else: turn on Do Not Disturb with **no
   exceptions**, turn off all notification and alarm sounds, sign out of or
   uninstall messaging apps, and turn off system sounds and keyboard clicks.
2. Turn off battery optimisation for the browser, keep the device charging,
   and set the screen to stay on while charging if the option exists.
3. Set the media volume to a fixed level (for example 50%) and leave it there.

## 2. XToys

1. Sign in at `xtoys.app` on the dedicated device.
2. **Settings → Webhook → generate a Webhook ID.** Treat it like a password:
   don't paste it into chat, the repository or anything shared.
3. Add a toy: **Audio E-Stim** (XToys lists the ABox MK2 under E-Stim
   Systems; it is driven through the audio output).
4. Open the script library and load the official **Webhook Sample** script.
   Connect its output to the Audio E-Stim toy.

## 3. First test: no electrodes

Electrodes **unplugged from the ABox**. ABox dials at zero.

1. Cable the device's audio output to the ABox line-in.
2. Turn the ABox dials up a little and watch its indicators while a test runs.
3. Trigger the test from a computer or your own phone (not the dedicated
   device). Either:
   - open test URLs in a browser, replacing `<ID>` with your Webhook ID:
     - `https://xtoys.app/webhook?id=<ID>&action=temporary-on&seconds=3&intensity=20`
     - `https://xtoys.app/webhook?id=<ID>&action=set-intensity&intensity=0`
   - or run `XTOYS_WEBHOOK_ID=... python3 xtoys.py test-sequence --live` from
     a computer.
4. Check: each call produces output on the ABox for the right length of time,
   and `set-intensity 0` stops it.
5. Check a **stray sound**: play any sound on the dedicated device and confirm
   it also reaches the ABox. This is why that device must stay silent.

## 4. Second test: electrodes, lowest levels

Electrodes below the waist; never a current path across the chest.

1. ABox dials at **zero**. Send `attention`, then raise the dials slowly
   until you can just feel it.
2. Send `punish --level 3` (the strongest the service will ever send) and set
   the ABox dials so that level 3 is the most you are willing to receive.
   **That dial setting is the real maximum**; note it and use it every time.
3. Check `stop` ends output immediately.

## Calling the script

The keyholder script (xtoys-script/RECIPE.md) is driven through a **Shared
Webhook** (ID kept out of the repo). Calls are JSON POSTs to
`https://webhook.xtoys.app/<shared webhook ID>` with `Authorization: Bearer <Auth
Token>`; the token is secret and is held as a network secret, never in files.

```
python3 xtoys.py x3 --seconds 30 --live
python3 xtoys.py stop --live
```

`xtoys.py` refuses anything outside 18:00–22:30, while a MagBound period is
active, within the 2-minute cooldown, or beyond 15 punishments a night; the
script's JavaScript enforces the intensity and duration caps.

## Next

Once both tests pass: decide which events trigger punishments (for example a
failed graded segment, a missed session start), and the service will call
`xtoys.py` from its scoring step.
