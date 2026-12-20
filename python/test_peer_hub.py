import json
import unittest

from game_session import GameSession
from peer_hub import PeerHub


class PeerHubTests(unittest.TestCase):
    def setUp(self):
        self.session = GameSession()
        self.hub = PeerHub(self.session)
        self.browser_messages = []
        self.p2_messages = []

    def _decode(self, raw_list):
        return [json.loads(item) for item in raw_list]

    def test_registering_second_arduino_does_not_reset_active_match(self):
        self.hub.register_peer("browser-1", self.browser_messages.append, kind="browser", preferred_role="spectator")
        self.hub.handle_message("browser-1", json.dumps({"type": "lobby_start", "seed": 1}))
        self.hub.handle_local_fire()
        turn_before = self.session.game.state["turn"]

        peer = self.hub.register_peer("arduino-p2", self.p2_messages.append, kind="arduino", preferred_role="P2")

        self.assertEqual(peer["role"], "P2")
        self.assertEqual(self.session.game.state["turn"], turn_before)
        self.assertEqual(self.session.phase, "playing")

    def test_registering_peer_after_join_message_preserves_requested_role(self):
        self.hub.handle_message(
            "arduino-p2",
            json.dumps({
                "type": "lobby_join",
                "kind": "arduino",
                "preferred_role": "P2",
            }),
        )

        peer = self.hub.register_peer(
            "arduino-p2",
            self.p2_messages.append,
            kind="browser",
            preferred_role="spectator",
        )

        self.assertEqual(peer, {
            "peer_id": "arduino-p2",
            "kind": "arduino",
            "role": "P2",
        })

    def test_multiple_browsers_receive_the_same_lobby_broadcast(self):
        second_browser_messages = []
        self.hub.register_peer(
            "browser-1",
            self.browser_messages.append,
            kind="browser",
            preferred_role="spectator",
        )
        self.hub.register_peer(
            "browser-2",
            second_browser_messages.append,
            kind="browser",
            preferred_role="spectator",
        )

        browser_one = self._decode(self.browser_messages)
        browser_two = self._decode(second_browser_messages)
        lobby_one = [message for message in browser_one if message["type"] == "lobby_state"]
        lobby_two = [message for message in browser_two if message["type"] == "lobby_state"]
        self.assertEqual(lobby_one[-1], lobby_two[-1])
        self.assertEqual(
            {peer["peer_id"] for peer in lobby_one[-1]["peers"]},
            {"host", "browser-1", "browser-2"},
        )

    def test_versus_arduino_restricts_sensor_actions_to_each_players_turn(self):
        self.hub.register_peer("browser-1", self.browser_messages.append, kind="browser", preferred_role="spectator")
        self.hub.register_peer("arduino-p2", self.p2_messages.append, kind="arduino", preferred_role="P2")
        self.hub.handle_message("browser-1", json.dumps({"type": "lobby_settings", "game_mode": "versus-arduino"}))
        self.hub.handle_message("browser-1", json.dumps({"type": "lobby_start", "seed": 1}))

        # P1 턴에는 P2 아두이노 입력이 무시된다.
        self.hub.handle_message("arduino-p2", json.dumps({"type": "sensor_input", "event": "fire"}))
        self.assertEqual(self.session.game.state["active_player"], "P1")

        # 호스트(P1) 발사 후 P2 턴으로 넘어간다.
        self.hub.handle_local_fire()
        self.assertEqual(self.session.game.state["active_player"], "P2")

        # P2 턴에는 호스트(P1) 입력이 무시되고 P2 아두이노 입력만 반영된다.
        self.hub.handle_local_fire()
        self.assertEqual(self.session.game.state["active_player"], "P2")

        self.hub.handle_message("arduino-p2", json.dumps({"type": "sensor_input", "event": "fire"}))
        self.assertEqual(self.session.game.state["active_player"], "P1")

    def test_sensor_fire_during_jump_returns_a_game_error_without_crashing(self):
        self.hub.register_peer(
            "browser-1",
            self.browser_messages.append,
            kind="browser",
            preferred_role="spectator",
        )
        self.hub.register_peer(
            "arduino-p2",
            self.p2_messages.append,
            kind="arduino",
            preferred_role="P2",
        )
        self.hub.handle_message(
            "browser-1",
            json.dumps({
                "type": "lobby_settings",
                "game_mode": "versus-arduino",
            }),
        )
        self.hub.handle_message(
            "browser-1",
            json.dumps({"type": "lobby_start", "seed": 1}),
        )
        self.hub.handle_local_fire()

        self.hub.handle_message(
            "arduino-p2",
            json.dumps({"type": "sensor_input", "event": "jump"}),
        )
        self.hub.handle_message(
            "arduino-p2",
            json.dumps({"type": "sensor_input", "event": "fire"}),
        )

        errors = [
            message for message in self._decode(self.p2_messages)
            if message.get("type") == "game_error"
        ]
        self.assertEqual(len(errors), 1)
        self.assertIn("Cannot fire before landing", errors[0]["error"])
        self.assertEqual(self.session.game.state["active_player"], "P2")

    def test_p2_encoder_input_adjusts_p2_power_on_p2_turn(self):
        self.hub.register_peer(
            "browser-1",
            self.browser_messages.append,
            kind="browser",
            preferred_role="spectator",
        )
        self.hub.register_peer(
            "arduino-p2",
            self.p2_messages.append,
            kind="arduino",
            preferred_role="P2",
        )
        self.hub.handle_message(
            "browser-1",
            json.dumps({"type": "lobby_settings", "game_mode": "versus-arduino"}),
        )
        self.hub.handle_message("browser-1", json.dumps({"type": "lobby_start", "seed": 1}))
        self.hub.handle_local_fire()

        self.hub.handle_message(
            "arduino-p2",
            json.dumps({"type": "sensor_input", "event": "power", "direction": -1}),
        )

        power_state = [
            message for message in self._decode(self.p2_messages)
            if message.get("type") == "game_state"
            and isinstance(message.get("event"), dict)
            and message["event"].get("type") == "power_changed"
        ][-1]
        self.assertEqual(power_state["event"]["actor"], "P2")
        self.assertEqual(power_state["event"]["power"], 95)

    def test_lobby_start_broadcasts_lobby_and_game_state_to_all_peers(self):
        self.hub.register_peer("browser-1", self.browser_messages.append, kind="browser", preferred_role="spectator")
        self.browser_messages.clear()

        self.hub.handle_message("browser-1", json.dumps({"type": "lobby_start", "seed": 42}))
        decoded = self._decode(self.browser_messages)

        self.assertEqual([msg["type"] for msg in decoded], ["lobby_state", "game_state"])
        self.assertEqual(decoded[0]["phase"], "playing")
        self.assertEqual(decoded[1]["state"]["seed"], 42)
        self.assertEqual(decoded[1]["phase"], "playing")
        self.assertLess(decoded[0]["sequence"], decoded[1]["sequence"])

    def test_out_of_order_fast_sensor_samples_are_ignored(self):
        self.hub.register_peer(
            "browser-1", self.browser_messages.append, kind="browser", preferred_role="spectator"
        )
        self.hub.register_peer(
            "arduino-p2", self.p2_messages.append, kind="arduino", preferred_role="P2"
        )
        self.hub.handle_message(
            "browser-1",
            json.dumps({"type": "lobby_settings", "game_mode": "versus-arduino"}),
        )
        self.hub.handle_message(
            "browser-1", json.dumps({"type": "lobby_start", "seed": 1})
        )
        self.hub.handle_local_fire()

        self.hub.handle_message(
            "arduino-p2",
            json.dumps({
                "type": "sensor_input",
                "event": "analog",
                "sequence": 2,
                "x": 512,
                "y": 512,
                "power": 1023,
            }),
        )
        self.hub.handle_message(
            "arduino-p2",
            json.dumps({
                "type": "sensor_input",
                "event": "analog",
                "sequence": 1,
                "x": 512,
                "y": 512,
                "power": 0,
            }),
        )

        self.assertEqual(self.session.game.state["players"]["P2"]["power"], 100)

    def test_repeated_lobby_start_resends_state_without_restarting_match(self):
        self.hub.register_peer(
            "browser-1", self.browser_messages.append, kind="browser", preferred_role="spectator"
        )
        self.hub.handle_message(
            "browser-1", json.dumps({"type": "lobby_start", "seed": 42})
        )
        self.hub.handle_local_fire()
        turn_before = self.session.game.state["turn"]

        self.hub.handle_message(
            "browser-1", json.dumps({"type": "lobby_start", "seed": 7})
        )

        self.assertEqual(self.session.game.state["turn"], turn_before)
        self.assertEqual(self.session.game.state["seed"], 42)
        decoded = self._decode(self.browser_messages)
        self.assertEqual(decoded[-1]["type"], "game_state")
        self.assertEqual(decoded[-1]["state"]["turn"], turn_before)

    def test_p2_arduino_disconnect_resets_versus_arduino_match(self):
        self.hub.register_peer(
            "browser-1", self.browser_messages.append, kind="browser", preferred_role="spectator"
        )
        self.hub.register_peer(
            "arduino-p2", self.p2_messages.append, kind="arduino", preferred_role="P2"
        )
        self.hub.handle_message(
            "browser-1",
            json.dumps({"type": "lobby_settings", "game_mode": "versus-arduino"}),
        )
        self.hub.handle_message(
            "browser-1", json.dumps({"type": "lobby_start", "seed": 42})
        )
        self.browser_messages.clear()

        self.hub.unregister_peer("arduino-p2")

        self.assertEqual(self.session.phase, "lobby")
        decoded = [json.loads(msg) for msg in self.browser_messages]
        self.assertEqual([msg["type"] for msg in decoded], ["lobby_state", "game_state"])
        self.assertEqual(decoded[0]["phase"], "lobby")

    def test_disconnect_last_browser_resets_match_and_preserves_arduino_peer(self):
        self.hub.register_peer(
            "browser-1", self.browser_messages.append, kind="browser", preferred_role="spectator"
        )
        self.hub.register_peer(
            "arduino-p2", self.p2_messages.append, kind="arduino", preferred_role="P2"
        )
        self.hub.handle_message(
            "browser-1",
            json.dumps({"type": "lobby_settings", "game_mode": "versus-bot"}),
        )
        self.hub.handle_message(
            "browser-1", json.dumps({"type": "lobby_start", "seed": 42})
        )
        self.hub.handle_local_fire()

        self.hub.unregister_peer("browser-1")
        new_browser_messages = []
        self.hub.register_peer(
            "browser-2",
            new_browser_messages.append,
            kind="browser",
            preferred_role="spectator",
        )

        self.assertEqual(self.session.phase, "lobby")
        self.assertEqual(self.session.game.state["status"], "player_turn")
        self.assertEqual(self.session.game_mode, "versus-player")
        self.assertEqual(self.session.peer_role("arduino-p2"), "P2")
        reconnected_state = self._decode(new_browser_messages)
        self.assertEqual(reconnected_state[0]["phase"], "lobby")
        self.assertEqual(reconnected_state[-1]["type"], "game_state")
        self.assertEqual(reconnected_state[-1]["state"]["status"], "player_turn")

    def test_disconnect_browser_keeps_match_while_another_browser_remains(self):
        second_browser_messages = []
        self.hub.register_peer(
            "browser-1", self.browser_messages.append, kind="browser", preferred_role="spectator"
        )
        self.hub.register_peer(
            "browser-2",
            second_browser_messages.append,
            kind="browser",
            preferred_role="spectator",
        )
        self.hub.handle_message(
            "browser-1", json.dumps({"type": "lobby_start", "seed": 42})
        )
        self.hub.handle_local_fire()
        turn_before = self.session.game.state["turn"]

        self.hub.unregister_peer("browser-1")

        self.assertEqual(self.session.phase, "playing")
        self.assertEqual(self.session.game.state["turn"], turn_before)

    def test_analog_input_is_ignored_while_in_lobby(self):
        self.hub.register_peer(
            "browser-1", self.browser_messages.append, kind="browser", preferred_role="spectator"
        )
        self.browser_messages.clear()
        self.hub.handle_local_analog(1023, 512, None, now=1.0)
        self.assertEqual(self.browser_messages, [])


    def test_reregistering_peer_resets_fast_sensor_sequence(self):
        self.hub.register_peer(
            "browser-1", self.browser_messages.append, kind="browser", preferred_role="spectator"
        )
        self.hub.register_peer(
            "arduino-p2", self.p2_messages.append, kind="arduino", preferred_role="P2"
        )
        self.hub.handle_message("browser-1", json.dumps({"type": "lobby_start", "seed": 1}))
        self.hub._sensor_sequences["arduino-p2"] = 999
        self.hub.register_peer(
            "arduino-p2", self.p2_messages.append, kind="arduino", preferred_role="P2"
        )
        self.assertNotIn("arduino-p2", self.hub._sensor_sequences)



class ShotLockTests(unittest.TestCase):
    def test_input_is_ignored_while_the_shell_is_flying(self):
        session = GameSession()
        hub = PeerHub(session)
        hub.shot_frame_seconds = 10
        session.start_match()
        hub.handle_local_fire()
        x = session.game.state["players"]["P2"]["x"]

        hub.handle_message("b", '{"type":"game_command","action":"move","direction":-1}')
        hub.handle_local_jump()

        self.assertEqual(session.game.state["players"]["P2"]["x"], x)
        hub.handle_message("b", '{"type":"game_command","action":"restart"}')
        self.assertFalse(hub.shot_in_flight())

class HitSoundTests(unittest.TestCase):
    def test_buzzer_is_requested_only_when_someone_takes_damage(self):
        hub = PeerHub(GameSession())
        calls = []
        hub.on_damage = calls.append

        for damage in ({"P1": 0, "P2": 0}, {"P1": 0, "P2": 40}):
            hub.broadcast({"type": "shot", "event": {
                "type": "shot_resolved", "trace": [[0, 0]], "damage": damage,
            }})

        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
