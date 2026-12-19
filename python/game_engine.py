import math
import random
import time


class GameEngine:
    WIDTH = 640
    HEIGHT = 480
    STARTING_HP = 100
    MOVE_BUDGET = 80
    MOVE_STEP = 8
    CLIMB_LIMIT = 12
    JUMP_HEIGHT = 40
    JUMP_DURATION_SECONDS = 0.7
    TANK_WIDTH = 24
    TANK_HEIGHT = 16
    BLAST_RADIUS = 48
    MAX_DAMAGE = 40
    GRAVITY = 0.8
    MAX_PROJECTILE_FRAMES = 120
    MIN_ANGLE = -45
    MAX_ANGLE = 90
    INITIAL_ANGLE = 33
    INITIAL_POWER = 100
    DEFAULT_SEED = 1

    PLAYER_IDS = ("P1", "P2")

    def __init__(self, seed=DEFAULT_SEED, clock=time.monotonic):
        if type(seed) is not int:
            raise ValueError("Map seed must be an integer.")

        self.seed = seed
        self._clock = clock
        self._terrain = self._generate_terrain(seed)
        self._players = {
            "P1": self._new_player(80, 1),
            "P2": self._new_player(560, -1),
        }
        self._active_player = "P1"
        self._turn = 1
        self._status = "player_turn"
        self._winner = None
        self._draw = False

    def _new_player(self, x, facing):
        return {
            "x": x,
            "facing": facing,
            "hp": self.STARTING_HP,
            "angle": self.INITIAL_ANGLE,
            "power": self.INITIAL_POWER,
            "move_remaining": self.MOVE_BUDGET,
            "jump_available": True,
            "jump_started_at": None,
            "jump_origin_surface_y": None,
        }

    def _generate_terrain(self, seed):
        rng = random.Random(seed)
        spacing = 64
        anchor_count = math.ceil((self.WIDTH - 1) / spacing) + 1
        anchors = [
            rng.randint(345, 390)
            for _ in range(anchor_count)
        ]
        terrain = []

        for x in range(self.WIDTH):
            segment = min(x // spacing, anchor_count - 2)
            start_x = segment * spacing
            fraction = (x - start_x) / spacing
            start_y = anchors[segment]
            end_y = anchors[segment + 1]
            surface_y = round(start_y + (end_y - start_y) * fraction)
            terrain.append(max(280, min(self.HEIGHT - 24, surface_y)))

        for start, end in ((60, 100), (540, 580)):
            for x in range(start, end + 1):
                terrain[x] = 360
        return terrain

    def _require_active_turn(self):
        if self._status != "player_turn" or self._active_player is None:
            raise ValueError("There is no active player turn.")
        self._advance_jumps(self._clock())
        return self._players[self._active_player]

    def _surface_y(self, x):
        return self._terrain[max(0, min(self.WIDTH - 1, int(x)))]

    @property
    def state(self):
        now = self._clock()
        self._advance_jumps(now)
        return {
            "status": self._status,
            "turn": self._turn,
            "active_player": self._active_player,
            "players": {
                player_id: self._player_state(player, now)
                for player_id, player in self._players.items()
            },
            "terrain": self._terrain.copy(),
            "seed": self.seed,
            "winner": self._winner,
            "draw": self._draw,
        }

    def _jump_progress(self, player, now):
        started_at = player["jump_started_at"]
        if started_at is None:
            return 0
        return max(
            0,
            min(1, (now - started_at) / self.JUMP_DURATION_SECONDS),
        )

    def _jump_lift(self, progress):
        return 4 * self.JUMP_HEIGHT * progress * (1 - progress)

    def _advance_jumps(self, now):
        for player in self._players.values():
            if player["jump_started_at"] is None:
                continue
            progress = self._jump_progress(player, now)
            foot_y = (
                player["jump_origin_surface_y"] - self._jump_lift(progress)
            )
            if progress >= 1 or (
                progress > 0 and foot_y >= self._surface_y(player["x"])
            ):
                player["jump_started_at"] = None
                player["jump_origin_surface_y"] = None

    def _player_state(self, player, now):
        progress = self._jump_progress(player, now)
        airborne = player["jump_started_at"] is not None
        surface_y = self._surface_y(player["x"])
        y = (
            round(
                player["jump_origin_surface_y"]
                - self._jump_lift(progress)
                - self.TANK_HEIGHT
            )
            if airborne
            else surface_y - self.TANK_HEIGHT
        )
        return {
            "x": player["x"],
            "y": y,
            "facing": player["facing"],
            "hp": player["hp"],
            "angle": player["angle"],
            "power": player["power"],
            "move_remaining": player["move_remaining"],
            "jump_available": player["jump_available"],
            "airborne": airborne,
            "jump_progress": progress,
        }

    def message(self, event=None):
        return {
            "type": "game_state",
            "state": self.state,
            "event": event,
        }

    def apply_command(self, command):
        if not isinstance(command, dict) or command.get("type") != "game_command":
            raise ValueError("Expected a game_command object.")

        action = command.get("action")
        if action in ("move", "jump"):
            direction = command.get("direction")
            if type(direction) is not int or direction not in (-1, 1):
                raise ValueError("Direction must be -1 or 1.")
            if action == "move":
                event = self.move(direction)
            else:
                event = self.jump(direction)
        elif action == "aim":
            event = self.adjust_aim(command.get("delta"))
        elif action == "power":
            event = self.adjust_power(command.get("delta"))
        elif action == "fire":
            event = self.fire()
        else:
            raise ValueError(f"Unknown game action: {action!r}.")

        return self.message(event)

    def move(self, direction):
        player = self._require_active_turn()
        if type(direction) is not int or direction not in (-1, 1):
            raise ValueError("Direction must be -1 or 1.")

        player["facing"] = direction
        distance = min(self.MOVE_STEP, player["move_remaining"])
        start_x = player["x"]
        if player["jump_started_at"] is not None:
            progress = self._jump_progress(player, self._clock())
            foot_y = (
                player["jump_origin_surface_y"] - self._jump_lift(progress)
            )
            for _ in range(distance):
                next_x = player["x"] + direction
                if next_x < 0 or next_x >= self.WIDTH:
                    break
                if foot_y > self._surface_y(next_x):
                    break
                player["x"] = next_x
        else:
            start_surface = self._surface_y(start_x)
            for _ in range(distance):
                next_x = player["x"] + direction
                if next_x < 0 or next_x >= self.WIDTH:
                    break

                height_change = self._surface_y(next_x) - start_surface
                if abs(height_change) > self.CLIMB_LIMIT:
                    break
                player["x"] = next_x

        moved = abs(player["x"] - start_x)
        player["move_remaining"] -= moved
        return {
            "type": "moved",
            "actor": self._active_player,
            "distance": moved,
            "move_remaining": player["move_remaining"],
        }

    def jump(self, direction):
        player = self._require_active_turn()
        if type(direction) is not int or direction not in (-1, 1):
            raise ValueError("Direction must be -1 or 1.")
        if not player["jump_available"]:
            raise ValueError("Jump has already been used this turn.")

        player["facing"] = direction
        player["jump_started_at"] = self._clock()
        player["jump_origin_surface_y"] = self._surface_y(player["x"])
        player["jump_available"] = False
        return {
            "type": "jumped",
            "actor": self._active_player,
            "distance": 0,
            "jump_available": False,
            "move_remaining": player["move_remaining"],
        }

    def adjust_aim(self, delta):
        player = self._require_active_turn()
        if type(delta) is not int:
            raise ValueError("Aim adjustment must be an integer.")
        player["angle"] = max(
            self.MIN_ANGLE,
            min(self.MAX_ANGLE, player["angle"] + delta),
        )
        return {
            "type": "aim_changed",
            "actor": self._active_player,
            "angle": player["angle"],
        }

    def adjust_power(self, delta):
        player = self._require_active_turn()
        if type(delta) is not int:
            raise ValueError("Power adjustment must be an integer.")
        player["power"] = max(0, min(100, player["power"] + delta))
        return {
            "type": "power_changed",
            "actor": self._active_player,
            "power": player["power"],
        }

    def _tank_collision(self, x, y, player_id):
        for target_id, player in self._players.items():
            if target_id == player_id:
                continue
            left = player["x"] - self.TANK_WIDTH / 2
            right = player["x"] + self.TANK_WIDTH / 2
            top = self._surface_y(player["x"]) - self.TANK_HEIGHT
            if left <= x <= right and top <= y <= top + self.TANK_HEIGHT:
                return target_id
        return None

    def _simulate_projectile(self, player_id):
        player = self._players[player_id]
        facing = player["facing"]
        start_x = player["x"] + facing * (self.TANK_WIDTH // 2 + 2)
        start_y = self._surface_y(player["x"]) - self.TANK_HEIGHT + 4
        angle = math.radians(player["angle"])
        speed = 8 + 0.12 * player["power"]
        velocity_x = speed * math.cos(angle) * facing
        velocity_y = -speed * math.sin(angle)
        x = float(start_x)
        y = float(start_y)
        trace = [[round(x), round(y)]]

        for _ in range(self.MAX_PROJECTILE_FRAMES):
            x += velocity_x
            y += velocity_y
            velocity_y += self.GRAVITY
            trace.append([round(x), round(y)])

            if x < 0 or x >= self.WIDTH or y < 0 or y >= self.HEIGHT:
                return None, "out_of_bounds", trace

            direct_hit = self._tank_collision(x, y, player_id)
            if direct_hit:
                return (round(x), round(y)), direct_hit, trace

            if y >= self._surface_y(round(x)):
                return (round(x), self._surface_y(round(x))), "terrain", trace

        return None, "out_of_bounds", trace

    def _apply_blast(self, impact, direct_hit):
        impact_x, impact_y = impact
        damage = {player_id: 0 for player_id in self.PLAYER_IDS}

        for player_id, player in self._players.items():
            if player_id == direct_hit:
                damage[player_id] = self.MAX_DAMAGE
                continue

            center_x = player["x"]
            center_y = self._surface_y(center_x) - self.TANK_HEIGHT / 2
            distance = math.hypot(center_x - impact_x, center_y - impact_y)
            if distance < self.BLAST_RADIUS:
                damage[player_id] = int(
                    self.MAX_DAMAGE * (1 - distance / self.BLAST_RADIUS)
                )

        for player_id, amount in damage.items():
            self._players[player_id]["hp"] = max(
                0,
                self._players[player_id]["hp"] - amount,
            )

        for terrain_x in range(
            max(0, impact_x - self.BLAST_RADIUS),
            min(self.WIDTH - 1, impact_x + self.BLAST_RADIUS) + 1,
        ):
            horizontal_distance = terrain_x - impact_x
            depth = math.sqrt(
                self.BLAST_RADIUS ** 2 - horizontal_distance ** 2
            )
            crater_bottom = min(
                self.HEIGHT - 1,
                round(impact_y + depth),
            )
            self._terrain[terrain_x] = max(
                self._terrain[terrain_x],
                crater_bottom,
            )

        return damage

    def fire(self):
        player = self._require_active_turn()
        if player["jump_started_at"] is not None:
            raise ValueError("Cannot fire before landing from a jump.")
        actor = self._active_player
        turn = self._turn
        self._status = "projectile"
        impact, impact_type, trace = self._simulate_projectile(actor)
        damage = {player_id: 0 for player_id in self.PLAYER_IDS}

        if impact is not None:
            direct_hit = impact_type if impact_type in self.PLAYER_IDS else None
            damage = self._apply_blast(impact, direct_hit)

        for player_id in self.PLAYER_IDS:
            if self._players[player_id]["hp"] == 0:
                self._players[player_id]["x"] = max(
                    0,
                    min(self.WIDTH - 1, self._players[player_id]["x"]),
                )

        defeated = [
            player_id
            for player_id in self.PLAYER_IDS
            if self._players[player_id]["hp"] == 0
        ]
        if defeated:
            self._status = "game_over"
            self._active_player = None
            self._draw = len(defeated) == 2
            self._winner = None if self._draw else (
                "P2" if defeated[0] == "P1" else "P1"
            )
        else:
            self._status = "player_turn"
            self._active_player = "P2" if actor == "P1" else "P1"
            self._turn += 1
            next_player = self._players[self._active_player]
            next_player["move_remaining"] = self.MOVE_BUDGET
            next_player["jump_available"] = True

        return {
            "type": "shot_resolved",
            "turn": turn,
            "actor": actor,
            "impact": list(impact) if impact is not None else None,
            "impact_type": impact_type,
            "damage": damage,
            "winner": self._winner,
            "draw": self._draw,
            "trace": trace,
        }
