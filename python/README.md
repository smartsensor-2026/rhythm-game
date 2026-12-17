# Python game prototype

`game_engine.py` contains a small deterministic turn loop. Each sensor hit is
the current player's action and advances the turn to the other player. The
hardware entry point and the local mock device use the same game engine.

Run the mock device from this directory:

```powershell
python mock_device.py
```

Press Enter to simulate a sensor hit, or enter `q` to quit. Run the focused
tests with:

```powershell
python -m unittest -v test_game_engine.py
```
