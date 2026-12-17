import json
from arduino.app_utils import App, Bridge
from game_engine import GameEngine
from webrtc_bridge import WebRTCBridge

game = GameEngine()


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
    print("[WebRTC] Client Connected!")
    Bridge.call("show_room_code", "OK")
    send_game_packet(game.message())


@rtc.on_disconnect
def on_disconnect():
    print("[WebRTC] Client Disconnected")


@rtc.on_message
def on_message(data: str, channel: str):
    print(f"[WebRTC <- Web] ({channel}) {data}")
    try:
        command = json.loads(data)
    except json.JSONDecodeError:
        Bridge.call("on_web_cmd", data)
        return

    if isinstance(command, dict) and command.get("type") == "game_command":
        try:
            packet = game.apply_command(command)
        except ValueError as error:
            packet = {
                "type": "game_error",
                "error": str(error),
                "state": game.state,
            }
        send_game_packet(packet)
        return

    Bridge.call("on_web_cmd", data)


def on_shock_hit():
    try:
        packet = game.apply_command(
            {"type": "game_command", "action": "fire"}
        )
    except ValueError as error:
        print(f"[Game] Sensor input ignored: {error}")
        return

    send_game_packet(packet)


Bridge.provide("on_hit", on_shock_hit)
App.run()