"""Run with python3 tools/console. All console state lives in this process."""

import argparse
import base64
import json
import os
import secrets
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from radio import Cancelled, Radio, devices, file_path, node_id

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VIRTUAL = [{"name": "Pine Ridge", "id": "!a1b2c3d4"}, {"name": "Valley Base", "id": "!e5f60718"},
           {"name": "Summit Camp", "id": "!09ac381e"}]
SAMPLE = ("sample,elevation_m,temperature_c\n" +
          "".join(f"{i},{450 + i // 3},{18 - (i % 50) / 10:.1f}\n" for i in range(1, 601))).encode()
LIMIT = 1024 * 1024


class Console:
    def __init__(self, directory, port):
        self.binary = Path(directory) / ("loopback.exe" if os.name == "nt" else "loopback")
        self.port = port
        self.lock = threading.RLock()
        self.command = threading.Lock()
        self.cancel = threading.Event()
        self.radio = self.job = self.payload = self.output = self.worker = None
        self.session = secrets.token_hex(8)
        self.events = []
        self.log("info", "Simulation ready. No radio traffic will be sent.")
        self.log("ok", "Three virtual nodes available for local transfers.")

    def log(self, kind, message):
        with self.lock:
            self.events.append([time.strftime("%H:%M:%S"), kind, message])
            self.events = self.events[-100:]

    def snapshot(self):
        with self.lock:
            job = self.job and self.job.copy()
            if job:
                job["elapsed"] = job.get("end", time.monotonic()) - job.pop("start")
            return dict(session=self.session, device=self.radio.device if self.radio else None,
                        connected=self.radio.connected if self.radio else False,
                        nodes=self.radio.nodes() if self.radio else VIRTUAL, port=self.port,
                        sample=len(SAMPLE), events=self.events[:], job=job)

    def progress(self, done, total):
        with self.lock:
            self.job.update(state="Transferring", done=done, total=total)

    def simulate(self, source, target, path, dest, payload):
        if not self.binary.exists():
            self.log("info", "Building the local C++ transfer engine for this session…")
            try:
                subprocess.run([os.environ.get("CXX", "g++"), "-std=c++17", "-Itests/native/stubs",
                                "-Isrc", "tools/console/loopback.cpp", "src/AkitaMeshZmodem.cpp",
                                "src/utility/ZModemEngine.cpp", "-o", str(self.binary)],
                               cwd=ROOT, check=True, timeout=90)
            except (OSError, subprocess.SubprocessError):
                raise RuntimeError("Could not build the simulator. Install a C++17 compiler or set CXX.")
        if self.cancel.is_set():
            raise Cancelled()
        self.log("rx", f"!{target:08x} is ready to receive {dest}.")
        self.log("tx", f"!{source:08x} is sending {path}.")
        # Keep host paths out of the native process. Only file contents cross the pipes.
        with subprocess.Popen([str(self.binary), str(source), str(target), path, dest],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            try:
                proc.stdin.write(payload)
                proc.stdin.close()
                # Pace display of real receiver updates without simulating a LoRa data rate.
                delay = min(0.18, 6 * 256 / max(1, len(payload)))
                for line in proc.stdout:
                    if line == b"OK\n":
                        received = proc.stdout.read()
                        if proc.wait() == 0 and received == payload:
                            self.output = received
                            self.log("ok", "Verified the received file byte for byte.")
                            return
                        break
                    if self.cancel.wait(delay):
                        raise Cancelled()
                    self.progress(int(line), len(payload))
            finally:
                if proc.poll() is None:
                    proc.kill()
        raise RuntimeError("The local transfer did not pass verification.")

    def run(self, source, target, path, dest, payload):
        try:
            if self.radio:
                self.radio.transfer(source, target, path, dest, self.cancel, self.log, self.progress)
            else:
                self.simulate(source, target, path, dest, payload)
            result, message = "Complete", f"Transfer complete · {dest}"
        except Cancelled:
            result = "Cancelled"
            message = "Check both nodes for partial files." if self.radio else "Transfer cancelled."
        except (TimeoutError, ConnectionError) as exc:
            result, message = "Unconfirmed", str(exc)
        except (Exception, SystemExit) as exc:
            result, message = "Failed", str(exc) or "Transfer failed. Check the connection."
        with self.lock:
            self.job.update(state=result, end=time.monotonic(), message=message, active=False)
            self.log({"Complete": "ok", "Failed": "error", "Cancelled": "info"}[result], message)

    def start(self, data):
        source, target = node_id(data.get("source")), node_id(data.get("target"))
        if source == target:
            raise ValueError("Choose two different nodes.")
        path, dest = file_path(data.get("path")), file_path(data.get("dest"))
        payload = None
        if not self.radio:
            if not {source, target} <= {node_id(n["id"]) for n in VIRTUAL}:
                raise ValueError("Choose two virtual nodes.")
            if data.get("content") is not None:
                payload = base64.b64decode(data["content"], validate=True)
            elif data.get("reuse") and self.job and data["reuse"] == self.job["id"] and path == self.job["path"]:
                payload = self.payload
            elif path == "/survey.csv" and not data.get("reuse"):
                payload = SAMPLE
            else:
                raise ValueError("Choose the source file again.")
            if len(payload) > LIMIT:
                raise ValueError("Choose a file up to 1 MiB for simulation.")
        elif not self.radio.connected or data.get("content") is not None or not data.get("confirmed"):
            raise ValueError("Connect the radio and confirm the node paths before sending.")
        with self.lock:
            self.payload, self.output = payload, None
            self.cancel.clear()
            self.job = dict(id=secrets.token_hex(8), state="Preparing", active=True, start=time.monotonic(), done=0,
                            total=len(payload) if payload is not None else 0,
                            source=f"!{source:08x}", target=f"!{target:08x}", path=path, dest=dest)
            self.worker = threading.Thread(target=self.run, args=(source, target, path, dest, payload), daemon=True)
            self.worker.start()

    def action(self, action, data):
        if not self.command.acquire(blocking=False):
            raise ValueError("Another command is pending. Try again shortly.")
        try:
            if data.get("session") != self.session:
                raise ValueError("The radio connection changed. Review the current nodes.")
            if action == "clear":
                with self.lock:
                    self.events.clear()
            elif self.job and self.job["active"]:
                if action != "cancel" or data.get("job") != self.job["id"]:
                    raise ValueError("Finish or cancel the current transfer first.")
                with self.lock:
                    if self.job["active"]:
                        self.job["state"] = "Cancelling"
                        self.cancel.set()
            elif action == "start":
                self.start(data)
            elif action == "connect" and not self.radio:
                radio = Radio(data.get("device"), self.port)
                with self.lock:
                    self.radio = radio
                    self.session = secrets.token_hex(8)
                    self.job = self.payload = self.output = None
                    self.log("ok", f"Connected to {radio.device} · !{radio.local:08x}")
            elif action == "disconnect" and self.radio:
                with self.lock:
                    radio, self.radio = self.radio, None
                    self.session = secrets.token_hex(8)
                    self.job = self.payload = self.output = None
                    self.log("info", "Disconnected. Returned to simulation.")
                radio.close()
            elif action in ("status", "abort") and self.radio:
                node = node_id(data.get("node"))
                if action == "status":
                    result = self.radio.status(node)
                    self.log("rx", f"!{node:08x} · {result['state']} · {result['done']} / {result['total']} bytes")
                    return result
                reply = self.radio.request(node, "ABORT")
                self.log("rx", f"!{node:08x} · {reply}")
                return {"message": reply}
            else:
                raise ValueError("This action is no longer available.")
            return self.snapshot()
        finally:
            self.command.release()


ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"), "/valley.svg": ("valley.svg", "image/svg+xml"),
          "/akita.svg": ("akita.svg", "image/svg+xml")}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, value, mime="application/json", status=200):
        body = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def dispatch(self):
        host = self.headers.get("Host")
        if host not in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"):
            return self.send_error(403)
        app = self.server.app
        if self.command == "POST":
            if (self.headers.get("Origin") != f"http://{host}" or
                    self.headers.get_content_type() != "application/json"):
                return self.send_error(403)
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length < 2 * LIMIT:
                return self.send_error(413)
            data = json.loads(self.rfile.read(length))
            if isinstance(data, dict) and self.path.startswith("/api/"):
                return self.reply(app.action(self.path[5:], data))
        elif self.path in ASSETS:
            name, mime = ASSETS[self.path]
            return self.reply((HERE / name).read_bytes(), mime)
        elif self.path == "/api/state":
            return self.reply(app.snapshot())
        elif self.path == "/api/devices":
            return self.reply(devices())
        elif self.path.startswith("/api/file/"):
            with app.lock:
                if (app.output is not None and app.job["state"] == "Complete" and
                        self.path == "/api/file/" + app.job["id"]):
                    return self.reply(app.output, "application/octet-stream")
        self.send_error(404)

    def do_GET(self):
        try:
            self.dispatch()
        except (ConnectionResetError, BrokenPipeError):
            pass
        except (Exception, SystemExit) as exc:
            self.reply({"error": str(exc) or "Command failed. Check your radio."}, status=400)

    do_POST = do_GET


def main():
    parser = argparse.ArgumentParser(description="Akita Meshtastic ZModem console")
    parser.add_argument("--port", type=int, default=8765, help="local HTTP port")
    parser.add_argument("--command-port", type=int, default=250, help="Meshtastic command PortNum")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not 0 < args.command_port <= 511:
        parser.error("Use a command PortNum between 1 and 511.")
    with tempfile.TemporaryDirectory() as directory, ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        app = server.app = Console(directory, args.command_port)
        url = f"http://127.0.0.1:{server.server_port}"
        print(f"Akita transfer console · {url} · Press Ctrl+C to stop", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            if app.worker and app.worker.is_alive():
                app.cancel.set()
                app.worker.join(timeout=3)
            if app.radio:
                app.radio.close()


if __name__ == "__main__":
    main()
