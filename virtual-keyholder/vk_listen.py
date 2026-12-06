"""Virtual keyholder: listen for the trainee's spoken replies (SPEC.md §11d).

Connects to the account's Private Webhook by websocket
(wss://webhook.xtoys.app/<private ID>) and prints each outbound message that
an XToys script sends (the laptop's "VK voice" sends {"action": "heard",
"text": ...} when its Speech Recognition block matches a phrase). The
private ID is read as in xtoys.py and never printed.

    python3 vk_listen.py [--seconds 120] [--until-heard]
"""

import argparse
import asyncio
import json
import os
import ssl
import sys
import time

import websockets

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import xtoys  # noqa: E402

CA = "/root/.ccr/ca-bundle.crt"


async def listen(seconds, until_heard):
    wid = xtoys.webhook_id()
    if not wid:
        sys.exit("no private webhook ID")
    ctx = ssl.create_default_context(cafile=CA if os.path.exists(CA) else None)
    end = time.time() + seconds
    async with websockets.connect("wss://webhook.xtoys.app/" + wid, ssl=ctx, open_timeout=20) as ws:
        print("LISTENING", flush=True)
        while (left := end - time.time()) > 0:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=left)
            except asyncio.TimeoutError:
                break
            try:
                msg = json.loads(raw)
            except ValueError:
                msg = {"raw": str(raw)[:200]}
            print(time.strftime("%H:%M:%S"), "RECEIVED", json.dumps(msg)[:300], flush=True)
            if until_heard and msg.get("action") == "heard":
                return
    print("TIMEOUT", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seconds", type=int, default=120)
    p.add_argument("--until-heard", action="store_true")
    a = p.parse_args()
    asyncio.run(listen(a.seconds, a.until_heard))
