import json
import time
from arduino.app_utils import App, Bridge
from game_engine import GameEngine
from webrtc_bridge import WebRTCBridge

game = GameEngine()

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
    rtc.send(
        json.dumps(game.message(), separators=(",", ":")),
        channel="reliable",
    )


@rtc.on_disconnect
def on_disconnect():
    print("[WebRTC] Client Disconnected")


@rtc.on_message
def on_message(data: str, channel: str):
    print(f"[WebRTC <- Web] ({channel}) {data}")
    # 웹에서 온 제어 명령을 MCU로 전달
    Bridge.call("on_web_cmd", data)


def on_shock_hit():
    if game.state["status"] != GameEngine.PLAYING:
        print("[Game] Ignoring sensor input after the match has finished.")
        return

    event = game.apply_shot(GameEngine.HIT)
    print(f"[Game] {event['actor']} shot: {event['outcome']}")
    rtc.send(
        json.dumps(game.message(event), separators=(",", ":")),
        channel="reliable",
    )


Bridge.provide("on_hit", on_shock_hit)
App.run()