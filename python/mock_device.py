import argparse
import json
import sys

from game_engine import GameEngine


INTERACTIVE_COMMANDS = {
    "left": {"action": "move", "direction": -1},
    "right": {"action": "move", "direction": 1},
    "jump-left": {"action": "jump", "direction": -1},
    "jump-right": {"action": "jump", "direction": 1},
    "aim-left": {"action": "aim", "delta": -1},
    "aim-right": {"action": "aim", "delta": 1},
    "power-down": {"action": "power", "delta": -5},
    "power-up": {"action": "power", "delta": 5},
    "fire": {"action": "fire"},
}


def emit(packet):
    print(json.dumps(packet, separators=(",", ":")), flush=True)


def run_server(seed):
    game = GameEngine(seed=seed)
    emit(game.message())

    for line in sys.stdin:
        try:
            command = json.loads(line)
            if not isinstance(command, dict):
                raise ValueError("Command must be a JSON object.")
            packet = game.apply_command(command)
        except (json.JSONDecodeError, ValueError) as error:
            packet = {
                "type": "game_error",
                "error": str(error),
                "state": game.state,
            }
        emit(packet)


def run_interactive(seed):
    game = GameEngine(seed=seed)
    print(
        "Mock Arduino ready. Commands: left, right, jump-left, jump-right, "
        "aim-left, aim-right, power-down, power-up, fire, q."
    )
    print(json.dumps(game.message(), indent=2))

    while game.state["status"] == "player_turn":
        command_name = input(
            f"{game.state['active_player']} turn {game.state['turn']}> "
        ).strip().lower()
        if command_name == "q":
            return

        action = INTERACTIVE_COMMANDS.get(command_name)
        if action is None:
            print("Unknown command.")
            continue

        try:
            packet = game.apply_command(
                {"type": "game_command", **action}
            )
        except ValueError as error:
            print(f"Invalid action: {error}")
            continue
        print(json.dumps(packet, indent=2))

    winner = game.state["winner"]
    print(f"Result: {winner if winner else 'draw'}")


def main():
    parser = argparse.ArgumentParser(description="Mock Arduino game device")
    parser.add_argument(
        "--server",
        action="store_true",
        help="read game_command JSON Lines from stdin and emit game state JSON Lines",
    )
    parser.add_argument("--seed", type=int, default=GameEngine.DEFAULT_SEED)
    args = parser.parse_args()

    if args.server:
        run_server(args.seed)
    else:
        run_interactive(args.seed)


if __name__ == "__main__":
    main()
