import unittest

from test_main_role_switch import load_main_module


class MatrixHudTests(unittest.TestCase):
    def test_format_game_hud_playing(self):
        main_mod, _ = load_main_module()
        state = {
            "status": "player_turn",
            "active_player": "P1",
            "players": {
                "P1": {"hp": 80, "power": 65, "items": ["shield", "heal"], "shield": True, "boost": False},
                "P2": {"hp": 40, "power": 90, "items": [], "shield": False, "boost": True},
            },
        }
        self.assertEqual(main_mod.format_game_hud(state, "P1"), "80,65,2,1,0,1")
        self.assertEqual(main_mod.format_game_hud(state, "P2"), "40,90,0,0,1,0")

    def test_format_game_hud_game_over(self):
        main_mod, _ = load_main_module()
        self.assertEqual(main_mod.format_game_hud({"status": "game_over", "winner": "P1", "draw": False}, "P1"), "WI")
        self.assertEqual(main_mod.format_game_hud({"status": "game_over", "winner": "P1", "draw": False}, "P2"), "LO")
        self.assertEqual(main_mod.format_game_hud({"status": "game_over", "winner": None, "draw": True}, "P1"), "DR")

    def test_format_game_hud_ignores_lobby(self):
        main_mod, _ = load_main_module()
        self.assertIsNone(main_mod.format_game_hud({"status": "lobby"}, "P1"))
        self.assertIsNone(main_mod.format_game_hud(None, "P1"))


if __name__ == "__main__":
    unittest.main()
