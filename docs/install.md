# Installing Sidequest

Step by step, on macOS and Linux. Agents are optional: the game plays on its own too,
see [Playing without agents](#playing-without-agents).

## What you need

- macOS, or Linux with a desktop (checked by hand on Debian 13).
- Python 3.12 or newer.
- git, or a browser to download the code as a ZIP.
- Claude Code or Codex, if the agent is to be your ally in the game.

Nothing is installed system-wide apart from what step 1 asks for: the game and everything
it needs live in its own folder, with saves in `data/`. Step 5 edits the selected agent’s hooks.

## 1. Python

**macOS.** The `python3` that comes with macOS is 3.9, too old. Get a newer one from
[python.org](https://www.python.org/downloads/macos/) or with `brew install python`, then
check in a new terminal:

```sh
python3 --version   # Python 3.12 or newer
```

**Linux.** The window is WebKitGTK from the system, and the hook needs an `nc` that speaks to
Unix sockets. On Debian and Ubuntu:

```sh
sudo apt install python3-venv python3-gi gir1.2-webkit2-4.1 netcat-openbsd
python3 --version   # Python 3.12 or newer
```

On other distributions the same packages go by their own names: Python's GObject bindings,
WebKit2GTK 4.1 and its GObject introspection data, and OpenBSD netcat.

## 2. Get the game

```sh
git clone https://github.com/GrimVo1d/sidequest.git
cd sidequest
```

Without git: on the [repository page](https://github.com/GrimVo1d/sidequest) press
**Code → Download ZIP**, unpack it and `cd` into the folder in a terminal.

Keep the folder close to the root of the disk, for example in your home folder: the path to
it becomes the path to the game's socket, and a socket path has a length limit (103
bytes). The self-check says so if the path is too long.

## 3. The environment

The game's dependencies go into `.venv` inside the folder.

**macOS:**

```sh
python3 -m venv .venv
python3 dev/vendor_wheel.py
.venv/bin/pip install -r requirements.txt
```

**Linux**: with `--system-site-packages`, so the environment sees WebKitGTK from step 1:

```sh
python3 -m venv --system-site-packages .venv
python3 dev/vendor_wheel.py
.venv/bin/pip install -r requirements.txt
```

## 4. Open the game

```sh
.venv/bin/python -m sidequest
```

The window opens on the menu. The language and the interface size are in the settings.

## 5. Connect agents

Use **Agents** in the game or choose one command. Each file gets its own preview
and confirmation. Sidequest saves existing files in `data/backups/` before editing
its entries. Claude Code uses `~/.claude/settings.json`. Codex uses
`$CODEX_HOME/hooks.json`, normally `~/.codex/hooks.json`.

```sh
.venv/bin/python -m sidequest install codex
.venv/bin/python -m sidequest install claude
.venv/bin/python -m sidequest install both
```

For Codex, review and trust Sidequest's commands in `/hooks` in the CLI or **Settings → Hooks**
in the desktop app. Restart existing Claude Code sessions. Start a task with the game open
and look for its project in **Agents**. Only observed events count. Some tools may send none.

Use `.venv/bin/python -m sidequest check codex` (or `claude` or `both`) to check configuration
and local delivery. A successful test cannot confirm trust inside Codex. Closing the window
stops both receivers.

## Playing without agents

Skip step 5. Steps 1–4 are the whole install, and nothing outside the game's folder
changes.

What you can play:

- **Classic**: alone, 20 minutes, the final boss at the end.
- **Campaign**: five maps in a row, a boss at the end of each.
- **Daily task**: the day's map and modifiers, the same all day long.

Two modes need an agent: **With an agent** (the allies are your live agents) and
**Session ghost** (the ally replays one of your past sessions; without them the list is
empty). The **Agents** screen will say that Sidequest is not connected; that is
expected.

If you get an agent later, do step 5 then; your records and progress stay.

## Updating

```sh
git pull
python3 dev/vendor_wheel.py
.venv/bin/pip install -r requirements.txt
```

If the update changed the hook, the self-check says "sidequest-emit.sh changed after it
was installed": look at the change if you like and connect again (step 5). With the ZIP,
download the new one and copy your `data/` folder into it to keep your progress.

## Removing

```sh
.venv/bin/python -m sidequest uninstall both
```

Use `claude` or `codex` instead of `both` to disconnect one provider. The **Agents**
screen offers the same choice. This removes only Sidequest hooks and keeps a backup.
Delete the project folder only if you also want to remove your local saves and backups.

## If something goes wrong

- **`No module named 'gi'` on Linux.** The environment was made without
  `--system-site-packages`, or the packages from step 1 are missing. Install them, delete
  `.venv` and do step 3 again.
- **The Python version is too old.** `python3` is the system one: on macOS install a newer
  one (step 1) and open a new terminal; or name it in full, for example `python3.12 -m venv
  .venv`.
- **`No matching distribution found` in step 3.** The dependencies are installed only as
  ready-made packages, never built from source, and that Python is newer than the ones they
  are made for (3.12 to 3.15 now). Make `.venv` with one of those, for example `python3.14
  -m venv .venv`.
- **The self-check says "Sidequest is not connected to Claude Code"** after step 5: the
  hooks went into another settings file than the one Claude Code reads. If it says
  "disableAllHooks is on", Claude Code calls no hooks at all until that is removed.
- **"The entries point to another path — was the folder moved?"** Connect again from the
  new place (step 5).
- **The agent acts but nothing happens in the game.** Sessions started before step 5 do not
  have the hooks: restart them.
