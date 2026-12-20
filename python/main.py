import atexit
import json
import os
import threading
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

# 기본은 P1(방장)이고, 브라우저에서 다른 보드의 코드로 game_room_join이 오면 자동으로 P2(릴레이)로 전환
device_role = "P1"

# 브리지 콜백(WebRTC 수신 스레드)과 MCU 센서 콜백(Bridge 스레드)이
# 동시에 게임 상태를 바꾸지 않도록 하나의 잠금으로 보호한다.
state_lock = threading.RLock()

session = GameSession()
hub = PeerHub(session)
# 웹 화면의 포탄 애니메이션 시간과 같게 (GameCanvas.tsx)
hub.shot_frame_seconds = 0.04
hub.explosion_seconds = 0.45
connected_peers = set()
hub_peers = set()            # 이 보드의 게임(hub)에 등록된 피어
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


def is_p2():
    return device_role == "P2"


last_hud_payload = None
last_relayed_game_state = None


def format_game_hud(state, my_role):
    """8x13 LED 매트릭스 HUD 문자열 생성. 로비이거나 유효하지 않으면 None."""
    if not isinstance(state, dict):
        return None
    status = state.get("status")
    if status == "game_over":
        if state.get("draw"):
            return "DR"
        winner = state.get("winner")
        if winner == my_role:
            return "WI"
        return "LO" if winner in ("P1", "P2") else None
    if status not in ("player_turn", "projectile"):
        return None
    players = state.get("players")
    if not isinstance(players, dict):
        return None
    me = players.get(my_role)
    if not isinstance(me, dict):
        return None
    hp = int(me.get("hp", 0))
    power = int(me.get("power", 0))
    items = me.get("items") or []
    item_count = min(2, len(items)) if isinstance(items, list) else 0
    shield = 1 if me.get("shield") else 0
    boost = 1 if me.get("boost") else 0
    my_turn = 1 if state.get("active_player") == my_role else 0
    return f"{hp},{power},{item_count},{shield},{boost},{my_turn}"


def show_on_matrix(text):
    # MCU 호출은 잠금 밖에서 한다 (MCU가 센서 값을 보내며 기다리는 중이면 서로 막힐 수 있음)
    global last_hud_payload
    last_hud_payload = None
    Bridge.call("show_room_code", text)


def show_hud_if_changed(payload):
    global last_hud_payload
    if not payload or payload == last_hud_payload:
        return
    last_hud_payload = payload
    Bridge.call("show_game_hud", payload)


def send_to_browser(peer_id, payload):
    packet = json.loads(payload)
    channel = "reliable"
    event = packet.get("event")
    airborne_tick = (
        packet.get("type") == "game_state"
        and event is None
        and any(
            player.get("airborne")
            for player in packet.get("state", {}).get("players", {}).values()
        )
    )
    if (
        packet.get("type") == "game_state"
        and (
            airborne_tick
            or (
                isinstance(event, dict)
                and event.get("type") in ("moved", "aim_changed", "power_changed")
            )
        )
    ):
        channel = "fast"
    if not airborne_tick and (
        packet.get("type") == "lobby_state"
        or (packet.get("type") == "game_state" and event is None)
    ):
        print(
            f"[WebRTC:{peer_id} ->] {packet.get('type')} "
            f"phase={packet.get('phase', 'unknown')} "
            f"sequence={packet.get('sequence', 'unknown')} channel={channel}"
        )
    bridge.send(payload, channel=channel, peer_id=peer_id)


def relay_to_local_browsers(payload, channel, peer_id=None):
    global last_relayed_game_state
    try:
        packet = json.loads(payload)
        if packet.get("type") == "game_state" and isinstance(packet.get("state"), dict):
            last_relayed_game_state = packet["state"]
    except (ValueError, TypeError, AttributeError):
        pass
    peer_ids = [peer_id] if peer_id else list(connected_peers)
    for target_peer_id in peer_ids:
        if target_peer_id in connected_peers:
            bridge.send(payload, channel=channel, peer_id=target_peer_id)


