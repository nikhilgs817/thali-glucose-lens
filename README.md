# Plate & Pulse

Snap a photo of your Indian meal on your iPhone. Pick the dish, and the carbs and protein fill in.
Log your Humalog in one tap, and see how your FreeStyle Libre glucose responded over the next 3 hours.
Everything runs on your own Windows PC.

- **Install and use it:** [app/README.md](app/README.md)
- **Changes by version:** [CHANGELOG.md](CHANGELOG.md)
- Design: [docs/DESIGN.md](docs/DESIGN.md)
- Older standalone glucose service (optional now): [glucose-service/README.md](glucose-service/README.md)

## App standard (Command Center, AI Bridge)

Checked against the standard on Dec 23, 2026, at version 1.1.0.

| Rule | Status | How Plate & Pulse does it |
|---|---|---|
| Command Center control, protocol cc/1 | Meets | `app/plate_pulse/ccmcp.py` (copied from the command-center kit) and `control.py`. All nine `cc_*` tools, plus an `ask` tool. |
| `/mcp` on 127.0.0.1, token required | Meets, with a note | `http://127.0.0.1:8765/mcp`, Bearer token from `CommandCenter:mcp:plate-pulse`. The app's port also listens on the home network so the paired iPhone can reach it, so the server refuses `/mcp` from any address but this PC. |
| Manifest with a `control` block | Meets | `commandcenter.json` (renamed from `installhub.json`; Command Center reads both). |
| Release workflow on `vX.Y.Z` tags | Meets | `.github/workflows/release.yml` attaches `plate-pulse-X.Y.Z.zip` and `SHA256SUMS.txt`, and stops if the tag doesn't match `__version__`. |
| AI only through AI Bridge | Meets | The app makes no AI calls: Ask and the coach are rules over SQLite. `ccmcp.ask_ai()` is there for any later AI feature, with the token `CommandCenter:aibridge:plate-pulse`. |
| Secrets in Windows Credential Manager | **Missing** | The Command Center token is in Credential Manager, but the LibreLinkUp password is still in `app\.env`. Settings return it only as set or not set. |
| Risky actions flagged `confirm` | Meets | Nothing risky to flag: the one job, Sync glucose now, only reads. LibreLinkUp changes are flagged `restart`. |
| Trading actions flagged `market_hours` | Not needed | Nothing here touches trading. |

**Missing, to do next:** move the LibreLinkUp email and password from `app\.env` into Credential
Manager (for example `CommandCenter:secret:plate-pulse:LLU_PASSWORD`), have install.bat and the
Settings tool write there, and drop `.env` from the manifest's `keep` and `backup` lists.

Not a medical device. Don't use it for dosing decisions.
