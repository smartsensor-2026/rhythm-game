import argparse
import json
import sys
import time

from game_engine import GameEngine


P1_WIN_SCENARIO = (
    GameEngine.HIT,
    GameEngine.MISS,
    GameEngine.HIT,
    GameEngine.MISS,
    GameEngine.HIT,
)


def emit_message(game, event=None):
    print(json.dumps(game.message(event), separators=(",", ":")), flush=True)


def run_scenario(interval):
    game = GameEngine()
    emit_message(game)

    for outcome in P1_WIN_SCENARIO:
        if interval:
            time.sleep(interval)
        event = game.apply_shot(outcome)
        emit_message(game, event)


def run_interactive():
    game = GameEngine()
    print("Mock Arduino ready. Type h for hit, m for miss, or q to quit.")

    while game.state["status"] == GameEngine.PLAYING:
        command = input(f"{game.state['active_player']} turn {game.state['turn']}> ")
        outcome = command.strip().lower()
        if outcome == "q":
            return
        if outcome not in (GameEngine.HIT, GameEngine.MISS):
            print("Enter h, m, or q.")
            continue

        event = game.apply_shot(outcome)
        print(json.dumps(game.message(event), indent=2))

    print(f"Winner: {game.state['winner']}")


def main():
    parser = argparse.ArgumentParser(description="Mock Arduino sensor/game input")
    parser.add_argument(
        "--scenario",
        choices=("p1-wins",),
        help="emit a deterministic complete match scenario as JSON Lines",
    )
    parser.add_argument(
        "--jsonl",
        action="store_true",
        help="emit game-state JSON Lines (requires --scenario)",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=0.25,
        help="delay between scenario events in seconds",
    )
    args = parser.parse_args()

    if args.interval < 0:
        parser.error("--interval must not be negative")
    if args.jsonl and not args.scenario:
        parser.error("--jsonl requires --scenario")
    if args.scenario and not args.jsonl:
        parser.error("--scenario requires --jsonl")

    if args.scenario == "p1-wins":
        run_scenario(args.interval)
    else:
        run_interactive()


if __name__ == "__main__":
    main()
