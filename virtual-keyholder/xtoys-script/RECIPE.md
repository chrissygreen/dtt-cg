# XToys keyholder script: build recipe

One XToys script holds every e-stim profile. The service triggers profiles
through a webhook; precise patterns run in the script's Custom JavaScript
(XToys supports ES5 JavaScript with `sleep(ms)` and `callAction`, per
`guide.xtoys.app`). Profiles are added one at a time; **X3 Uneven thrust**
is first, for review.

**Current setup (3 Dec, evening): the script uses the account's PRIVATE
webhook** (block type `webhook`, channel `webhook-a`; it has no ID field and
uses the account's private ID automatically). Shared Webhook in Host mode
connected but never delivered messages to the script. Import
`virtual_keyholder_script.json`; the sections below describe the earlier
Shared Webhook attempt.

Names of menus and blocks below follow the XToys guide. **As built (3 Dec):**
the webhook was created with "Create Public Webhook" under Shared Webhooks
(ID kept out of the repo); the Shared Webhook block must be in **User Defined (Host)**
mode (`"defined": "userHost"`; XToys then forces outbound on). "Hardcoded (Guest)"
fails with "Failed to connect to Webhook" because nobody hosts the webhook. In
Host mode the webhook ID is chosen on the dashboard (folder icon → Select
Webhook ID) and saved with the layout. Opening the script editor stops a
running script; the
output block is the **E-Stim** block (channel `part-estim-a`; "output 0" is
its Strength = 0%); the webhook block's channel is `shared-webhook-a`;
XToys' own "J-Main ▶" initial action is kept first; triggers are Block →
Shared Webhook → Action Received. The script has Import/Export (⋮ menu,
full JSON); importing likely replaces the whole script.

## 0. Webhook (once)

Use a **Shared Webhook** (profile → Shared Webhooks → create). It has a
Webhook ID and an **Auth Token**; calls must carry
`Authorization: Bearer <token>`. That lets the service's token be stored as
a network secret the keyholder never sees. Keep the Auth Token private; the
Webhook ID alone is not enough to trigger anything.

Calls look like:

```
POST https://webhook.xtoys.app/<WebhookID>
Authorization: Bearer <token>
{"action": "x3", "seconds": 120}
```

## 1. Create the script

My Scripts → **+**, name it `Virtual keyholder`.

**General tab → Add Block:**
1. the **Shared Webhook** block (enter your Webhook ID);
2. the output block for your **Audio E-Stim** toy (the E-Stim / Generic
   Output type that the Audio E-Stim toy connects to).

## 2. Start/Stop Actions

- **Initial Action:** output intensity **0**; Variable `vk_abort` = `0`.
- **Final Action:** output intensity **0**.

## 3. Global Triggers

| Trigger | Actions (in order) |
|---|---|
| Webhook, action = `x3` | Variable `vk_x3_seconds` = `{trigger-seconds}`; Variable `vk_x3_go` = `{timestamp}` |
| Webhook, action = `stop` | Variable `vk_abort` = `{timestamp}`; output intensity **0** |

(If `{trigger-seconds}` is empty in testing, check the trigger's variable
list in the editor: webhook keys are passed to connected Actions as
`{trigger-...}` variables.)

## 4. Custom JavaScript

1. Click **JS** in the script editor toolbar.
2. Paste `x3_uneven_thrust.js`.
3. Find your output's **channel name**: Export the script and look in the
   `"channels": {}` section (for example `generic-1-a`). Replace
   `REPLACE_WITH_CHANNEL_NAME` with it.
4. Save.

The JavaScript refuses to run outside 18:00–22:30, never exceeds 85%, caps a
run at 180 s, and checks for `stop` every 100 ms.

## 5. Test (no electrodes)

Electrodes **unplugged**, ABox dials low, dedicated device cabled to the
ABox line-in.

1. Add the script to your XToys session, connect it to the Audio E-Stim toy
   and start it.
2. From another device, send `{"action": "x3", "seconds": 30}` (curl, or a
   REST client app) with the Bearer token.
3. Watch the ABox output and the XToys intensity display: a 15 s build, then
   uneven pulses with occasional doubles, a long push after 15–20 s, and a
   fade at the end.
4. Send `{"action": "x3", "seconds": 60}`, then `{"action": "stop"}` part way:
   output must stop within a fraction of a second.
5. Outside 18:00–22:30 the script must refuse (check the XToys console log).

## 6. Review points

- Does the rhythm feel like uneven thrusting at the right speed?
- Is the build (15 s) and the long push (2.5–4 s every 10–15 s) right?
- Any timing jitter or lag (the JavaScript runs in an interpreter)?
