# Changelog

Versions are `__version__` in `app/plate_pulse/__init__.py`. A `vX.Y.Z` tag publishes that version as a GitHub release.

## Unreleased

- Docs: the README checks Plate & Pulse against the app standard (Command Center cc/1, AI Bridge, secrets, safety flags) and lists what's missing: the LibreLinkUp password still lives in `.env` instead of Windows Credential Manager.
- Docs: the install guide covers installing through Command Center, installs from `main` or a release instead of the old branch, and lists what Command Center can see and do.
- `installhub.json` is now `commandcenter.json`, with the same content.

## 1.1.0 - 2026-12-15

- **Command Center controls Plate & Pulse** (`/mcp`, the cc/1 standard): status (LibreLinkUp and the latest reading), settings (LibreLinkUp email, password only as set or not set, region; drink amounts), a Sync glucose now job, the log, and an `ask` tool that answers like the app's Ask box. Command Center's token, and only from this PC: the paired iPhone and anything else on the network get 403.
- `installhub.json` gains the control block.

## 1.0.0

- First versioned release of Plate & Pulse.
- **Install Hub:** a `vX.Y.Z` tag publishes `plate-pulse-X.Y.Z.zip` (the `app` folder) with `SHA256SUMS.txt`, and `install.bat hub` updates the app without asking anything or touching your sign-in shortcut.
- **Install Hub command center:** `installhub.json` also says how to start Plate & Pulse, its page and port (8765), and that it starts at sign-in from the Startup shortcut, so Install Hub can start, stop, open it and switch start-at-sign-in on or off.
