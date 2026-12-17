class GameEngine:
    PLAYING = "playing"
    FINISHED = "finished"
    HIT = "hit"
    MISS = "miss"

    def __init__(self):
        self._players = ("P1", "P2")
        self._health = {"P1": 3, "P2": 3}
        self._active_player = "P1"
        self._turn = 1
        self._status = self.PLAYING
        self._winner = None

    @property
    def state(self):
        return {
            "status": self._status,
            "turn": self._turn,
            "active_player": self._active_player,
            "players": {
                player: {"hp": self._health[player]}
                for player in self._players
            },
            "winner": self._winner,
        }

    def apply_shot(self, outcome):
        if self._status != self.PLAYING:
            raise ValueError("The match is already finished.")
        if outcome not in (self.HIT, self.MISS):
            raise ValueError("Shot outcome must be 'hit' or 'miss'.")

        actor = self._active_player
        target = self._players[1 - self._players.index(actor)]
        turn = self._turn

        if outcome == self.HIT:
            self._health[target] -= 1

        if self._health[target] == 0:
            self._status = self.FINISHED
            self._active_player = None
            self._winner = actor
        else:
            self._active_player = target
            self._turn += 1

        return {
            "type": "shot_resolved",
            "turn": turn,
            "actor": actor,
            "outcome": outcome,
            "target": target,
            "target_hp": self._health[target],
            "winner": self._winner,
        }

    def message(self, event=None):
        return {
            "type": "game_state",
            "state": self.state,
            "event": event,
        }
