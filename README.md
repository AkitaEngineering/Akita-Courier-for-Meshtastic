# Akita Courier for Meshtastic

Send a file from one Meshtastic node to another over LoRa. Choose the sender and receiver in a local browser console, follow the transfer, and check how many bytes arrived. You can try the same C++ transfer engine with virtual nodes before connecting a radio.

[User guide](USAGE.md) · [Firmware integration](USAGE.md#firmware-integration) · [Use cases](USE_CASES.md) · [Changelog](CHANGELOG.md) · [GPLv3](LICENSE_NOTICE.md)

![Akita Courier for Meshtastic console ready to transfer survey.csv from Pine Ridge to Valley Base in simulation mode](docs/transfer-console.png)

## Try a transfer

You need Python 3.9 or newer and a C++17 compiler. If you already have the project open, run just the last command.

```bash
git clone https://github.com/AkitaEngineering/Akita-Courier-for-Meshtastic.git
cd Akita-Courier-for-Meshtastic
python3 tools/console
```

The console opens at [127.0.0.1:8765](http://127.0.0.1:8765) in **Simulation** mode. Choose **Start transfer** to send the sample survey. The first transfer builds the simulator with `g++` or the compiler set in `CXX`. Once Courier verifies the copy byte for byte, choose **Download received.csv** to inspect it.

| Transfer in progress | Verified download |
| --- | --- |
| [![The receiver has written 49 percent of the simulated transfer](docs/transfer-active.png)](docs/transfer-active.png) | [![The completed simulation shows the download button and verification log](docs/transfer-complete.png)](docs/transfer-complete.png) |

## Use real radios

Connect one USB controller radio to the computer. The **two remote nodes** need compatible firmware with Courier's `ZmodemModule` and mounted filesystems. The source file must already be on the sending node.

1. Install the optional radio client with `python3 -m pip install meshtastic` in the console's Python environment.
2. Select **Connect radio** and choose the controller's serial port.
3. Pick the two remote nodes. Enter a source path on the sender and an unused path on the receiver.
4. Review the paths and start the transfer. Courier prepares the receiver first, then starts the sender and checks both nodes' final byte counts.

> **Choose the destination carefully.** The receiver opens the file for writing as soon as it accepts `RECV`. An existing file at that path will be overwritten, even if the transfer later fails.

See [radio setup](USAGE.md#run-a-transfer-over-usb-and-lora) for the command port, connection recovery and node controls. The [mobile layout](docs/transfer-mobile.png) uses the same controls in a narrow browser window.

## What runs where

| Component | Purpose |
| --- | --- |
| [Transfer console](tools/console) | Hosts the browser interface on the local computer, connects to the controller over USB and runs the simulator. |
| [AkitaCourier](src/AkitaCourier.h) | Provides the Arduino library for sending and receiving files on an ESP32. Uses the Arduino `FS` API with SPIFFS, LittleFS or SD storage. |
| [ZmodemModule](src/modules/ZmodemModule.h) | Handles targeted `SEND`, `RECV`, `STATUS` and `ABORT` commands inside a compatible firmware build. |
| [ZModemEngine](src/utility/ZModemEngine.cpp) | Processes frames without blocking the main loop. Checks CRCs and file offsets and retries lost data. |

### Arduino and PlatformIO

For an existing sketch with a compatible Meshtastic adapter, add Courier to the project's `lib_deps` or install this repository's ZIP with the Arduino IDE library manager.

```ini
lib_deps =
    https://github.com/AkitaEngineering/Akita-Courier-for-Meshtastic.git
```

```cpp
#include <AkitaCourier.h>

AkitaCourier courier;
```

The [basic sketch](examples/Basic_Transfer/Basic_Transfer.ino) demonstrates packet forwarding and SPIFFS storage. See the [integration guide](USAGE.md#firmware-integration) for the firmware files, API and port settings. The original library includes remain available for existing sketches.

## Build and test

```bash
bash tests/native/run.sh
python3 tests/test_console.py
pio run -e esp32dev
```

The native tests exercise the protocol, mesh transport and command handler. The Python tests cover the console and radio commands. The default PlatformIO build uses a stub mesh adapter for compile checks. Live transfers require a firmware integration and testing on your radios.

## License

Akita Courier for Meshtastic is distributed under the [GNU General Public License v3.0](LICENSE). See the [license notice](LICENSE_NOTICE.md) and [contribution guide](CONTRIBUTING.md).

Copyright (c) 2024-2026 Akita Engineering
