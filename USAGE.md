# Usage Guide — Akita Meshtastic ZModem

This document supplements `README.md` with detailed usage examples and troubleshooting tips.

## Transfer console

### Try a file without radios

Run `python3 tools/console` in the checkout. Use `--no-browser` to print the
URL without launching a browser, or `--port 8888` to change the HTTP port.
The server listens only on this computer. Stop it with Ctrl+C.

1. Choose two virtual nodes or keep the defaults. The arrow button swaps them.
2. Use the sample CSV, choose **Browse** or drop a file on **Source file**.
3. Give the received copy an absolute path such as `/received.csv` and choose **Start transfer**.
4. Download the received bytes after verification. The console keeps the latest simulation input and output in memory for page reloads. Starting another transfer, switching modes or stopping the server replaces or clears them.

Simulation compiles the repository's C++ engine and mesh wrapper with
in-memory filesystems. It requires Python 3.9+ and a C++17 compiler. For
example, use `CXX=clang++ python3 tools/console` if you have Clang.
The console paces updates for readability. Its simulated speeds do not
predict radio throughput.

### Run a transfer over USB and LoRa

Use a USB controller radio and **two separate remote nodes** with mounted
filesystems, compatible mesh adapters and the current `ZmodemModule`.
The default PlatformIO stub build and the serial-only example cannot answer
the console's command requests. The module must be integrated into the remote
nodes' firmware. Restrict controller access in your integration if other
users can send commands on your mesh.

1. Install the optional radio dependency in your Python environment with `python3 -m pip install meshtastic`. Close programs using the serial port.
2. Run `python3 tools/console` and choose **Connect radio**. If you changed the command port on both remote nodes, pass the matching value with `--command-port`.
3. Select or enter each remote node ID. Enter the existing file path on the sender and a new file path on the receiver. The console accepts paths up to 127 UTF-8 bytes. Individual filesystems can impose smaller limits.
4. Review the paths. **RECV opens the destination for writing immediately**, so cancellation or failure can leave an empty or partial file. Confirm only when the destination is safe to overwrite.
5. The controller waits for the receiver's reply before sending the start command. It polls the receiver every five seconds and checks both final byte counts. Only simulation can directly compare the original and received contents.

Use **Node controls** to query or abort a transfer on a specific node,
including after reconnecting. A lost controller connection can leave a transfer
running. Check both nodes before retrying. The activity log keeps up to 100
events in memory and can be downloaded or cleared.

## Library example

- See `examples/Basic_Transfer/Basic_Transfer.ino` — a minimal send/receive example.

## Commands on `AKZ_ZMODEM_COMMAND_PORTNUM` (default 250)

Send commands by unicast to the node that should execute them. Start the receiver before the sender.

- Start send (from controller node):
  `SEND:!<NodeID>:/path/to/file`  — NodeID format: optionally prefixed with `!`, hex digits (e.g., `!a1b2c3d4`).
- Start receive (on recipient):
  `RECV:/path/to/save`
- Abort an active transfer:
  `ABORT`
- Query transfer state:
  `STATUS`

Paths must be absolute (`/file.bin`). Parent-directory components (`..`) and broadcast destinations are rejected. After COMPLETE or ERROR the next SEND/RECV starts a new transfer automatically.

The module replies on the command port. A status reply such as
`State: 3 bytes: 600 / 600 file: /survey.csv` reports one node's state.
The state codes are 0 idle, 1 receiving, 2 sending, 3 complete and 4 error.
The result remains available until another transfer or ABORT.

## Integration checklist

- Call `akitaZmodem.begin(mesh, FS, debugStream);` once at startup.
- In your `loop()` call `akitaZmodem.loop()` frequently (every 10-100ms is fine).
- When a packet arrives on port `AKZ_ZMODEM_DATA_PORTNUM`, forward it to the library with `akitaZmodem.processDataPacket(packet);` during any active transfer. Do this for both send and receive flows.

## Debugging

- Enable a `Stream` (e.g., `Serial`) for debug output when calling `begin()`.
- Watch for messages like `Transfer Complete!` and `Transfer Error`.
- If transfers stall, inspect hop limits and packet size settings (`setMaxPacketSize`).
- If sending stalls immediately after `SEND:`, make sure your integration forwards data-port packets while the node is sending, not only while it is receiving.

## Filesystem notes

- The library uses the Arduino `FS` API. Ensure SPIFFS/LittleFS is mounted before calling `begin()`.
- Example uses SPIFFS in `examples/Basic_Transfer`.

## Advanced

- Tune `_zmodemTimeout` via `setTimeout()` for networks with high latency.
- Use `setProgressUpdateInterval()` to control periodic progress logs.

## Quick build & verification

Run the protocol, transport, module and console tests, then compile the standalone ESP32 stub environment.

```bash
bash tests/native/run.sh
python3 tests/test_console.py
pio run -e esp32dev
```

To build the example sketch separately, open `examples/Basic_Transfer/Basic_Transfer.ino` in the Arduino IDE. Initialize the Meshtastic adapter for your board before uploading.

If you're integrating into Meshtastic firmware, copy the module into the firmware `src/modules/` and rebuild the full firmware with PlatformIO.

Native tests cover packet loss, fragmented frames, restarts, command replies and file integrity. Verify the integration and link performance on your radios before field use.

Host-side helper prerequisites:

- `tools/serial_proxy.py` requires `python3` and `pyserial`.
- `tools/auto_xmodem_test.py` requires `python3` and `sz` from `lrzsz`.
- These helpers are optional and do not replace on-device Meshtastic transfer testing.

## Notes

- The `AKZ_ZMODEM_COMMAND_PORTNUM` (default `250`) is used for text commands (`SEND:`/`RECV:`).
- The `AKZ_ZMODEM_DATA_PORTNUM` (default `251`) is used for the binary ZModem transfer packets.
- When troubleshooting, enable a `Stream` (e.g., `Serial`) in `begin()` for debug logs.
