import importlib
import json
import sys
import types
import unittest


class FakeBridge:
    def __init__(self):
        self.calls = []
        self.provided = {}

    def call(self, name, *args):
        self.calls.append((name, args))

    def provide(self, name, fn):
        self.provided[name] = fn


class FakeApp:
    def run(self, user_loop=None):
        pass


class FakeWebRTCBridge:
    instances = []

    def __init__(self, signaling_url=None, auto_reconnect=True, room_code=None):
        self.signaling_url = signaling_url
        self.auto_reconnect = auto_reconnect
        self.room_code = room_code or "RF"
        self.is_connected = False
        self.started = False
        self.stopped = False
        self.sent = []
        self._on_ready = None
        self._on_connect = None
        self._on_disconnect = None
        self._on_message = None
        self._on_error = None
        FakeWebRTCBridge.instances.append(self)

    def on_ready(self, fn):
        self._on_ready = fn
        return fn

    def on_connect(self, fn):
        self._on_connect = fn
        return fn

    def on_disconnect(self, fn):
        self._on_disconnect = fn
        return fn

    def on_message(self, fn):
        self._on_message = fn
        return fn

    def on_error(self, fn):
        self._on_error = fn
        return fn

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True
        self.is_connected = False

    def send(self, payload, channel="reliable", peer_id=None):
        self.sent.append((payload, channel, peer_id))


def load_main_module():
    FakeWebRTCBridge.instances = []
    fake_bridge = FakeBridge()
    fake_app = FakeApp()

    arduino_mod = types.ModuleType("arduino")
    app_utils_mod = types.ModuleType("arduino.app_utils")
    app_utils_mod.App = fake_app
    app_utils_mod.Bridge = fake_bridge

    webrtc_mod = types.ModuleType("webrtc")
    webrtc_mod.WebRTCBridge = FakeWebRTCBridge

    saved = {
        name: sys.modules.get(name)
        for name in ("arduino", "arduino.app_utils", "webrtc", "main")
    }
    sys.modules["arduino"] = arduino_mod
    sys.modules["arduino.app_utils"] = app_utils_mod
    sys.modules["webrtc"] = webrtc_mod
    sys.modules.pop("main", None)

    from game_engine import GameEngine
    from sensor_controller import GameSensorController
    prev_keyboard = GameSensorController.keyboard_play
    prev_unlimited = GameEngine.unlimited_jump
    try:
        main_mod = importlib.import_module("main")
    finally:
        GameSensorController.keyboard_play = prev_keyboard
        GameEngine.unlimited_jump = prev_unlimited
        for name, mod in saved.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod

    return main_mod, fake_bridge