def send_room_status(peer_id, payload):
    # P2 연결 진행 상황을 콘솔(Python 탭)에도 남긴다
    try:
        status = json.loads(payload)
        print(
            f"[P2 Relay] status={status.get('status')} "
            f"room={relay.room_code} {status.get('error', '')}".rstrip()
        )
    except (ValueError, AttributeError):
        pass
    relay_to_local_browsers(payload, "reliable", peer_id=peer_id)


relay = P2RoomRelay(
    bridge_factory=WebRTCBridge,
    signaling_url=SIGNALING_URL,
    forward_to_browser=relay_to_local_browsers,
    send_status=send_room_status,
)
atexit.register(relay.stop)


def register_hub_peer(peer_id):
    hub_peers.add(peer_id)
    hub.register_peer(
        peer_id,
        lambda payload, target=peer_id: send_to_browser(target, payload),
        kind="browser",
        preferred_role="spectator",
    )


def switch_to_p2_mode(reason="game_room_join"):
    global device_role
    if is_p2():
        return False
    device_role = "P2"
    print(f"[Role] Switched to P2 relay mode: {reason}")
    for target_peer_id in list(hub_peers):
        hub.unregister_peer(target_peer_id)
    hub_peers.clear()
    return True


def reset_to_p1_mode():
    global device_role, last_relayed_game_state
    last_relayed_game_state = None
    if device_role == "P1":
        return False
    relay.stop()
    device_role = "P1"
    print("[Role] Reset to P1 host mode.")
    return True


def is_room_join(data):
    try:
        message = json.loads(data)
    except json.JSONDecodeError:
        return None
    if isinstance(message, dict) and message.get("type") == "game_room_join":
        return message
    return None


def cleanup_stale_peers():
    """on_disconnect가 누락된 비정상 단절 시 유령 피어를 정리하고 방 코드를 복구."""
    display = None
    with state_lock:
        if not connected_peers or bridge.is_connected:
            return False
        stale_peers = list(connected_peers)
        connected_peers.clear()
        for peer_id in stale_peers:
            peer_last_seen.pop(peer_id, None)
            print(f"[WebRTC:{peer_id}] Cleared stale peer (bridge disconnected)")
            if peer_id in hub_peers:
                hub_peers.discard(peer_id)
                hub.unregister_peer(peer_id)
        reset_to_p1_mode()
        display = bridge.room_code
    if display:
        show_on_matrix(display)
    return True


@bridge.on_ready
def on_ready(code: str):
    if not bridge.is_connected:
        cleanup_stale_peers()
    print(f"[WebRTC] Room Ready: {code} (role={device_role})")
    show_on_matrix("P2" if is_p2() and connected_peers else code)


@bridge.on_connect
def on_connect(peer_id: str):
    with state_lock:
        connected_peers.add(peer_id)
        peer_last_seen[peer_id] = time.monotonic()
        print(f"[WebRTC:{peer_id}] Connected (role={device_role})")
        if is_p2():
            relay._replay_latest_states(peer_id)
            display = "P2"
        else:
            register_hub_peer(peer_id)
            display = "OK"
    show_on_matrix(display)


@bridge.on_disconnect
def on_disconnect(peer_id: str):
    display = None
    with state_lock:
        connected_peers.discard(peer_id)
        peer_last_seen.pop(peer_id, None)
        print(f"[WebRTC:{peer_id}] Disconnected")
        if peer_id in hub_peers:
            hub_peers.discard(peer_id)
            hub.unregister_peer(peer_id)
        if not connected_peers:
            reset_to_p1_mode()
            display = bridge.room_code
    if display:
        show_on_matrix(display)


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

    switched = False
    with state_lock:
        join = is_room_join(data)
        if join is not None and not is_p2():
            target = join.get("host_device_room_id")
            if isinstance(target, str) and target.upper() == (bridge.room_code or "").upper():
                print("[Role] 자기 보드 코드로 들어온 참가 요청은 무시합니다 (P1 유지).")
                return
            switched = switch_to_p2_mode(f"브라우저가 {target} 보드의 게임 참가를 요청함")

        if is_p2():
            handled = relay.handle_local_message(peer_id, data, channel)
        else:
            handled = hub.handle_message(peer_id, data)
    if switched:
        show_on_matrix("P2")
    if handled:
        return
    Bridge.call("on_web_cmd", data)


