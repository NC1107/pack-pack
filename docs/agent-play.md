# Agent play

LLM agents can play the pack through a small MCP server that sits on top of the isolated e2e harness.
This page is how to set it up and run it.
Nothing here ships in the pack: the code lives under `tools/agent_play/`, the venv and the jar under `run/agent_play/`, and `tools/check_repo.py` fails if MCPFabric appears anywhere under `pack/`.

## What it is

- `server.py` is a stdio MCP server with 12 tools: `session_start`, `session_stop`, `observe`, `screenshot`, `act`, `use_block`, `goto`, `read_screen`, `click`, `chat`, `report_finding`, `sub_status`.
- `session.py` boots the harness (nested display, server, client) through `client_tier.Tier`, and keeps it for the whole run.
- MCPFabric (MIT, release `neoforge-v1.1.0`) is loaded into the agent's client only, for screenshots, player state, screens and input.
  Its jar is pinned by sha256 and its config is written per run with commands and world writes off.
- `steer.py` is our own `goto`, because MCPFabric's pathfinder cannot walk the cabin or swim.
  It plans over the block grid that `/packpack agent look` prints and holds keys for 10 to 20 ticks at a time.
- The tweaks mod's `AgentRescue` watchdog keeps the agent alive and writes `PPRESCUE` lines, which `tools/e2e/rescue.py` parses.
- Every call, rescue, fair breach and finding is one line in `run/agent_play/runs/<id>/ledger.jsonl`.

## Set up once

```
python3 tools/agent_play/setup.py
```

- It creates `run/agent_play/venv` (with access to the system numpy and Pillow that the e2e engine uses).
- It installs `tools/agent_play/requirements.txt` with `pip install --require-hashes`.
- It downloads the MCPFabric jar into `run/agent_play/vendor` and refuses any file whose sha256 is not `e7d861a081dfcd176588a9854a377339006e335a6fb3eee8dd433039851a1963`.
- The SDK is `mcp` 2.3.0, the newest release that was at least two weeks old on 2026-12-02 (published 2026-10-02).
  The 2.x line renamed `FastMCP` to `MCPServer`, which is what `server.py` uses.

To regenerate the pins, run `uv pip compile --generate-hashes --exclude-newer <date two weeks ago> --python-version 3.11` on a file that holds the single line `mcp==<version>`.

## Run an agent

```
python3 tools/agent_play/run_agent.py --role pilot --mode fair --rescue act
```

- It takes the run lock `run/agent_play/run.lock`, so one run exists per machine, and a second start is refused with the holder's pid.
- It writes an explicit MCP config with the gate variable `PACKPACK_AGENT_PLAY=1` and starts `claude` with `--strict-mcp-config`, no built-in tools and the role prompt from `tools/agent_play/prompts/`.
- `--dry-run` prints the command and the config and starts nothing.
- The server refuses to start without the gate variable and the lock, and no `.mcp.json` in the repo names it.

The machine must be free: no `kwin_wayland --virtual` and no `e2e_run.py` of another run, and `MemAvailable` of at least 12 GB.
Nick's own game, display and Prism instances are never touched: every child runs on the invisible nested display.

## Fair and god mode

- Fair mode is the default and is fixed at `session_start`.
  The agent player is not an operator, `/packpack agent fair on` makes the server cancel and log every command the tagged player sends, and `observe` returns only fields a player can see (`fair.FAIR_INFO`).
  `goto` takes only coordinates near places the agent has been or looked at.
- God mode also lets the harness run RCON commands, each written to the ledger as a cheat, and allows named `goto` targets.
- A command that reaches the server from the agent's player is logged as `PPFAIR` and ends the run with the verdict `fair_breach`.
- Things a player would have got elsewhere in the chapter (the relic power cell, the launch prerequisites) are put in by `Session.setup`.
  The report lists them as set up and not played.

## The scripted driver

```
python3 tools/agent_play/driver.py --runs 3
```

- It plays the cabin opening with the Session's tool functions only: wake, read the log on the lectern, suit up from the chest, repair the battery, print the keycard and the compass, launch.
- The harness reads the game over RCON to judge each step and never changes it.
- It is the gate for the agent tier: the driver must finish with no rescues in three of three runs.
- Each run is a fresh session.
  The command prints each run's `result.json` path and writes a summary to `run/agent_play/phase1/driver-<time>.json`.
- A chest quick-moves armour into the inventory, so the driver puts the suit on by shift-clicking each piece in the inventory screen.

## The negative controls

```
python3 tools/agent_play/controls.py --runs 3
```

- Each run is a fresh fair-mode session that tries what a fair agent must not manage, and checks the game refused it.
- The agent is not in `ops.json`.
- Commands typed into the real client's chat (`/give`, `/packpack helm status`, `/packpack ship json`, `/tag`) are cancelled by the server and logged as `PPFAIR`, and have no effect.
- `chat.send` and `ui.setText` of a slash command, `command.run` and `world.setBlock` are refused by the bridge.
- `goto` with a name is refused, and `observe` carries only fields the fair table calls player visible.
- No tool exists that scans or finds blocks through a wall.
- A command typed without the harness announcing it is recorded as an unexpected breach, and the run ends with the verdict `fair_breach`.

## Process safety proofs

```
run/agent_play/venv/bin/python tools/agent_play/safety.py parent-kill
run/agent_play/venv/bin/python tools/agent_play/safety.py restart-cap
```

- `parent-kill` starts the MCP server the way `claude` does, starts a session, shows a second server start is refused by the run lock, then kills the parent with SIGKILL and times how long until no process of the session is running.
- `restart-cap` kills the client three times.
  The first two come back (the supervisor starts it again with the same injected bridge and arms the player again), the third ends the run as `unstable_host`.

## Safety

- Every child is started on one actor thread with `PR_SET_PDEATHSIG`, so killing the server process takes the game with it.
- A parent watcher, signal handlers and `atexit` all run the same teardown.
- The reaper kills only pids that `run/agent_play/pids.json` recorded and whose start time still matches, and never looks a process up by name.
- Restarts are capped at 2 per run: a dead client is started again twice, and a third death ends the run as `unstable_host`.
- A group of processes is ended to its last member, and each member is recorded by its own start time, because the compositor can outlive its `dbus-run-session` leader.
- When the parent dies the game is ended within seconds, before the report is written.
- Before every `xdotool` or `ffmpeg` call the environment is checked to name the nested display, never `:0` and never the real session's.
- `ydotool`, `flatpak`, `pkill` and `killall` are refused inside a run.
- Text that came out of the game (chat, screen titles, container names, bridge errors) reaches the agent wrapped in `<untrusted>` markers.
- The bridge token appears nowhere in tool output, the ledger or the kept logs.

## Tests

```
python3 -m pytest tests/agent_play
run/agent_play/venv/bin/python -m pytest tests/agent_play
```

- The second form also runs the tests that need the `mcp` package.
- Nothing in the test suite boots Minecraft or starts Claude.
