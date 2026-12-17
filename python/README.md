# Python game prototype

`game_engine.py` contains the deterministic two-player match rules. Each tank
starts with 3 HP. A hit removes 1 HP from the opponent, a miss leaves HP
unchanged, and either result advances the turn. The match ends when a tank
reaches 0 HP. The hardware entry point currently treats a sensor hit as a
successful shot; the mock device can simulate hits and misses.

Run the mock device interactively from this directory:

```powershell
python mock_device.py
```

Enter `h` for a hit, `m` for a miss, or `q` to quit. To emit the deterministic
P1-win match as JSON Lines for integration tests, run:

```powershell
python mock_device.py --scenario p1-wins --jsonl
```

Run the focused tests with:

```powershell
python -m unittest -v test_game_engine.py
```
