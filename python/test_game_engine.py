import unittest

from game_engine import GameEngine


class GameEngineTests(unittest.TestCase):
    def test_starts_with_player_one_on_turn_one(self):
        game = GameEngine()

        self.assertEqual(game.state, {"active_player": "P1", "turn": 1})

    def test_sensor_hits_advance_turns_alternately(self):
        game = GameEngine()

        first_event = game.apply_sensor_hit()
        second_event = game.apply_sensor_hit()

        self.assertEqual(
            first_event,
            {
                "type": "sensor_hit",
                "actor": "P1",
                "turn": 1,
                "next_player": "P2",
                "next_turn": 2,
            },
        )
        self.assertEqual(
            second_event,
            {
                "type": "sensor_hit",
                "actor": "P2",
                "turn": 2,
                "next_player": "P1",
                "next_turn": 3,
            },
        )
        self.assertEqual(game.state, {"active_player": "P1", "turn": 3})


if __name__ == "__main__":
    unittest.main()
