"""Targeted command-port operations for the local transfer console."""

import queue
import re
import time


class Cancelled(Exception):
    pass


def node_id(value):
    if isinstance(value, str) and re.fullmatch(r"!?[0-9a-fA-F]{1,8}", value):
        number = int(value.lstrip("!"), 16)
        if 0 < number < 0xFFFFFFFF:
            return number
    raise ValueError("Use a unicast node ID such as !a1b2c3d4.")


def file_path(value):
    if (not isinstance(value, str) or not value.startswith("/") or
            any(part in ("", ".", "..") for part in value[1:].split("/")) or
            re.search(r"[\x00-\x1f\x7f\\]", value) or len(value.encode()) > 127):
        raise ValueError("Enter an absolute file path of up to 127 bytes, such as /survey.csv.")
    return value


def devices():
    try:
        from serial.tools.list_ports import comports
    except ImportError:
        raise RuntimeError("Install the radio driver with python3 -m pip install meshtastic.")
    return [{"device": p.device, "label": p.description} for p in sorted(comports())
            if p.vid is not None or not p.device.startswith("/dev/ttyS")]


class Radio:
    def __init__(self, device, port):
        if not device or device not in [p["device"] for p in devices()]:
            raise ValueError("Select a detected serial port. Refresh the list after connecting your radio.")
        try:
            from meshtastic.serial_interface import SerialInterface
            from pubsub import pub
        except ImportError:
            raise RuntimeError("Install radio support with python3 -m pip install meshtastic.")
        self.pub = pub
        self.device = device
        self.port = port
        self.replies = queue.Queue(maxsize=32)
        self.interface = SerialInterface(devPath=device, timeout=15, connectNow=False)
        try:
            self.interface.connect()
            self.interface.waitForConfig()
            self.local = self.interface.localNode.nodeNum
            pub.subscribe(self._receive, "meshtastic.receive")
        except (Exception, SystemExit):
            # A failed handshake must not leave the serial port locked.
            self.interface.close()
            raise

    def close(self):
        self.pub.unsubscribe(self._receive, "meshtastic.receive")
        self.interface.close()

    @property
    def connected(self):
        return self.interface.isConnected.is_set()

    def nodes(self):
        result = []
        for num, node in (self.interface.nodesByNum or {}).copy().items():
            if num != self.local and 0 < num < 0xFFFFFFFF:
                user = node.get("user", {})
                name = user.get("longName") or user.get("shortName") or "Unnamed node"
                result.append({"id": f"!{num:08x}", "name": name})
        return sorted(result, key=lambda n: n["name"].casefold())

    def _receive(self, packet, interface):
        if interface is not self.interface or packet.get("to") != self.local:
            return
        data = packet.get("decoded", {})
        # The SDK renders known port names as strings. Its raw packet always
        # carries the numeric value, including custom command ports.
        raw = packet.get("raw")
        port = raw.decoded.portnum if raw is not None else data.get("portnum")
        if port != self.port or not isinstance(data.get("payload"), bytes):
            return
        reply = data["payload"].decode("utf-8", "replace")
        if reply.startswith(("OK:", "Error:", "State:", "Unknown command:")):
            try:
                self.replies.put_nowait((packet.get("from"), reply))
            except queue.Full:
                pass

    def send(self, node, text):
        if not self.connected:
            raise ConnectionError("Radio disconnected. Reconnect and check both nodes.")
        if node == self.local or not 0 < node < 0xFFFFFFFF:
            raise ValueError("Choose a remote node, separate from the USB radio.")
        self.interface.sendData(text.encode(), destinationId=node, portNum=self.port, wantAck=True)

    def request(self, node, text, cancel=None, timeout=20):
        # Only one command is in flight. Ignore unrelated and late replies.
        while not self.replies.empty():
            self.replies.get_nowait()
        command = text.partition(":")[0]
        expected = {"STATUS": "State:", "ABORT": ("OK: Transfer aborted", "OK: No active transfer"),
                    "RECV": "OK: Starting RECV", "SEND": "OK: Starting SEND"}[command]
        if cancel and cancel.is_set():
            raise Cancelled()
        self.send(node, text)
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if not self.connected:
                raise ConnectionError("Radio disconnected. Reconnect and check both nodes.")
            # Once SEND or RECV is on the wire, wait for its acknowledgement
            # before deciding whether this node belongs in the ABORT list.
            if cancel and cancel.is_set() and command == "STATUS":
                raise Cancelled()
            try:
                source, reply = self.replies.get(timeout=0.2)
            except queue.Empty:
                continue
            if source != node:
                continue
            if reply.startswith(("Error:", "Unknown command:")):
                raise RuntimeError(f"!{node:08x} · {reply}")
            if reply.startswith(expected):
                return reply
        raise TimeoutError(f"No reply from !{node:08x}. Check the link, module and command port.")

    def status(self, node, cancel=None):
        try:
            reply = self.request(node, "STATUS", cancel)
        except TimeoutError:
            if cancel is None:
                raise
            # A lost status reply is safe to retry. Never repeat a file command.
            reply = self.request(node, "STATUS", cancel)
        match = re.fullmatch(r"State: ([0-4]) bytes: (\d+) / (\d+) file: (.*)", reply)
        if not match:
            raise RuntimeError(f"Unexpected status from !{node:08x}. Check the module version.")
        state, done, total, path = match.groups()
        return {"state": ["Idle", "Receiving", "Sending", "Complete", "Error"][int(state)],
                "done": int(done), "total": int(total), "path": path}

    def transfer(self, source, target, path, dest, cancel, log, progress):
        if self.local in (source, target):
            raise ValueError("Both endpoints must be separate from the controller radio.")
        started = []
        try:
            log("tx", f"Preparing !{target:08x} to receive {dest}")
            self.request(target, "RECV:" + dest, cancel)
            started.append(target)
            log("rx", f"!{target:08x} is ready to receive.")
            self.request(source, f"SEND:!{target:08x}:{path}", cancel)
            started.append(source)
            log("tx", f"!{source:08x} is sending {path}.")
            if cancel.is_set():
                raise Cancelled()
            progress(0, 0)
            last = -1
            changed = time.monotonic()
            while not cancel.wait(5):
                rx = self.status(target, cancel)
                if rx["path"] != dest or rx["state"] not in ("Receiving", "Complete"):
                    raise RuntimeError(f"Receiver reported {rx['state']}. Check the destination file.")
                progress(rx["done"], rx["total"])
                if rx["done"] != last:
                    last = rx["done"]
                    changed = time.monotonic()
                elif time.monotonic() - changed > 120:
                    raise TimeoutError("No new data for two minutes. Check both nodes.")
                if rx["state"] == "Complete":
                    started.remove(target)
                    tx = self.status(source, cancel)
                    if (tx["state"] != "Complete" or tx["path"] != path or
                            tx["done"] != tx["total"] or tx["total"] != rx["done"] or
                            rx["done"] != rx["total"]):
                        raise RuntimeError("Could not confirm matching results. Check both nodes.")
                    return
            raise Cancelled()
        except Cancelled:
            # Never abort an unrelated transfer on a node that rejected our request.
            for node in reversed(started):
                self.send(node, "ABORT")
                log("tx", f"Sent ABORT to !{node:08x}.")
            raise
        except Exception:
            if started == [target]:
                self.send(target, "ABORT")
                log("tx", "Sent ABORT to the waiting receiver.")
            raise
