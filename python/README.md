# Python game prototype

`game_engine.py` is the authoritative deterministic rules engine. It generates
a seeded destructible terrain profile, handles movement and jumping, simulates
projectile trajectories, applies blast damage, and ends the match on a win or
draw. `sensor_controller.py` maps Arduino sensor samples to game actions:

- A0 joystick X: movement (center 512, dead zone ±80)
- A1 joystick Y: aim (center 512, dead zone ±80)
- A2 potentiometer: launch power (0–100%, in 5% steps)
- D2 shock sensor: fire
- D3 active-low button: jump

The browser displays game state and can send commands only for the P2 bot.
Each new WebRTC client connection starts a fresh match and resets sensor mode.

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

The process emits an initial state and accepts `game_settings`, `sensor_input`
(`analog`, `jump`, or `fire`), and bot `game_command` JSON Lines on stdin.
Analog sensor messages contain raw `x`, `y`, and `power` values from 0 to 1023.
Run the focused tests with:

```powershell
python -m unittest -v test_game_engine.py test_sensor_controller.py
```
