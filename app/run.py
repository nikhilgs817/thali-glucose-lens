"""Start Plate & Pulse.

    python run.py           start the server (the iPhone page works while it runs)
    python run.py --open    start it if needed and open the app window
    python run.py --demo    try it with made-up meals and readings (kept in data-demo)

The window is Microsoft Edge in app mode, so it looks like its own app with no tabs.
"""
import argparse
import logging
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def running(port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def open_window(port):
    url = f"http://localhost:{port}"
    if os.name == "nt":
        try:  # Edge app mode: its own window, no tabs or address bar
            subprocess.Popen(f'start "" msedge --app={url} --window-size=1240,900', shell=True)
            return
        except OSError:
            pass
    webbrowser.open(url)


def main():
    ap = argparse.ArgumentParser(description="Plate & Pulse")
    ap.add_argument("--open", action="store_true", help="open the app window")
    ap.add_argument("--demo", action="store_true", help="use made-up data in data-demo")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()

    if running(args.port):
        if args.open:
            open_window(args.port)
        return

    from dotenv import load_dotenv

    env = HERE / ".env"
    load_dotenv(env)
    os.environ["PP_ENV_FILE"] = str(env)
    data = HERE / ("data-demo" if args.demo else "data")
    data.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s",
                        handlers=[logging.FileHandler(data / "plate-pulse.log", encoding="utf-8"),
                                  *([logging.StreamHandler()] if sys.stdout else [])])

    import uvicorn
    from plate_pulse import server

    if args.demo:
        from tools.demo_data import seed
        seed(data)
    app = server.create_app(data, start_libre=not args.demo)
    if args.open:
        threading.Thread(target=lambda: (time.sleep(1.5), open_window(args.port)), daemon=True).start()
    uvicorn.run(app, host="0.0.0.0", port=args.port, log_config=None, access_log=False)


if __name__ == "__main__":
    main()
