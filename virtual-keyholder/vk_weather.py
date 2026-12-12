"""Rain check before a walk (trainee, 12 Dec: if it is raining, no walk).

Asks Open-Meteo (no key) for the walk's location: current precipitation and
the hourly precipitation and probability over the walk window. The location
comes from the private ~/.vk_walk.json ("lat", "lon"), never the repository.

    python3 vk_weather.py [--minutes 40]
    exit 0 = dry, walk allowed; 1 = rain, no walk; 2 = no forecast, no walk

Anything uncertain counts as rain: no forecast means no walk.
"""

import argparse
import json
import os
import sys
import urllib.request

RAIN_MM = 0.1          # any measurable rain now or in the window
RAIN_PROB = 40         # % chance in any hour of the window


def location():
    with open(os.path.expanduser("~/.vk_walk.json")) as f:
        w = json.load(f)
    return w["lat"], w["lon"]


def check(minutes=40):
    """(ok, reason). ok is True only when the forecast says dry."""
    try:
        lat, lon = location()
    except (OSError, KeyError, ValueError):
        return False, "no walk location set"
    url = ("https://api.open-meteo.com/v1/forecast"
           f"?latitude={lat}&longitude={lon}&current=precipitation,rain,showers"
           "&hourly=precipitation,precipitation_probability&forecast_hours=3&timezone=Europe%2FLondon")
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            d = json.load(r)
    except Exception as e:  # noqa: BLE001 - any failure means no walk
        return False, f"forecast unavailable ({type(e).__name__})"
    cur = d.get("current", {})
    now_mm = max(cur.get(k) or 0 for k in ("precipitation", "rain", "showers"))
    if now_mm >= RAIN_MM:
        return False, f"raining now ({now_mm} mm)"
    hours = max(1, -(-minutes // 60) + 1)
    h = d.get("hourly", {})
    mm = (h.get("precipitation") or [])[:hours]
    prob = (h.get("precipitation_probability") or [])[:hours]
    if not mm:
        return False, "forecast incomplete"
    if max(mm) >= RAIN_MM or (prob and max(p or 0 for p in prob) >= RAIN_PROB):
        return False, f"rain forecast (up to {max(mm)} mm, {max(prob or [0])}%)"
    return True, f"dry (forecast {max(mm)} mm, {max(prob or [0])}%)"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--minutes", type=int, default=40)
    a = p.parse_args()
    ok, why = check(a.minutes)
    print(("WALK OK: " if ok else "NO WALK: ") + why)
    sys.exit(0 if ok else (2 if "unavailable" in why or "no walk location" in why else 1))


if __name__ == "__main__":
    main()
