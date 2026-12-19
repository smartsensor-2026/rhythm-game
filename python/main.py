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
DEVICE_ROLE = os.getenv("DEVICE_ROLE", "P1").strip().upper()
HOST_ROOM_CODE = os.getenv("HOST_ROOM_CODE", "").strip().upper()

if DEVICE_ROLE not in ("P1", "P2"):
    raise ValueError("DEVICE_ROLE must be P1 or P2.")
if DEVICE_ROLE == "P2" and not HOST_ROOM_CODE:
    raise ValueError("HOST_ROOM_CODE is required when DEVICE_ROLE=P2.")

session = GameSession() if DEVICE_ROLE == "P1" else None
hub = PeerHub(session) if session is not None else None
connected_peers = set()
sensor_sample_sequence = 0

bridge = WebRTCBridge(
    signaling_url=SIGNALING_URL,
    auto_reconnect=True,
    room_code=HOST_ROOM_CODE if DEVICE_ROLE == "P2" else None,
)


def send_guest_input(packet, channel="reliable"):
    bridge.send(json.dumps(packet, separators=(",", ":")), channel=channel)


def send_to_browser(peer_id, payload):
    packet = json.loads(payload)
    channel = "reliable"
    event = packet.get("event")
    if (
        packet.get("type") == "game_state"
        and isinstance(event, dict)
        and event.get("type") in ("moved", "aim_changed", "power_changed")
    ):
        channel = "fast"
    if packet.get("type") == "lobby_state" or (
        packet.get("type") == "game_state" and event is None
    ):
        print(
            f"[WebRTC:{peer_id} ->] {packet.get('type')} "
            f"phase={packet.get('phase', 'unknown')} "
            f"sequence={packet.get('sequence', 'unknown')} channel={channel}"
        )
    bridge.send(payload, channel=channel, peer_id=peer_id)


@bridge.on_ready
def on_ready(code: str):
    print(f"[WebRTC] Room Ready: {code}")
    if DEVICE_ROLE == "P1":
        Bridge.call("show_room_code", code)


@bridge.on_connect
def on_connect(peer_id: str):
    connected_peers.add(peer_id)
    print(f"[WebRTC:{peer_id}] Connected")

    if DEVICE_ROLE == "P2":
        Bridge.call("show_room_code", "P2")
        send_guest_input({
            "type": "lobby_join",
            "kind": "arduino",
            "preferred_role": "P2",
        })
        return

    Bridge.call("show_room_code", "OK")
    hub.register_peer(
        peer_id,
        lambda payload, target=peer_id: send_to_browser(target, payload),
        kind="browser",
        preferred_role="spectator",
    )


@bridge.on_disconnect
def on_disconnect(peer_id: str):
    connected_peers.discard(peer_id)
    print(f"[WebRTC:{peer_id}] Disconnected")
    if DEVICE_ROLE == "P1":
        hub.unregister_peer(peer_id)
        if not connected_peers and bridge.room_code:
            Bridge.call("show_room_code", bridge.room_code)
    else:
        Bridge.call("show_room_code", "--")


@bridge.on_message
def on_message(data: str, channel: str, peer_id: str):
    if channel != "fast":
        print(f"[WebRTC:{peer_id} <-] ({channel}) {data}")
    if DEVICE_ROLE == "P1" and hub.handle_message(peer_id, data):
        return
    Bridge.call("on_web_cmd", data)


def on_analog_input(data: str):
    global sensor_sample_sequence

    if not bridge.is_connected:
        return
    try:
        sample = json.loads(data)
        if not isinstance(sample, dict):
            raise ValueError("Analog sensor sample must be a JSON object.")
    except (json.JSONDecodeError, ValueError) as error:
        print(f"[Sensors] {error}")
        return

    if DEVICE_ROLE == "P1":
        hub.handle_local_analog(sample.get("x"), sample.get("y"), sample.get("power"))
    else:
        sensor_sample_sequence += 1
        send_guest_input({
            "type": "sensor_input",
            "event": "analog",
            "sequence": sensor_sample_sequence,
            "x": sample.get("x"),
            "y": sample.get("y"),
            "power": sample.get("power"),
        }, channel="fast")


def on_shock_hit():
    if not bridge.is_connected:
        return
    if DEVICE_ROLE == "P1":
        hub.handle_local_fire()
    else:
        send_guest_input({"type": "sensor_input", "event": "fire"})


def on_jump():
    if not bridge.is_connected:
        return
    if DEVICE_ROLE == "P1":
        hub.handle_local_jump()
    else:
        send_guest_input({"type": "sensor_input", "event": "jump"})


Bridge.provide("on_hit", on_shock_hit)
Bridge.provide("on_analog_input", on_analog_input)
Bridge.provide("on_jump", on_jump)
App.run()
