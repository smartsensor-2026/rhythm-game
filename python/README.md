# Python game prototype

`game_engine.py` is the authoritative deterministic rules engine. It generates
a seeded destructible terrain profile, handles movement and jumping, simulates
projectile trajectories, applies blast damage, and ends the match on a win or
draw. The hardware entry point maps a shock-sensor event to firing; browser
commands are applied by the same engine.

Run the mock device interactively from this directory:

```powershell
python mock_device.py
```

Enter `left`, `right`, `jump-left`, `jump-right`, `aim-left`, `aim-right`,
`power-down`, `power-up`, or `fire`. Enter `q` to quit.

The local E2E runner starts the mock Arduino as a JSON Lines process:

```powershell
python mock_device.py --server --seed 1
```

The process emits an initial state and accepts `game_command` JSON Lines on
stdin. Run the focused tests with:

```powershell
python -m unittest -v test_game_engine.py
```
