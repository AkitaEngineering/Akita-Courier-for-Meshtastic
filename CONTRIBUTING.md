# Contributing to Akita Courier for Meshtastic

Use a feature branch and follow the surrounding code style. Include a short description of the change and the steps you used to test it.

## Before submitting a change

1. Run `bash tests/native/run.sh` and `python3 tests/test_console.py`.
2. Run `pio run -e esp32dev` for the standalone compile check. For firmware changes, also build for the target board.
3. For interface changes, try the [sample transfer](USAGE.md#try-a-file-without-radios) at desktop and mobile widths. Refresh the relevant screenshots in `docs/` using virtual nodes so they contain no private device details.
4. Add an entry to [the changelog](CHANGELOG.md).

## Report a problem

[Open an issue](https://github.com/AkitaEngineering/Akita-Courier-for-Meshtastic/issues) with the steps to reproduce the problem, the expected outcome and what happened. Mention whether you used simulation or live radios. Include the device type, firmware revision and relevant logs where applicable. Remove private paths, node identifiers and sensitive data before sharing logs.
