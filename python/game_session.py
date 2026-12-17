from game_engine import GameEngine
from sensor_controller import GameSensorController


class GameSession:
    def __init__(self):
        self.reset()

    def reset(self):
        self.game = GameEngine()
        self.sensors = GameSensorController()
