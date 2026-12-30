"""Connects a running ComfortVote Flex server to MQTT, using the generic envelope in comfortvote/flex/gateway.py.

    pip install -r requirements-mqtt.txt
    python scripts/mqtt_bridge.py --selftest                 # starts a local broker and a fake sensor, checks the loop
    python scripts/mqtt_bridge.py --broker 127.0.0.1 --server http://127.0.0.1:8000 --session ID --token TOKEN

Topics:  comfortvote/<site>/in/<type>     sensors, meters, equipment, acks, dr_request  ->  server
         comfortvote/<site>/out/command   server  ->  room devices
         comfortvote/<site>/out/receipt   accepted or refused, with the reason
Bind the broker to localhost, or add usernames and TLS before using a real network.
"""
import argparse
import asyncio
import json
import sys
import threading
import time
import urllib.error
import urllib.request

import paho.mqtt.client as mqtt

SITE = "reference-clinic"


class Bridge:
    def __init__(self, broker, port, server, session, token):
        self.url, self.token = f"{server}/api/flex/{session}", token
        self.sent = {}
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="comfortvote-bridge")
        self.client.on_connect = lambda c, *_: c.subscribe(f"comfortvote/{SITE}/in/#", qos=1)
        self.client.on_message = self.on_message
        self.client.connect(broker, port)

    def post(self, action, body):
        req = urllib.request.Request(f"{self.url}/{action}", json.dumps(body).encode(), {"Content-Type": "application/json", "X-Flex-Token": self.token})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            return dict(refused=json.load(e).get("detail", "refused"))
        except urllib.error.URLError as e:
            return dict(refused=f"server not reachable: {e.reason}")

    def on_message(self, client, _, msg):
        try:
            body = json.loads(msg.payload)
        except ValueError:
            body = None
        out = self.post("gateway", body) if isinstance(body, dict) else dict(refused="not a JSON object")
        receipt = out["result"] if "result" in out else dict(type="receipt", accepted=False, message=out["refused"])
        client.publish(f"comfortvote/{SITE}/out/receipt", json.dumps(receipt, ensure_ascii=False), qos=1)

    def push_commands(self):
        cmds = self.post("commands", {})
        for c in cmds if isinstance(cmds, list) else []:
            if self.sent.get(c["room"]) != c["data"]["command_id"]:         # only what changed
                self.sent[c["room"]] = c["data"]["command_id"]
                self.client.publish(f"comfortvote/{SITE}/out/command", json.dumps(c, ensure_ascii=False), qos=1)


def selftest():
    """Real broker, real sockets, real server. Only the sensor and the building are simulated."""
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import uvicorn
    from amqtt.broker import Broker
    from comfortvote.app import app

    def broker_thread():
        async def go():
            b = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:18883"}}, "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}}})
            await b.start()
            await asyncio.Event().wait()
        asyncio.run(go())
    threading.Thread(target=broker_thread, daemon=True).start()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=18080, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    time.sleep(2)
    new = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:18080/api/flex", b"{}", {"Content-Type": "application/json"})))
    bridge = Bridge("127.0.0.1", 18883, "http://127.0.0.1:18080", new["id"], new["token"])
    bridge.client.loop_start()
    got = []
    dev = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="fake-room")
    dev.on_connect = lambda c, *_: c.subscribe(f"comfortvote/{SITE}/out/#", qos=1)
    dev.on_message = lambda c, u, m: got.append((m.topic.split("/")[-1], json.loads(m.payload)))
    dev.connect("127.0.0.1", 18883)
    dev.loop_start()
    time.sleep(1)
    env = dict(schema="comfortvote.flex/1", type="telemetry", site=SITE, room="waiting", ts="2027-01-10T11:00:00+05:30",
               data=dict(temp=28.4, rh=58, co2=1310, lux=120, occupied=True))
    dev.publish(f"comfortvote/{SITE}/in/telemetry", json.dumps(env), qos=1)
    dev.publish(f"comfortvote/{SITE}/in/telemetry", json.dumps(env | {"data": {"temp": "hot"}}), qos=1)
    time.sleep(1)
    bridge.post("step", {"n": 1})
    bridge.push_commands()
    time.sleep(1)
    room = next(r for r in json.load(urllib.request.urlopen(f"http://127.0.0.1:18080/api/flex/{new['id']}"))["frame"]["rooms"] if r["id"] == "waiting")
    checks = {"good message accepted": any(t == "receipt" and m["accepted"] for t, m in got),
              "bad message refused": any(t == "receipt" and not m["accepted"] for t, m in got),
              "room uses the MQTT reading": room["source"] == "gateway" and room["temp"] == 28.4 and room["co2"] == 1310,
              "commands reach the device": sum(t == "command" for t, _ in got) == 6}
    for name, ok in checks.items():
        print("PASS" if ok else "FAIL", name)
    return all(checks.values())


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--selftest", action="store_true")
    a.add_argument("--broker", default="127.0.0.1")
    a.add_argument("--port", type=int, default=1883)
    a.add_argument("--server", default="http://127.0.0.1:8000")
    a.add_argument("--session")
    a.add_argument("--token")
    x = a.parse_args()
    if x.selftest:
        sys.exit(0 if selftest() else 1)
    if not (x.session and x.token):
        a.error("--session and --token are needed (the Integration view shows them)")
    b = Bridge(x.broker, x.port, x.server, x.session, x.token)
    b.client.loop_start()
    print("Bridge running. Ctrl+C to stop.")
    while True:
        b.push_commands()
        time.sleep(1)


if __name__ == "__main__":
    main()
