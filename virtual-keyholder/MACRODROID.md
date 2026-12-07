# MacroDroid: location pings for the covered walk

The covered walk (SPEC.md §11f) is proven by photos and by location pings
that MacroDroid on the phone writes to the trainee's private training
calendar. The keyholder reads the pings with the calendar connector, checks
them with `vk_orders.py walk-check` (distances and times only) and deletes
them afterwards. Nothing is sent anywhere else.

The private calendar must be visible and writable in the phone's Google
Calendar app (it is shared into the phone's Google account).

## Macro 1: "VK walk switch"

- Trigger: a home-screen **Shortcut** (or a MacroDroid widget button).
- Action: **Variables → Set variable** `vk_walk` (Boolean, global) to
  *invert*.
- Action: **Notification** "Walk tracking on" / "off" (so the state is
  visible).

## Macro 2: "VK walk ping"

- Trigger: **Regular interval**, every 5 minutes.
- Constraint: **MacroDroid variable** `vk_walk` is true.
- Action: **Location → Force location update** (high accuracy, wait for
  the fix).
- Action: **Calendar → Add event** to the private training calendar:
  - Title: `vk:loc`
  - Description: the magic text for the last location's latitude and
    longitude, a space, then the accuracy (MacroDroid's magic-text list:
    *Last location: lat,long* and *Last location: accuracy*).
  - Start: now, duration 1 minute, no reminder.

## Using it

Turn the switch on as you step out and off at the door when you're back.
A ping every 5 minutes with no gap longer than about 10 minutes, a path
that leaves home and comes back, and the three photos together are the
evidence. Turning tracking off early, or "not safe", ends the walk
without penalty; missing pings or photos count as a missed order.
