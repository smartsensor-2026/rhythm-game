import time


class GameSensorController:
    CENTER = 512
    DEAD_ZONE = 80
    ANALOG_MAX = 1023
    AXIS_REPEAT_SECONDS = 0.1
    POWER_STEP = 5
    GAME_MODES = ("versus-player", "versus-bot")

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._game_mode = "versus-player"
        self._axis_directions = {"move": 0, "aim": 0}
        self._axis_times = {"move": None, "aim": None}

    def set_game_mode(self, game_mode):
        if game_mode not in self.GAME_MODES:
            raise ValueError("Unknown game mode.")
        self._game_mode = game_mode
        self._reset_axis_inputs()

    def allows_remote_game_command(self, game):
        state = game.state
        return (
            self._game_mode == "versus-bot"
            and state["status"] == "player_turn"
            and state["active_player"] == "P2"
        )

    def process_analog(self, game, x, y, power, now=None):
        self._validate_analog_value(x, "X axis")
        self._validate_analog_value(y, "Y axis")
        self._validate_analog_value(power, "Power")

        state = game.state
        if state["status"] != "player_turn" or state["active_player"] is None:
            self._reset_axis_inputs()
            return []
        if self._is_bot_turn(state):
            self._reset_axis_inputs()
            return []

        now = self._clock() if now is None else now
        move_direction = self._axis_direction(x)
        aim_direction = self._axis_direction(y)
        packets = []

        if self._axis_action_due("move", move_direction, now):
            packets.append(
                game.apply_command({
                    "type": "game_command",
                    "action": "move",
                    "direction": move_direction,
                })
            )

        if self._axis_action_due("aim", aim_direction, now):
            packets.append(
                game.apply_command({
                    "type": "game_command",
                    "action": "aim",
                    "delta": aim_direction,
                })
            )

        active_player = game.state["active_player"]
        if active_player is not None:
            current_power = game.state["players"][active_player]["power"]
            target_power = self._power_from_analog(power)
            if target_power != current_power:
                packets.append(
                    game.apply_command({
                        "type": "game_command",
                        "action": "power",
                        "delta": target_power - current_power,
                    })
                )

        return packets

    def jump(self, game):
        state = game.state
        if state["status"] != "player_turn" or state["active_player"] is None:
            return None
        if self._is_bot_turn(state):
            return None

        player = state["players"][state["active_player"]]
        return game.apply_command({
            "type": "game_command",
            "action": "jump",
            "direction": player["facing"],
        })

    def fire(self, game):
        state = game.state
        if state["status"] != "player_turn" or state["active_player"] is None:
            return None
        if self._is_bot_turn(state):
            return None

        return game.apply_command({
            "type": "game_command",
            "action": "fire",
        })

    def _is_bot_turn(self, state):
        return (
            self._game_mode == "versus-bot"
            and state["active_player"] == "P2"
        )

    def _axis_action_due(self, axis, direction, now):
        if direction == 0:
            self._axis_directions[axis] = 0
            self._axis_times[axis] = None
            return False

        if (
            direction != self._axis_directions[axis]
            or self._axis_times[axis] is None
            or now - self._axis_times[axis] >= self.AXIS_REPEAT_SECONDS
        ):
            self._axis_directions[axis] = direction
            self._axis_times[axis] = now
            return True
        return False

    def _axis_direction(self, value):
        if value > self.CENTER + self.DEAD_ZONE:
            return 1
        if value < self.CENTER - self.DEAD_ZONE:
            return -1
        return 0

    def _power_from_analog(self, value):
        scaled_power = value * 100 / self.ANALOG_MAX
        quantized_power = int(
            (scaled_power + self.POWER_STEP / 2) // self.POWER_STEP
        ) * self.POWER_STEP
        return min(100, quantized_power)

    def _validate_analog_value(self, value, name):
        if type(value) is not int or not 0 <= value <= self.ANALOG_MAX:
            raise ValueError(f"{name} must be an integer from 0 to 1023.")

    def _reset_axis_inputs(self):
        self._axis_directions = {"move": 0, "aim": 0}
        self._axis_times = {"move": None, "aim": None}
