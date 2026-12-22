# Akita Courier for Meshtastic · User guide

[Project overview](README.md) · [Transfer console](#transfer-console) · [Firmware integration](#firmware-integration) · [Commands](#commands) · [Troubleshooting](#troubleshooting)

## Transfer console

### Try a file without radios

Run `python3 tools/console` in the checkout. Use `--no-browser` to print the
URL without launching a browser, or `--port 8888` to change the HTTP port.
The server listens only on this computer. Stop it with Ctrl+C.

1. Choose two virtual nodes or keep the defaults. The arrow button swaps them.
2. Use the sample CSV, choose **Browse** or drop a file on **Source file**.
3. Give the received copy an absolute path such as `/received.csv` and choose **Start transfer**.
4. Download the received bytes after verification. The console keeps the latest simulation input and output in memory for page reloads. Starting another transfer, switching modes or stopping the server replaces or clears them.

<details>
<summary>See the console on a narrow screen</summary>

<img src="docs/transfer-mobile.png" alt="Akita Courier on a narrow screen with the node and file controls above the transfer status" width="320">

</details>

Simulation compiles the repository's C++ engine and mesh wrapper with
in-memory filesystems. It requires Python 3.9+ and a C++17 compiler. For
example, use `CXX=clang++ python3 tools/console` if you have Clang.
The console paces updates for readability. Its simulated speeds do not
predict radio throughput.

### Run a transfer over USB and LoRa

Use a USB controller radio and **two separate remote nodes** with mounted
filesystems, compatible mesh adapters and the current `ZmodemModule`.
The standalone PlatformIO build uses stubs, and the example sketch reports
status over Serial. Integrate the [firmware module](#firmware-integration)
on both remote nodes to enable the console's command replies. Restrict controller access in your integration if other
users can send commands on your mesh.

1. Install the optional radio dependency in your Python environment with `python3 -m pip install meshtastic`. Close programs using the serial port.
2. Run `python3 tools/console` and choose **Connect radio**. If you changed the command port on both remote nodes, pass the matching value with `--command-port`.
3. Select or enter each remote node ID. Enter the existing file path on the sender and a new file path on the receiver. The console accepts paths up to 127 UTF-8 bytes. Individual filesystems can impose smaller limits.
4. Review the paths. **RECV opens the destination for writing immediately**, so cancellation or failure can leave an empty or partial file. Confirm only when the destination is safe to overwrite.
5. The controller waits for the receiver's reply before sending the start command. It polls the receiver every five seconds and checks both final byte counts. Only simulation can directly compare the original and received contents.

Use **Node controls** to query or abort a transfer on a specific node,
including after reconnecting. A lost controller connection can leave a transfer
running. Check both nodes before retrying. The activity log keeps up to 100
events in memory. Export it as `akita-courier-activity.txt` or clear it from the console.

## Firmware integration

### Add Courier to both remote nodes

1. In a Meshtastic firmware checkout, create `lib/Akita-Courier-for-Meshtastic/src/`. Copy these runtime files from this repository's `src/` directory, keeping the `utility/` subdirectory.

    ```text
    AkitaCourier.cpp
    AkitaCourier.h
    AkitaCourierConfig.h
    utility/ZModemEngine.cpp
    utility/ZModemEngine.h
    ```

2. Copy [ZmodemModule.h](src/modules/ZmodemModule.h) and [ZmodemModule.cpp](src/modules/ZmodemModule.cpp) into the firmware's `src/modules/` directory. Leave the standalone `main.cpp`, `globals.h`, `module.h`, `mesh-core.h`, `serial-interface.h` and the stubs under `lib/` in this checkout.
3. Register the module in the firmware's startup code. A firmware adapter with a module list and a `MeshInterface` instance can use the following pattern.

    ```cpp
    #include "modules/ZmodemModule.h"

    // Inside the mesh interface's initialization code
    modules.push_back(new ZmodemModule(*this));
    ```

4. Check your adapter against the target firmware. It must supply compatible `Filesystem`, `Log`, `Module`, `MeshInterface` and `MeshPacket` APIs, including packet `from` and `to` fields. Mount the filesystem before `ZmodemModule::setup()`. Schedule `loop()` and route incoming packets to `handleReceived()`.
5. Reserve distinct command and data ports on both nodes. Defaults are `AKZ_ZMODEM_COMMAND_PORTNUM=250` and `AKZ_ZMODEM_DATA_PORTNUM=251`. Rebuild the firmware for each board and verify a small test transfer.

### Use the library in a custom sketch

The [Basic Transfer sketch](examples/Basic_Transfer/Basic_Transfer.ino) shows the library API. Provide a Meshtastic adapter and a mounted Arduino filesystem.

| Call | When to use it |
| --- | --- |
| `courier.begin(mesh, SPIFFS, &Serial)` | Initialize once at startup. The debug stream is optional. |
| `courier.loop()` | Call frequently from the main loop to process frames, timeouts and retries. |
| `courier.processDataPacket(packet)` | Forward every transfer data packet during both sending and receiving. The sender also needs the receiver's replies. |
| `courier.startReceive("/received.bin")` | Open the receiving file and wait for the sender. |
| `courier.startSend("/test.bin", 0xe5f60718)` | Send the source file to a specific node. |
| `courier.abortTransfer()` | Cancel an active transfer and return to idle. |
| `courier.reset()` | Clear the last result. Starting a new transfer after completion or an error also clears it. |

For new sketches, include `AkitaCourier.h` and declare `AkitaCourier courier;`. Older sketches can still include `AkitaMeshZmodem.h` and `AkitaMeshZmodemConfig.h`. Copy those two forwarding headers as well if you maintain a manual installation that needs the old names. Update build scripts that list source files explicitly to compile `AkitaCourier.cpp`.

## Commands

Send each command by unicast to the node that should execute it. The module ignores broadcasts. Use a trusted mesh or restrict who can issue commands in your integration. The module has no controller allowlist.

For a transfer from `!a1b2c3d4` to `!e5f60718`, prepare the receiver before starting the sender.

| Action | Destination | Payload on the command port |
| --- | --- | --- |
| Prepare receiver | `!e5f60718` | `RECV:/received.bin` |
| Start sender after the receiver replies OK | `!a1b2c3d4` | `SEND:!e5f60718:/test.bin` |
| Query one node | Either endpoint | `STATUS` |
| Stop an active transfer | Each active endpoint | `ABORT` |

A node ID contains up to eight hexadecimal digits with an optional leading `!`. Zero and broadcast IDs are invalid. Use absolute file paths without empty segments, `.` or `..` components.

The module replies on the command port. A reply such as
`State: 3 bytes: 600 / 600 file: /survey.csv` reports one node's state.
The state codes are 0 idle, 1 receiving, 2 sending, 3 complete and 4 error.
The result remains available until another transfer or ABORT.

## Troubleshooting

- **No serial port appears.** Connect the USB controller, close any serial monitor and refresh the port list. Install `meshtastic` in the Python environment used to launch Courier.
- **The receiver never replies.** Check the destination ID, the firmware integration and the command port. Both remote nodes must run the module.
- **The sender stalls.** Verify that the adapter forwards data-port packets to both endpoints. Check hop limits and the packet size configured with `setMaxPacketSize()`.
- **A transfer times out.** Use `setTimeout()` for higher latency links. Pass `&Serial` to `begin()` for logs and adjust `setProgressUpdateInterval()` as needed.
- **A file cannot be opened.** Verify that SPIFFS, LittleFS or the SD card is mounted, that the sender's file exists and that the receiver has space for the copy.

## Quick build and verification

```bash
bash tests/native/run.sh
python3 tests/test_console.py
pio run -e esp32dev
```

The native tests cover packet loss, fragmented frames, restarts, command replies and file integrity. PlatformIO builds the standalone ESP32 stub environment. To build the example separately, open `examples/Basic_Transfer/Basic_Transfer.ino` in the Arduino IDE and initialize the Meshtastic adapter for the board.

For optional serial experiments, [serial_proxy.py](tools/serial_proxy.py) creates a pseudo-terminal using `pyserial`, and [auto_xmodem_test.py](tools/auto_xmodem_test.py) checks the `sz --xmodem` path with `lrzsz`. Verify actual mesh transfers on your radios before field use.
