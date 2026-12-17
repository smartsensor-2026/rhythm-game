from game_engine import GameEngine


def main():
    game = GameEngine()
    print("Mock sensor ready. Press Enter to simulate a hit, or q to quit.")

    while True:
        command = input("> ").strip().lower()
        if command == "q":
            break
        if command:
            print("Press Enter to simulate a hit, or q to quit.")
            continue

        event = game.apply_sensor_hit()
        print(
            f"{event['actor']} acted on turn {event['turn']}; "
            f"next: {event['next_player']} (turn {event['next_turn']})"
        )


if __name__ == "__main__":
    main()
