"""Start the GP scheduler app.

    python3 -m app                 serve on http://127.0.0.1:8765 and open a window
    python3 -m app --port 0        any free port
    python3 -m app --no-open       serve only (the Windows launcher opens the window)

The window is, in this order of preference: a pywebview window (if the
``webview`` package is installed), a Chrome/Chromium/Edge window in app mode
(``--app=URL``: no tabs, no address bar), or the default browser.  Closing the
window does not stop the server; Ctrl-C in the terminal does, and it also
stops the jobs the app started.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import threading
import urllib.request
import webbrowser

from app.server import App, make_server


def already_running(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1) as reply:
            return json.load(reply).get("app") == "gp-scheduler"
    except (OSError, ValueError):
        return False


def open_window(url: str) -> str:
    """Open ``url`` as an app window; returns how it was opened."""
    for name in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "msedge"):
        path = shutil.which(name)
        if path:
            subprocess.Popen([path, f"--app={url}", "--new-window"], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
            return name + " (app mode)"
    if shutil.which("wslview"):                          # WSL: the Windows browser
        subprocess.Popen(["wslview", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "wslview"
    if webbrowser.open(url):
        return "default browser"
    return ""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m app", description=__doc__.split("\n")[0])
    parser.add_argument("--port", type=int, default=8765, help="port (default 8765; 0 = any)")
    parser.add_argument("--no-open", action="store_true", help="do not open a window")
    parser.add_argument("--window", choices=("auto", "webview", "browser"), default="auto",
                        help="auto: pywebview if installed, else a browser window")
    parser.add_argument("--verbose", action="store_true", help="log every request")
    args = parser.parse_args(argv)

    if args.port and already_running(args.port):
        url = f"http://127.0.0.1:{args.port}/app/"
        print(f"The app is already running at {url}")
        if not args.no_open:
            open_window(url)
        return 0

    app = App()
    server = make_server(app, args.port)
    server.verbose = args.verbose
    url = f"http://127.0.0.1:{server.server_address[1]}/app/"
    print(f"GP scheduler app: {url}")
    print(f"Python for jobs: {sys.executable}")
    module = app.project.module()
    print("C++ module: " + (f"{module['build_type']} build" if module["built"]
                            else f"NOT BUILT ({module['error']})"))
    print("Ctrl-C stops the app and the jobs it started.")

    use_webview = False
    if not args.no_open and args.window in ("auto", "webview"):
        try:
            import webview                                # optional: pip install pywebview
            use_webview = True
        except ImportError:
            if args.window == "webview":
                print("pywebview is not installed (pip install pywebview); opening a browser.")

    try:
        if use_webview:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            webview.create_window("GP Scheduler", url, width=1400, height=900)
            webview.start()                               # returns when the window closes
        else:
            if not args.no_open:
                how = open_window(url)
                print(f"Opened with {how}." if how else f"Open {url} in a browser.")
            server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        running = app.jobs.running()
        if running:
            print(f"Stopping {len(running)} job(s)...")
            app.jobs.stop_all()
            for job in running:
                if job.process is not None:
                    try:
                        job.process.wait(timeout=12)
                    except subprocess.TimeoutExpired:
                        job.process.kill()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
