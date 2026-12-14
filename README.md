# Sidequest

A pixel-art game for macOS and Linux that you play while Claude Code or Codex works. It is an arena
survival in the spirit of Vampire Survivors, and the ally at your side is your agent: its
edits, commands, failing tests and commits arrive through local hooks and turn into
shots, waves, bosses and chests.

![A match: the player and the agent's robot ally fighting waves of bugs](docs/arena.png)

The game is in Russian and English and works fully offline.

## How it works

Claude Code runs `hooks/sidequest-emit.sh` and Codex runs `hooks/sidequest-codex-emit.sh`.
Each script forwards its events
to a local Unix socket that exists only while the game window is open. On the way in, the
normalizer keeps only what kind of action happened and drops everything else. Then the game
turns the event into a mechanic:

| The agent | In the game |
|---|---|
| Edits or writes a file | the ally fires a missile at the nearest bug |
| Reads or searches | a scan lights up enemies and slows them down |
| Runs a build | a turret next to the ally for 20 seconds |
| Starts a subagent | a spirit: Explore slows bugs, Plan heals you |
| Tests fail | "Red CI": bugs come faster and more often for 15 seconds; passing tests end it and give a shield |
| Commits / pushes | a commit bomb around the ally / a chest with gear |
| Asks you something | the game flags the project and pauses if no other ally is working |
| Finishes the task | the ally casts its ultimate and the match ends |

There are 8 weapons with evolutions, 6 classes with their own ability, 9 maps and 7 modes:
with your live agents, alone, a five-stage campaign, against a ghost of a past session,
the task of the day, Infinity, an endless run with the week's modifiers, and Trials, short
runs with a goal and a condition, from a boss rush to holding out without a single hit.

## Privacy and safety

- **It only watches.** The hook never returns a decision, never blocks, and always exits
  with code 0 without printing anything, so it adds nothing to the model's context.
  If the game hangs, the hook gives up after a second.
- **Your code stays out of it.** File contents, edit text, commands, prompts, tool output
  and the transcript are dropped by the normalizer before anything is stored or shown.
- **No network.** No ports, no HTTP, no requests to the internet. Every dependency and
  font is in the project.
- **Nothing runs in the background.** No daemons, no autostart. Close the window and the
  hooks quietly do nothing.
- **Settings are changed only on request.** The game edits `~/.claude/settings.json` or
  `~/.codex/hooks.json` only through
  the `install` and `uninstall` commands (or the same buttons in the game). They show the
  change and ask first, keep a backup in `data/backups/`, and touch only Sidequest's own
  entries.
- Everything else the game writes stays in `data/` inside the project folder.

The Claude hook is [28 lines of shell](hooks/sidequest-emit.sh). The events and fields it
relies on are described in [docs/events.md](docs/events.md).

## Install

You need Python 3.12 or newer and git (or the code as a ZIP). For solo play,
skip the optional `install` line. Step by step,
with updating, removing and what to do when something goes wrong:
[docs/install.md](docs/install.md).

**macOS.** The `python3` that ships with macOS is too old: get a newer one from python.org
or with `brew install python`.

```sh
git clone https://github.com/GrimVo1d/sidequest.git && cd sidequest
python3 -m venv .venv
python3 dev/vendor_wheel.py && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m sidequest install codex   # or claude or both
.venv/bin/python -m sidequest           # open the game
```

**Linux** (checked on Debian 13; elsewhere the same packages go by their own names). The
window is WebKitGTK from the system, so the environment is made with `--system-site-packages`
to see it, and the hook needs an `nc` that speaks to Unix sockets:

```sh
sudo apt install python3-venv python3-gi gir1.2-webkit2-4.1 netcat-openbsd
git clone https://github.com/GrimVo1d/sidequest.git && cd sidequest
python3 -m venv --system-site-packages .venv
python3 dev/vendor_wheel.py && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m sidequest install codex   # or claude or both
.venv/bin/python -m sidequest
```

In Codex, review and trust the Sidequest hooks with `/hooks` in the CLI or **Settings → Hooks**
in the desktop app. Restart any open Claude Code sessions. The **Agents** screen lets you
connect, check and disconnect each agent. Both can join one match as separate allies.

To disconnect, run `.venv/bin/python -m sidequest uninstall codex`, replacing `codex`
with `claude` or `both` as needed. Existing files are backed up before changes.

Other commands: `check codex`, `check claude`, `check both` (the self-check in the terminal), `sessions` (recent sessions).

## Development

```sh
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m sidequest --dev     # the window with the developer panel
python3 -m unittest                     # JS tests need JavaScriptCore or they may skip
.venv/bin/ruff format . && .venv/bin/ruff check . && .venv/bin/mypy
```

For a full run in Docker, see the [development checks](docs/style.md#tools).

- `sidequest/` is the Python core: the window, the socket receiver, the normalizer,
  the database (sqlite) and the self-check.
- `game/` is the window's page: the arena on Canvas 2D, the menu and the screens.
  Balance numbers live in `game/balance.json`.
- `dev/scenarios/` holds hand-written agent sessions for replay mode, so the game can be
  developed without a running agent. `dev/webkit/` has checks that drive a real WebKit
  window.
- The code style is in [docs/style.md](docs/style.md).

JavaScript that does not need the DOM (the arena simulation, avatars, GIF parsing) is
tested with the `jsc` that comes with macOS, so Node is not needed.

## Status

Sidequest is an independent project and is not affiliated with Anthropic; Claude Code is a
product of Anthropic.

The original source code and documentation are [MIT licensed](LICENSE). Original game
artwork, including pixel art encoded in JavaScript and the screenshot, remains all rights
reserved.
