import unittest

from game_engine import GameEngine


def flat_game():
    game = GameEngine()
    game._terrain = [[[360, game.HEIGHT]] for _ in range(game.WIDTH)]
    return game


def ground(top):
    return [[top, GameEngine.HEIGHT]]


class GameEngineTests(unittest.TestCase):
    def test_initial_state_has_seeded_map_and_two_full_health_tanks(self):
        game = GameEngine(seed=42)
        state = game.state

        self.assertEqual(len(state["terrain"]), GameEngine.WIDTH)
        self.assertEqual(state["status"], "player_turn")
        self.assertEqual(state["active_player"], "P1")
        self.assertEqual(state["players"]["P1"]["hp"], 100)
        self.assertEqual(state["players"]["P2"]["hp"], 100)
        self.assertEqual(state["players"]["P1"]["x"], 80)
        self.assertEqual(state["players"]["P2"]["x"], 560)

    def test_same_seed_generates_same_terrain(self):
        first = GameEngine(seed=42)
        second = GameEngine(seed=42)
        other_seed = GameEngine(seed=43)

        self.assertEqual(first.state["terrain"], second.state["terrain"])
        self.assertNotEqual(first.state["terrain"], other_seed.state["terrain"])

    def test_movement_and_jump_share_the_horizontal_budget(self):
        game = flat_game()

        event = game.jump(1)
        self.assertEqual(event["distance"], 24)
        self.assertEqual(game.state["players"]["P1"]["move_remaining"], 96)
        self.assertFalse(game.state["players"]["P1"]["jump_available"])

        for _ in range(12):
            game.move(1)
        state = game.state["players"]["P1"]
        self.assertEqual(state["move_remaining"], 0)
        self.assertEqual(state["x"], 200)

        with self.assertRaises(ValueError):
            game.jump(1)

    def test_movement_stops_at_a_steep_terrain_edge(self):
        game = flat_game()
        game._terrain[81] = ground(360 - GameEngine.CLIMB_LIMIT - 1)

        event = game.move(1)

        self.assertEqual(event["distance"], 0)
        self.assertEqual(game.state["players"]["P1"]["x"], 80)
        self.assertEqual(
            game.state["players"]["P1"]["move_remaining"],
            GameEngine.MOVE_BUDGET,
        )

    def test_move_climb_limit_applies_to_the_whole_step(self):
        game = flat_game()
        for offset, height in enumerate(range(358, 342, -2), start=1):
            game._terrain[80 + offset] = ground(height)

        event = game.move(1)

        self.assertEqual(event["distance"], 6)
        self.assertEqual(game.state["players"]["P1"]["x"], 86)

    def test_jump_clears_a_wall_within_the_jump_arc(self):
        game = flat_game()
        for x in range(88, 96):
            game._terrain[x] = ground(330)

        event = game.jump(1)

        self.assertEqual(event["distance"], GameEngine.JUMP_DISTANCE)
        self.assertEqual(game.state["players"]["P1"]["x"], 104)

    def test_jump_stops_at_a_wall_above_its_arc(self):
        game = flat_game()
        for x in range(88, 96):
            game._terrain[x] = ground(300)

        event = game.jump(1)

        self.assertLess(event["distance"], GameEngine.JUMP_DISTANCE)
        self.assertLess(game.state["players"]["P1"]["x"], 88)

    def test_aim_and_power_are_clamped(self):
        game = flat_game()

        game.adjust_aim(1000)
        game.adjust_power(1000)
        self.assertEqual(game.state["players"]["P1"]["angle"], GameEngine.MAX_ANGLE)
        self.assertEqual(game.state["players"]["P1"]["power"], 100)

        game.adjust_aim(-1000)
        game.adjust_power(-1000)
        self.assertEqual(game.state["players"]["P1"]["angle"], GameEngine.MIN_ANGLE)
        self.assertEqual(game.state["players"]["P1"]["power"], 0)

    def test_default_projectile_hits_opponent_and_carves_terrain(self):
        game = flat_game()
        terrain_before = game.state["terrain"]

        event = game.fire()
        state = game.state

        self.assertEqual(event["impact_type"], "P2")
        self.assertEqual(event["damage"], {"P1": 0, "P2": 40})
        self.assertEqual(state["players"]["P2"]["hp"], 60)
        self.assertEqual(state["active_player"], "P2")
        self.assertEqual(state["turn"], 2)
        self.assertNotEqual(state["terrain"], terrain_before)
        self.assertTrue(event["trace"])

    def test_shot_outside_map_resolves_without_damage(self):
        game = flat_game()
        game._players["P1"]["x"] = 5
        game._players["P1"]["facing"] = -1

        event = game.fire()

        self.assertEqual(event["impact_type"], "out_of_bounds")
        self.assertEqual(event["damage"], {"P1": 0, "P2": 0})
        self.assertEqual(game.state["active_player"], "P2")

    def test_both_tanks_dying_in_one_blast_is_a_draw(self):
        game = flat_game()
        game._players["P1"]["x"] = 540
        game._players["P1"]["hp"] = 20
        game._players["P2"]["hp"] = 20
        game.adjust_aim(-33)
        game.adjust_power(-100)

        event = game.fire()
        state = game.state

        self.assertEqual(event["impact_type"], "P2")
        self.assertEqual(state["status"], "game_over")
        self.assertTrue(state["draw"])
        self.assertIsNone(state["winner"])
        self.assertIsNone(state["active_player"])

    def test_blast_leaves_soil_above_the_hole_in_place(self):
        game = flat_game()
        game._terrain[300] = ground(200)
        game._apply_blast((300, 340), None)
        self.assertEqual(game._terrain[300], [[200, 292], [388, 480]])

    def test_tank_falls_into_water_and_loses(self):
        game = flat_game()
        for x in range(81, 100):
            game._terrain[x] = []

        game.move(1)

        self.assertEqual(game.state["players"]["P1"]["hp"], 0)
        self.assertEqual(game.state["winner"], "P2")

    def test_shot_passes_under_a_floating_island(self):
        game = flat_game()
        for x in range(200, 440):
            game._terrain[x] = [[100, 130], [360, 480]]

        event = game.fire()

        self.assertEqual(event["impact_type"], "P2")

    def test_full_physics_match_can_end_with_p1_winning(self):
        game = flat_game()
        game._players["P2"]["hp"] = 40

        event = game.fire()

        self.assertEqual(event["winner"], "P1")
        self.assertEqual(game.state["status"], "game_over")
        self.assertFalse(game.state["draw"])
        self.assertEqual(game.state["players"]["P2"]["hp"], 0)
        with self.assertRaises(ValueError):
            game.fire()

    def test_rejects_invalid_command_without_changing_state(self):
        game = flat_game()
        initial = game.state

        with self.assertRaises(ValueError):
            game.apply_command(
                {"type": "game_command", "action": "move", "direction": 0}
            )

        self.assertEqual(game.state, initial)


if __name__ == "__main__":
    unittest.main()
