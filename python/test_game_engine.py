import unittest

from game_engine import GameEngine


class GameEngineTests(unittest.TestCase):
    def test_starts_with_two_full_health_tanks_and_player_one_active(self):
        game = GameEngine()

        self.assertEqual(
            game.state,
            {
                "status": "playing",
                "turn": 1,
                "active_player": "P1",
                "players": {"P1": {"hp": 3}, "P2": {"hp": 3}},
                "winner": None,
            },
        )

    def test_hit_damages_opponent_and_advances_turn(self):
        game = GameEngine()

        event = game.apply_shot(GameEngine.HIT)
        self.assertEqual(
            event,
            {
                "type": "shot_resolved",
                "turn": 1,
                "actor": "P1",
                "outcome": "hit",
                "target": "P2",
                "target_hp": 2,
                "winner": None,
            },
        )

        self.assertEqual(game.state["active_player"], "P2")
        self.assertEqual(game.state["turn"], 2)

    def test_miss_advances_turn_without_damage(self):
        game = GameEngine()

        event = game.apply_shot(GameEngine.MISS)

        self.assertEqual(
            event,
            {
                "type": "shot_resolved",
                "turn": 1,
                "actor": "P1",
                "outcome": "miss",
                "target": "P2",
                "target_hp": 3,
                "winner": None,
            },
        )

        self.assertEqual(game.state["players"]["P2"]["hp"], 3)
        self.assertEqual(game.state["active_player"], "P2")

    def test_three_hits_finish_match_and_reject_more_shots(self):
        game = GameEngine()

        game.apply_shot(GameEngine.HIT)
        game.apply_shot(GameEngine.MISS)
        game.apply_shot(GameEngine.HIT)
        game.apply_shot(GameEngine.MISS)
        event = game.apply_shot(GameEngine.HIT)

        self.assertEqual(event["winner"], "P1")
        self.assertEqual(game.state["status"], GameEngine.FINISHED)
        self.assertIsNone(game.state["active_player"])
        self.assertEqual(game.state["players"]["P2"]["hp"], 0)
        with self.assertRaises(ValueError):
            game.apply_shot(GameEngine.HIT)

    def test_rejects_unknown_shot_outcome_without_changing_state(self):
        game = GameEngine()
        initial_state = game.state

        with self.assertRaises(ValueError):
            game.apply_shot("critical")

        self.assertEqual(game.state, initial_state)


if __name__ == "__main__":
    unittest.main()
