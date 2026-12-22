# Changelog

All notable changes to this project are documented here.

## [Unreleased]

- Add a local transfer console with USB radio control, simulated nodes, byte verification, progress, cancellation and activity export.
- Recover from missing mesh fragments and lost final acknowledgements. Check offsets, file length and writes before confirming a transfer.
- Retain module results for STATUS, ignore broadcast commands and prevent replies from triggering command loops.
- Repair the standalone PlatformIO configuration, basic sketch and native mesh stub. Add module and console tests.

## [1.1.1]
- Allow a new SEND/RECV after COMPLETE or ERROR instead of leaving the node stuck.
- Keep receivers in RECEIVING instead of reporting them as SENDING.
- Accept later mesh sequence numbers after a lost packet so LoRa drops do not stall the stream.
- Ignore duplicate ZDATA and honor ZDATA offsets so retransmits cannot append twice.
- Validate ZFILE subpacket CRCs and escape data-subpacket CRC bytes.
- Restrict receiver ZRINIT keepalives to session start so they cannot skip ZEOF confirmation.
- Add `reset()`, `isBusy()`, and ABORT/STATUS command handling.
- Reject unsafe filesystem paths and broadcast destinations.
- Add native engine and mesh-loopback regression coverage, including restart and packet-loss recovery.

## [1.1.0]
- Initial public release.
