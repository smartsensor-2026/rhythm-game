import atexit
import json
import os
import time
from arduino.app_utils import App, Bridge
from game_engine import GameEngine
from game_session import GameSession
from peer_hub import PeerHub
from p2_room_relay import P2RoomRelay
from sensor_controller import GameSensorController
from webrtc import WebRTCBridge

SIGNALING_URL = os.getenv(
    "SIGNALING_URL",
    "https://rhythm-game-client.vercel.app/api/signal",
)

# 기본은 P1(방장)이고, 브라우저에서 game_room_join이 오면 자동으로 P2(릴레이)로 전환
device_role = "P1"

session = GameSession()
hub = PeerHub(session)
# 웹 화면의 포탄 애니메이션 시간과 같게 (GameCanvas.tsx)
hub.shot_frame_seconds = 0.04
hub.explosion_seconds = 0.45
connected_peers = set()
peer_last_seen = {}
sensor_sample_sequence = 0
SENSORS_ENABLED = True   # False면 조이스틱/엔코더 값을 무시
KEYBOARD_PLAY = True     # 핫시트에서도 노트북 키보드로 조작
UNLIMITED_JUMP = False   # 테스트용: True면 점프 횟수 제한 없음
GameSensorController.keyboard_play = KEYBOARD_PLAY
GameEngine.unlimited_jump = UNLIMITED_JUMP

bridge = WebRTCBridge(
    signaling_url=SIGNALING_URL,
    auto_reconnect=True,
)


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


def relay_to_local_browsers(payload, channel, peer_id=None):
    peer_ids = [peer_id] if peer_id else list(connected_peers)
    for target_peer_id in peer_ids:
        if target_peer_id in connected_peers:
            bridge.send(payload, channel=channel, peer_id=target_peer_id)


def send_room_status(peer_id, payload):
    relay_to_local_browsers(payload, "reliable", peer_id=peer_id)


relay = P2RoomRelay(
    bridge_factory=WebRTCBridge,
    signaling_url=SIGNALING_URL,
    forward_to_browser=relay_to_local_browsers,
    send_status=send_room_status,
)
atexit.register(relay.stop)


def switch_to_p2_mode():
    global device_role
    if device_role == "P2":
        return
    device_role = "P2"
    for target_peer_id in list(connected_peers):
        hub.unregister_peer(target_peer_id)
    print("[Role] Switched to P2 relay mode.")
    Bridge.call("show_room_code", "P2")


def reset_to_p1_mode():
    global device_role
    if device_role == "P1":
        return
    relay.stop()
    device_role = "P1"
    print("[Role] Reset to P1 host mode.")


def cleanup_stale_peers():
    """on_disconnect가 누락된 비정상 단절 시 유령 피어를 정리하고 방 코드를 복구."""
    if not connected_peers or bridge.is_connected:
        return False
    stale_peers = list(connected_peers)
    connected_peers.clear()
    for peer_id in stale_peers:
        peer_last_seen.pop(peer_id, None)
        print(f"[WebRTC:{peer_id}] Cleared stale peer (bridge disconnected)")
        if device_role == "P1":
            hub.unregister_peer(peer_id)
    reset_to_p1_mode()
    if bridge.room_code:
        Bridge.call("show_room_code", bridge.room_code)
    return True


@bridge.on_ready
def on_ready(code: str):
    if not bridge.is_connected:
        cleanup_stale_peers()
    print(f"[WebRTC] Room Ready: {code}")
    Bridge.call("show_room_code", code)


@bridge.on_connect
def on_connect(peer_id: str):
    connected_peers.add(peer_id)
    peer_last_seen[peer_id] = time.monotonic()
    print(f"[WebRTC:{peer_id}] Connected")

    if device_role == "P2":
        Bridge.call("show_room_code", "P2")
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
    peer_last_seen.pop(peer_id, None)
    print(f"[WebRTC:{peer_id}] Disconnected")
    if device_role == "P1":
        hub.unregister_peer(peer_id)
    if not connected_peers:
        reset_to_p1_mode()
        if bridge.room_code:
            Bridge.call("show_room_code", bridge.room_code)


@bridge.on_error
def on_error(error):
    print(f"[WebRTC] Error: {error}")
    cleanup_stale_peers()


@bridge.on_message
def on_message(data: str, channel: str, peer_id: str):
    peer_last_seen[peer_id] = time.monotonic()
    if channel != "fast":
        print(f"[WebRTC:{peer_id} <-] ({channel}) {data}")
    try:
        parsed = json.loads(data)
    except json.JSONDecodeError:
        parsed = None
    if isinstance(parsed, dict) and parsed.get("type") == "ping":
        bridge.send(json.dumps({"type": "pong"}), channel="reliable", peer_id=peer_id)
        return
    if isinstance(parsed, dict) and parsed.get("type") == "game_room_join":
        switch_to_p2_mode()
    if device_role == "P2" and relay.handle_local_message(peer_id, data, channel):
        return
    if device_role == "P1" and hub.handle_message(peer_id, data):
        return
    Bridge.call("on_web_cmd", data)


def on_analog_input(data: str):
    global sensor_sample_sequence

    cleanup_stale_peers()
    if not SENSORS_ENABLED:
        return

    if device_role == "P1":
        if not bridge.is_connected:
            return
    elif not relay.is_connected:
        return
    try:
        sample = json.loads(data)
        if not isinstance(sample, dict):
            raise ValueError("Analog sensor sample must be a JSON object.")
    except (json.JSONDecodeError, ValueError) as error:
        print(f"[Sensors] {error}")
        return

    if device_role == "P1":
        hub.handle_local_analog(sample.get("x"), sample.get("y"), sample.get("power"))
    else:
        sensor_sample_sequence += 1
        relay.send_sensor_input({
            "type": "sensor_input",
            "event": "analog",
            "sequence": sensor_sample_sequence,
            "x": sample.get("x"),
            "y": sample.get("y"),
        }, channel="fast")


def on_shock_hit():
    cleanup_stale_peers()
    if device_role == "P1":
        if not bridge.is_connected:
            return
    elif not relay.is_connected:
        return

    print(f"[Sensors] Fire input accepted role={device_role}.")
    if device_role == "P1":
        hub.handle_local_fire()
    else:
        relay.send_sensor_input({"type": "sensor_input", "event": "fire"})


def on_jump():
    cleanup_stale_peers()
    if device_role == "P1":
        if not bridge.is_connected:
            return
        hub.handle_local_jump()
    elif relay.is_connected:
        relay.send_sensor_input({"type": "sensor_input", "event": "jump"})


def on_power_encoder(direction: int):
    cleanup_stale_peers()
    if not SENSORS_ENABLED:
        return
    if type(direction) is not int or direction not in (-1, 1):
        print(f"[Encoder] Ignored invalid power direction: {direction!r}")
        return
    if device_role == "P1":
        if bridge.is_connected:
            hub.handle_local_power(direction)
    elif relay.is_connected:
        relay.send_sensor_input({
            "type": "sensor_input",
            "event": "power",
            "direction": direction,
        })


Bridge.provide("on_hit", on_shock_hit)
Bridge.provide("on_analog_input", on_analog_input)
Bridge.provide("on_jump", on_jump)
Bridge.provide("on_power_encoder", on_power_encoder)
App.run()
