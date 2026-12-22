"""Hardware-free tests for the HTTP console and command-port controller."""

import base64
import json
from pathlib import Path
import queue
import runpy
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

CONSOLE = Path(__file__).resolve().parents[1] / "tools" / "console"
sys.path.insert(0, str(CONSOLE))
from radio import Cancelled, Radio, file_path, node_id

server = runpy.run_path(str(CONSOLE / "__main__.py"))


class ConsoleTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        http = server["ThreadingHTTPServer"](("127.0.0.1", 0), server["Handler"])
        self.addCleanup(http.server_close)
        self.app = http.app = server["Console"](temporary.name, 250)
        self.url = f"http://127.0.0.1:{http.server_port}"
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.shutdown)

    def post(self, route, origin=None, **fields):
        body = json.dumps({"session": self.app.session, **fields}).encode()
        headers = {"Origin": origin or self.url, "Content-Type": "application/json"}
        try:
            with urlopen(Request(self.url + "/api/" + route, body, headers), timeout=5) as res:
                return json.load(res)
        except HTTPError as error:
            error.close()
            raise

    def test_local_only(self):
        with self.assertRaises(HTTPError) as error:
            self.post("clear", origin="http://example.com")
        self.assertEqual(error.exception.code, 403)
        with self.assertRaises(HTTPError):
            self.post("clear", session="stale")
        self.assertEqual(self.post("clear")["events"], [])

    def test_loopback_and_cancel(self):
        form = dict(source="!a1b2c3d4", target="!e5f60718", path="/test.bin", dest="/out.bin")
        for payload in [bytes(range(256)) * 3, b""]:
            job = self.post("start", **form, content=base64.b64encode(payload).decode())["job"]
            self.app.worker.join(30)
            self.assertEqual(self.app.job["state"], "Complete", self.app.job)
            self.assertEqual(self.app.job["done"], len(payload))
            with urlopen(self.url + "/api/file/" + job["id"], timeout=5) as download:
                self.assertEqual(download.read(), payload)
        job = self.post("start", **form, content=base64.b64encode(b"x" * 8192).decode())["job"]
        with self.assertRaises(HTTPError):
            self.post("cancel", job="stale")
        self.post("cancel", job=job["id"])
        self.app.worker.join(5)
        self.assertEqual(self.app.job["state"], "Cancelled")
        self.assertIsNone(self.app.output)

    def test_invalid_targets(self):
        for value in (None, "!0", "ffffffff", "123456789", "!-2", "0x11"):
            with self.assertRaises(ValueError):
                node_id(value)
        for value in (None, "/", "local", "/../file", "/a/./b", "/a//b", "/a\x00b", "/" + "é" * 64):
            with self.assertRaises(ValueError):
                file_path(value)
        with self.assertRaises(HTTPError):
            self.post("start", source="A1B2C3D4", target="!a1b2c3d4", path="/a", dest="/b")


class RadioTest(unittest.TestCase):
    def setUp(self):
        self.radio = Radio.__new__(Radio)
        self.radio.local, self.radio.port = 1, 250
        self.radio.replies = queue.Queue()
        self.radio.interface = Mock()
        self.cancel = Mock()
        self.cancel.wait.return_value = self.cancel.is_set.return_value = False
        self.sent = []
        self.replies = []

        def send(data, destinationId, portNum, wantAck):
            self.assertEqual(portNum, 250)
            self.assertTrue(wantAck)
            self.sent.append((destinationId, data))
            if self.replies:
                packet = {"from": destinationId, "to": 1, "decoded": {"portnum": 250, "payload": self.replies.pop(0)}}
                self.radio._receive(packet, self.radio.interface)

        self.radio.interface.sendData.side_effect = send

    def transfer(self):
        self.radio.transfer(2, 3, "/a", "/b", self.cancel, Mock(), Mock())

    def test_both_results_required(self):
        self.replies = [b"OK: Starting RECV to /b", b"OK: Starting SEND for /a",
                        b"State: 3 bytes: 128 / 128 file: /b", b"State: 3 bytes: 128 / 128 file: /a"]
        self.transfer()
        self.assertEqual(self.sent, [(3, b"RECV:/b"), (2, b"SEND:!00000003:/a"), (3, b"STATUS"), (2, b"STATUS")])
        self.replies = [b"OK: Starting RECV", b"OK: Starting SEND", b"State: 3 bytes: 128 / 128 file: /b",
                        b"State: 3 bytes: 129 / 129 file: /a"]
        with self.assertRaisesRegex(RuntimeError, "matching results"):
            self.transfer()

    def test_rejected_start(self):
        self.replies = [b"Error: Busy"]
        with self.assertRaisesRegex(RuntimeError, "Busy"):
            self.transfer()
        self.assertEqual(self.sent, [(3, b"RECV:/b")])
        self.replies = [b"OK: Starting RECV", b"Error: Missing file"]
        with self.assertRaisesRegex(RuntimeError, "Missing file"):
            self.transfer()
        self.assertEqual(self.sent[-1], (3, b"ABORT"))

    def test_cancel_while_waiting_for_receiver(self):
        self.replies = [b"OK: Starting RECV"]
        # Cancel immediately after sending RECV. Its reply still tells us
        # which endpoint we can safely stop.
        self.cancel.is_set.side_effect = [False, True, True]
        with self.assertRaises(Cancelled):
            self.transfer()
        self.assertEqual(self.sent, [(3, b"RECV:/b"), (3, b"ABORT")])

    def test_active_cancel(self):
        self.replies = [b"OK: Starting RECV", b"OK: Starting SEND"]
        self.cancel.wait.return_value = True
        with self.assertRaises(Cancelled):
            self.transfer()
        self.assertEqual(self.sent[-2:], [(2, b"ABORT"), (3, b"ABORT")])


if __name__ == "__main__":
    unittest.main()