class MainRoleSwitchTests(unittest.TestCase):
    def test_starts_as_p1_and_switches_to_p2_relay_on_game_room_join(self):
        main_mod, fake_bridge = load_main_module()
        local_bridge = FakeWebRTCBridge.instances[0]

        self.assertEqual(main_mod.device_role, "P1")
        self.assertIsNotNone(main_mod.hub)
        self.assertIsNotNone(main_mod.relay)

        local_bridge.is_connected = True
        main_mod.on_connect("browser-1")
        main_mod.on_message(
            json.dumps({"type": "lobby_join", "kind": "browser", "preferred_role": "spectator"}),
            "reliable",
            "browser-1",
        )
        self.assertEqual(main_mod.device_role, "P1")

        main_mod.on_message(
            json.dumps({"type": "game_room_join", "host_device_room_id": "4F"}),
            "reliable",
            "browser-1",
        )

        self.assertEqual(main_mod.device_role, "P2")
        self.assertIn(("show_room_code", ("P2",)), fake_bridge.calls)
        self.assertEqual(len(FakeWebRTCBridge.instances), 2)

        upstream = FakeWebRTCBridge.instances[1]
        self.assertTrue(upstream.started)
        self.assertEqual(upstream.room_code, "4F")

        # Simulate upstream P1 Arduino connecting
        upstream.is_connected = True
        upstream._on_connect("p1-host")

        join_packet = json.loads(upstream.sent[0][0])
        self.assertEqual(
            join_packet,
            {"type": "lobby_join", "kind": "arduino", "preferred_role": "P2"},
        )

        # Verify local browser receives game_room_status: connected
        statuses = [
            json.loads(payload)
            for payload, channel, target in local_bridge.sent
            if target == "browser-1" and '"game_room_status"' in payload
        ]
        self.assertEqual(statuses[-1]["status"], "connected")

    def test_sensors_route_to_relay_after_switching_to_p2(self):
        main_mod, _ = load_main_module()
        local_bridge = FakeWebRTCBridge.instances[0]
        local_bridge.is_connected = True
        main_mod.on_connect("browser-1")
        main_mod.on_message(
            json.dumps({"type": "game_room_join", "host_device_room_id": "4F"}),
            "reliable",
            "browser-1",
        )
        upstream = FakeWebRTCBridge.instances[1]
        upstream.is_connected = True
        upstream._on_connect("p1-host")
        upstream.sent.clear()

        main_mod.on_analog_input(json.dumps({"x": 512, "y": 512}))
        main_mod.on_jump()
        main_mod.on_power_encoder(1)
        main_mod.on_shock_hit()

        events = [(json.loads(payload)["event"], channel) for payload, channel, _ in upstream.sent]
        self.assertEqual(
            events,
            [
                ("analog", "fast"),
                ("jump", "reliable"),
                ("power", "reliable"),
                ("fire", "reliable"),
            ],
        )

    def test_disconnecting_last_browser_stops_relay_and_resets_to_p1(self):
        main_mod, fake_bridge = load_main_module()
        local_bridge = FakeWebRTCBridge.instances[0]
        local_bridge.is_connected = True
        main_mod.on_connect("browser-1")
        main_mod.on_message(
            json.dumps({"type": "game_room_join", "host_device_room_id": "4F"}),
            "reliable",
            "browser-1",
        )
        upstream = FakeWebRTCBridge.instances[1]
        upstream.is_connected = True

        main_mod.on_disconnect("browser-1")

        self.assertTrue(upstream.stopped)
        self.assertEqual(main_mod.device_role, "P1")
        self.assertEqual(fake_bridge.calls[-1], ("show_room_code", ("RF",)))


    def test_abnormal_disconnect_clears_stale_peer_and_restores_room_code(self):
        main_mod, fake_bridge = load_main_module()
        local_bridge = FakeWebRTCBridge.instances[0]
        local_bridge.is_connected = True
        main_mod.on_connect("browser-1")
        main_mod.on_message(
            json.dumps({"type": "game_room_join", "host_device_room_id": "4F"}),
            "reliable",
            "browser-1",
        )
        upstream = FakeWebRTCBridge.instances[1]
        upstream.is_connected = True

        # Drop bridge without firing on_disconnect
        local_bridge.is_connected = False
        main_mod.on_analog_input(json.dumps({"x": 512, "y": 512}))

        self.assertEqual(main_mod.connected_peers, set())
        self.assertTrue(upstream.stopped)
        self.assertEqual(main_mod.device_role, "P1")
        self.assertEqual(fake_bridge.calls[-1], ("show_room_code", ("RF",)))

    def test_on_error_while_disconnected_clears_stale_peer(self):
        main_mod, fake_bridge = load_main_module()
        local_bridge = FakeWebRTCBridge.instances[0]
        local_bridge.is_connected = True
        main_mod.on_connect("browser-1")
        self.assertEqual(fake_bridge.calls[-1], ("show_room_code", ("OK",)))

        local_bridge.is_connected = False
        main_mod.on_error("ice failed")

        self.assertEqual(main_mod.connected_peers, set())
        self.assertEqual(fake_bridge.calls[-1], ("show_room_code", ("RF",)))

    def test_ping_replies_with_pong(self):
        main_mod, _ = load_main_module()
        local_bridge = FakeWebRTCBridge.instances[0]
        local_bridge.is_connected = True
        main_mod.on_connect("browser-1")
        local_bridge.sent.clear()

        main_mod.on_message(json.dumps({"type": "ping"}), "reliable", "browser-1")

        self.assertEqual(len(local_bridge.sent), 1)
        payload, channel, target = local_bridge.sent[0]
        self.assertEqual(json.loads(payload), {"type": "pong"})
        self.assertEqual(channel, "reliable")
        self.assertEqual(target, "browser-1")


    def test_game_room_join_targeting_self_keeps_p1_mode(self):
        main_mod, _ = load_main_module()
        local_bridge = FakeWebRTCBridge.instances[0]
        local_bridge.room_code = "4F"
        local_bridge.is_connected = True
        main_mod.on_connect("browser-1")

        main_mod.on_message(
            json.dumps({"type": "game_room_join", "host_device_room_id": "4F"}),
            "reliable",
            "browser-1",
        )

        self.assertEqual(main_mod.device_role, "P1")
        self.assertEqual(len(FakeWebRTCBridge.instances), 1)


if __name__ == "__main__":
    unittest.main()
