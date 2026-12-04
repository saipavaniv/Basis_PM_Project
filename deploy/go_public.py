"""Put this computer's Basis API on the internet for the Vercel-hosted app, for free.

    python deploy/go_public.py          (or double-click go-public.bat)

1. Starts the API (python -m basis serve) unless it is already running.
2. Opens a Cloudflare quick tunnel to it: a free https://<random>.trycloudflare.com address, no account needed.
3. Publishes that address to the `backend-url` branch of your GitHub repo (backend.json). The Vercel app reads it
   from there, so the website keeps working even though the tunnel address changes every time.
4. Keeps both running, restarts the tunnel if it drops, and marks Basis offline when you press Ctrl+C.

Your computer must stay on and awake for the website to work.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = "http://127.0.0.1:8000"
BRANCH = "backend-url"
TUNNEL_RX = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
# children get their own process group, so Ctrl+C reaches only this script, which then shuts them down in order
GROUP = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}


def say(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def healthy(base: str, timeout: float = 5) -> bool:
    try:
        req = urllib.request.Request(base + "/api/health", headers={"User-Agent": "basis-go-public"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status == 200 and json.loads(r.read()).get("ok") is True
    except Exception:  # noqa: BLE001
        return False


def find_cloudflared() -> str | None:
    found = shutil.which("cloudflared")
    if found:
        return found
    for p in (r"C:\Program Files (x86)\cloudflared\cloudflared.exe", r"C:\Program Files\cloudflared\cloudflared.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links\cloudflared.exe")):
        if Path(p).exists():
            return p
    return None


def git(*args: str, cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=check)


def repo_url() -> str:
    r = git("remote", "get-url", "origin", cwd=ROOT, check=False)
    url = r.stdout.strip()
    if r.returncode != 0 or not url:
        sys.exit("This folder has no GitHub remote yet. Run publish-to-github.bat first, then try again.")
    return url


def announce(url: str | None) -> None:
    """Force-push a one-commit `backend-url` branch holding backend.json (no history piles up)."""
    payload = {"url": url, "online": url is not None, "updated": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with tempfile.TemporaryDirectory(prefix="basis-url-") as tmp:
        d = Path(tmp)
        git("init", "-q", cwd=d)
        git("checkout", "-q", "--orphan", BRANCH, cwd=d)
        (d / "backend.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        (d / "README.md").write_text("Written by deploy/go_public.py: where the Basis API is reachable right now.\n",
                                     encoding="utf-8")
        git("add", ".", cwd=d)
        git("-c", "user.name=Basis", "-c", "user.email=basis@localhost", "commit", "-q", "-m",
            "Backend " + ("online" if url else "offline"), cwd=d)
        r = git("push", "-q", "-f", repo_url(), f"{BRANCH}:{BRANCH}", cwd=d, check=False)
        if r.returncode != 0:
            say("Couldn't publish the address to GitHub:\n" + (r.stderr or r.stdout).strip()
                + "\nCheck that `git push` works in this folder (publish-to-github.bat signs you in).")
        else:
            say(f"Published: Basis is {'online at ' + url if url else 'offline'}")


def start_api() -> subprocess.Popen | None:
    if healthy(LOCAL):
        say("The API is already running on this computer; using it.")
        return None
    say("Starting the API…")
    p = subprocess.Popen([sys.executable, "-m", "basis", "serve"], cwd=ROOT, **GROUP)
    for _ in range(90):
        if healthy(LOCAL):
            say("API is up.")
            return p
        if p.poll() is not None:
            sys.exit("The API stopped while starting. Run `python -m basis serve` to see the error.")
        time.sleep(1)
    sys.exit("The API didn't answer within 90 seconds.")


def start_tunnel(cf: str) -> tuple[subprocess.Popen, str]:
    say("Opening a Cloudflare tunnel…")
    p = subprocess.Popen([cf, "tunnel", "--no-autoupdate", "--url", LOCAL], stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **GROUP)
    url, t0 = None, time.time()
    while time.time() - t0 < 60 and url is None:
        line = p.stdout.readline()
        if not line and p.poll() is not None:
            break
        m = TUNNEL_RX.search(line)
        if m:
            url = m.group(0)
    if not url:
        p.terminate()
        sys.exit("cloudflared didn't report a tunnel address. Check your internet connection and try again.")
    # keep draining its output so it never blocks
    import threading
    threading.Thread(target=lambda: [None for _ in p.stdout], daemon=True).start()
    for _ in range(45):                                   # the new address takes a few seconds to go live
        if healthy(url, timeout=8):
            break
        time.sleep(2)
    else:
        say("The tunnel opened but isn't answering yet; publishing anyway.")
    say(f"Tunnel live: {url}")
    return p, url


def main() -> None:
    os.chdir(ROOT)
    cf = find_cloudflared()
    if not cf:
        sys.exit("cloudflared isn't installed. In PowerShell run:\n"
                 "    winget install --id Cloudflare.cloudflared\n"
                 "then close and reopen the terminal and run this again.")
    env_text = (ROOT / ".env").read_text(encoding="utf-8", errors="ignore") if (ROOT / ".env").exists() else ""
    if "BASIS_PUBLIC_URL" not in env_text:
        say("Note: BASIS_PUBLIC_URL isn't in .env. Set it to your Vercel address (https://….vercel.app) so the "
            "website is allowed to call the API and reset emails link to the right place.")
    api = start_api()
    tunnel, url = start_tunnel(cf)
    announce(url)
    say("Basis is public. Keep this window open and the computer awake. Press Ctrl+C to go offline.")

    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGINT, stop)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, stop)
    try:
        while not stopping:
            time.sleep(2)
            if stopping:
                break
            if api is not None and api.poll() is not None:
                say("The API stopped; restarting it.")
                api = start_api()
            if tunnel.poll() is not None:
                say("The tunnel dropped; opening a new one.")
                tunnel, url = start_tunnel(cf)
                announce(url)
    finally:
        say("Going offline…")
        announce(None)
        for p in (tunnel, api):
            if p is not None and p.poll() is None:
                p.terminate()
        say("Stopped.")


if __name__ == "__main__":
    main()