def local_ready():
    """이 보드의 센서 입력을 받을 준비가 되었는지"""
    if is_p2():
        return relay.is_connected
    return bridge.is_connected


last_joystick_log = 0.0
JOYSTICK_LOG_SECONDS = 2.0   # 조이스틱 원래 값을 콘솔에 찍는 간격 (0이면 끔)


def log_joystick(sample):
    """손을 뗐을 때 x, y가 512 근처인지 콘솔에서 확인하는 용도"""
    global last_joystick_log
    now = time.monotonic()
    if JOYSTICK_LOG_SECONDS <= 0 or now - last_joystick_log < JOYSTICK_LOG_SECONDS:
        return
    last_joystick_log = now
    print(
        f"[Joystick] raw=({sample.get('rx')},{sample.get('ry')}) "
        f"center=({sample.get('cx')},{sample.get('cy')}) "
        f"-> game=({sample.get('x')},{sample.get('y')})  (손 뗐을 때 game은 512 근처여야 함)"
    )


def on_analog_input(data: str):
    global sensor_sample_sequence

    cleanup_stale_peers()
    if not SENSORS_ENABLED or not local_ready():
        return
    try:
        sample = json.loads(data)
        if not isinstance(sample, dict):
            raise ValueError("Analog sensor sample must be a JSON object.")
    except (json.JSONDecodeError, ValueError) as error:
        print(f"[Sensors] {error}")
        return
    log_joystick(sample)

    with state_lock:
        if not is_p2():
            hub.handle_local_analog(sample.get("x"), sample.get("y"), sample.get("power"))
            return
        sensor_sample_sequence += 1
        sequence = sensor_sample_sequence
    relay.send_sensor_input({
        "type": "sensor_input",
        "event": "analog",
        "sequence": sequence,
        "x": sample.get("x"),
        "y": sample.get("y"),
    }, channel="fast")


def on_shock_hit():
    cleanup_stale_peers()
    if not local_ready():
        return

    print(f"[Sensors] Fire input accepted role={device_role}.")
    with state_lock:
        if not is_p2():
            hub.handle_local_fire()
            return
    relay.send_sensor_input({"type": "sensor_input", "event": "fire"})


def on_jump():
    cleanup_stale_peers()
    if not local_ready():
        return
    with state_lock:
        if not is_p2():
            hub.handle_local_jump()
            return
    relay.send_sensor_input({"type": "sensor_input", "event": "jump"})


def on_item():
    # 조이스틱 누르기: 가장 먼저 먹은 아이템 사용
    cleanup_stale_peers()
    if not local_ready():
        return
    print(f"[Sensors] Item button role={device_role}.")
    with state_lock:
        if not is_p2():
            hub.handle_local_item()
            return
    relay.send_sensor_input({"type": "sensor_input", "event": "item"})


def on_power_encoder(direction: int):
    cleanup_stale_peers()
    if not SENSORS_ENABLED:
        return
    if type(direction) is not int or direction not in (-1, 1):
        print(f"[Encoder] Ignored invalid power direction: {direction!r}")
        return
    if not local_ready():
        return
    with state_lock:
        if not is_p2():
            hub.handle_local_power(direction)
            return
    relay.send_sensor_input({
        "type": "sensor_input",
        "event": "power",
        "direction": direction,
    })


def game_tick():
    # 점프 중에는 20번/초로 탱크 높이를 브라우저에 보낸다 (P1 보드만, fast 채널)
    hud_payload = None
    with state_lock:
        if not is_p2():
            if hub_peers:
                hub.broadcast_airborne_state()
            if session.phase == "playing":
                hud_payload = format_game_hud(session.game.state, "P1")
        elif relay.is_connected and last_relayed_game_state is not None:
            hud_payload = format_game_hud(last_relayed_game_state, "P2")
    if hud_payload:
        show_hud_if_changed(hud_payload)
    time.sleep(0.05)


Bridge.provide("on_hit", on_shock_hit)
Bridge.provide("on_analog_input", on_analog_input)
Bridge.provide("on_jump", on_jump)
Bridge.provide("on_item", on_item)
Bridge.provide("on_power_encoder", on_power_encoder)
App.run(user_loop=game_tick)
