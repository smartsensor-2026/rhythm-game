import json
from arduino.app_utils import App, Bridge
from game_session import GameSession
from webrtc_bridge import WebRTCBridge

session = GameSession()
game_connected = False


def send_game_packet(packet):
    rtc.send(
        json.dumps(packet, separators=(",", ":")),
        channel="reliable",
    )


# 생성자 인자로 직접 넣거나 brick_config.yaml의 SIGNALING_URL 환경변수 사용
rtc = WebRTCBridge(
    signaling_url="https://rhythm-game-client.vercel.app/api/signal",
    auto_reconnect=True,
)


@rtc.on_ready
def on_ready(room_code: str):
    print(f"[WebRTC] Room Ready: {room_code}")
    # MCU의 show_room_code 함수 호출 -> 13x8 매트릭스에 2글자 출력
    Bridge.call("show_room_code", room_code)


@rtc.on_connect
def on_connect():
    global game_connected
    session.reset()
    game_connected = True
    print("[WebRTC] Client Connected!")
    Bridge.call("show_room_code", "OK")
    send_game_packet(session.game.message())


@rtc.on_disconnect
def on_disconnect():
    global game_connected
    game_connected = False
    print("[WebRTC] Client Disconnected")


@rtc.on_message
def on_message(data: str, channel: str):
    print(f"[WebRTC <- Web] ({channel}) {data}")
    try:
        command = json.loads(data)
    except json.JSONDecodeError:
        Bridge.call("on_web_cmd", data)
        return

    if isinstance(command, dict) and command.get("type") == "game_settings":
        try:
            session.sensors.set_game_mode(command.get("game_mode"))
        except ValueError as error:
            packet = {
                "type": "game_error",
                "error": str(error),
                "state": session.game.state,
            }
        else:
            packet = {
                "type": "game_settings_ack",
                "game_mode": command["game_mode"],
            }
        send_game_packet(packet)
        return

    if isinstance(command, dict) and command.get("type") == "game_command":
        if not session.sensors.allows_remote_game_command(session.game):
            packet = {
                "type": "game_error",
                "error": "Remote game commands are reserved for the P2 bot.",
                "state": session.game.state,
            }
        else:
            try:
                packet = session.game.apply_command(command)
            except ValueError as error:
                packet = {
                    "type": "game_error",
                    "error": str(error),
                    "state": session.game.state,
                }
        send_game_packet(packet)
        return

    Bridge.call("on_web_cmd", data)


def send_sensor_error(error):
    print(f"[Sensors] {error}")
    send_game_packet({
        "type": "game_error",
        "error": str(error),
        "state": session.game.state,
    })


def on_analog_input(data: str):
    if not game_connected:
        return

    try:
        sample = json.loads(data)
        if not isinstance(sample, dict):
            raise ValueError("Analog sensor sample must be a JSON object.")
        packets = session.sensors.process_analog(
            session.game,
            sample.get("x"),
            sample.get("y"),
            sample.get("power"),
        )
    except (json.JSONDecodeError, ValueError) as error:
        send_sensor_error(error)
        return

    for packet in packets:
        send_game_packet(packet)


def on_shock_hit():
    if not game_connected:
        return

    try:
        packet = session.sensors.fire(session.game)
    except ValueError as error:
        send_sensor_error(error)
        return

    if packet is not None:
        send_game_packet(packet)


def on_jump():
    if not game_connected:
        return

    try:
        packet = session.sensors.jump(session.game)
    except ValueError as error:
        send_sensor_error(error)
        return

    if packet is not None:
        send_game_packet(packet)


Bridge.provide("on_hit", on_shock_hit)
Bridge.provide("on_analog_input", on_analog_input)
Bridge.provide("on_jump", on_jump)
App.run()