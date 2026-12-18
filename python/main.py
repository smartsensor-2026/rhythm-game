import json
import os
from arduino.app_utils import App, Bridge
from game_session import GameSession
from peer_hub import PeerHub
from webrtc import WebRTCBridge

SIGNALING_URL = os.getenv(
    "SIGNALING_URL",
    "https://rhythm-game-client.vercel.app/api/signal",
)

session = GameSession()
hub = PeerHub(session)
connected_peers = set()


def send_via(bridge, packet_str: str):
    bridge.send(packet_str, channel="reliable")


def attach_bridge(peer_id: str, kind: str, preferred_role=None, room_code=None):
    kwargs = {
        "signaling_url": SIGNALING_URL,
        "auto_reconnect": True,
    }
    if room_code:
        kwargs["room_code"] = room_code

    bridge = WebRTCBridge(**kwargs)

    @bridge.on_ready
    def on_ready(code: str):
        print(f"[WebRTC:{peer_id}] Room Ready: {code}")
        if peer_id == "browser-1":
            Bridge.call("show_room_code", code)

    @bridge.on_connect
    def on_connect():
        connected_peers.add(peer_id)
        print(f"[WebRTC:{peer_id}] Connected")
        if peer_id == "browser-1":
            Bridge.call("show_room_code", "OK")
        hub.register_peer(
            peer_id,
            lambda payload: send_via(bridge, payload),
            kind=kind,
            preferred_role=preferred_role,
        )

    @bridge.on_disconnect
    def on_disconnect():
        connected_peers.discard(peer_id)
        print(f"[WebRTC:{peer_id}] Disconnected")
        hub.unregister_peer(peer_id)

    @bridge.on_message
    def on_message(data: str, channel: str):
        print(f"[WebRTC:{peer_id} <-] ({channel}) {data}")
        if not hub.handle_message(peer_id, data):
            Bridge.call("on_web_cmd", data)

    return bridge


rtc_browser = attach_bridge("browser-1", kind="browser", preferred_role="spectator")

if os.getenv("ENABLE_P2_BRIDGE", "false").lower() == "true":
    p2_room = os.getenv("P2_ROOM_CODE") or None
    rtc_p2 = attach_bridge("arduino-p2", kind="arduino", preferred_role="P2", room_code=p2_room)


def on_analog_input(data: str):
    if not connected_peers:
        return
    try:
        sample = json.loads(data)
        if not isinstance(sample, dict):
            raise ValueError("Analog sensor sample must be a JSON object.")
    except (json.JSONDecodeError, ValueError) as error:
        print(f"[Sensors] {error}")
        return
    hub.handle_local_analog(sample.get("x"), sample.get("y"), sample.get("power"))


def on_shock_hit():
    if not connected_peers:
        return
    hub.handle_local_fire()


def on_jump():
    if not connected_peers:
        return
    hub.handle_local_jump()


Bridge.provide("on_hit", on_shock_hit)
Bridge.provide("on_analog_input", on_analog_input)
Bridge.provide("on_jump", on_jump)
App.run()