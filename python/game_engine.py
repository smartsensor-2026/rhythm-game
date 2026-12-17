class GameEngine:
    def __init__(self):
        self._players = ("P1", "P2")
        self._active_player_index = 0
        self._turn = 1

    @property
    def state(self):
        return {
            "active_player": self._players[self._active_player_index],
            "turn": self._turn,
        }

    def apply_sensor_hit(self):
        actor = self._players[self._active_player_index]
        turn = self._turn
        self._active_player_index = 1 - self._active_player_index
        self._turn += 1

        return {
            "type": "sensor_hit",
            "actor": actor,
            "turn": turn,
            "next_player": self._players[self._active_player_index],
            "next_turn": self._turn,
        }
