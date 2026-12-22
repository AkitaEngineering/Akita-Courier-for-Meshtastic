#include <cstdint>
#include <iostream>
#include <string>
#include <type_traits>
#include <vector>

#include "AkitaCourier.h"
#include "AkitaMeshZmodem.h"
#include "AkitaMeshZmodemConfig.h"

static_assert(std::is_same<AkitaMeshZmodem, AkitaCourier>::value, "Existing sketches must use the same transport");

namespace {

unsigned long fakeMillis = 0;
FS SPIFFS;

void advanceMillis(unsigned long delta)
{
    fakeMillis += delta;
}

MeshPacket makeIncomingPacket(NodeNum from, uint16_t sequence, const std::vector<uint8_t>& zmodemBytes)
{
    std::vector<uint8_t> wrapped;
    wrapped.reserve(zmodemBytes.size() + 3);
    wrapped.push_back(AKZ_PACKET_IDENTIFIER);
    wrapped.push_back(static_cast<uint8_t>((sequence >> 8) & 0xFF));
    wrapped.push_back(static_cast<uint8_t>(sequence & 0xFF));
    wrapped.insert(wrapped.end(), zmodemBytes.begin(), zmodemBytes.end());

    MeshPacket packet;
    packet.from = from;
    packet.set_payload(wrapped.data(), wrapped.size());
    packet.set_portnum(AKZ_ZMODEM_DATA_PORTNUM);
    packet.set_datatype(MeshPacket_DataType_OPAQUE);
    return packet;
}

bool expect(bool condition, const std::string& message)
{
    if (!condition) {
        std::cerr << "FAIL: " << message << std::endl;
        return false;
    }
    return true;
}

bool testReceiverLearnsSenderAndFlushesBufferedZrinit()
{
    fakeMillis = 0;
    SPIFFS = FS();
    Meshtastic mesh;
    mesh.hopLimit = 5;

    AkitaCourier transfer;
    transfer.begin(mesh, SPIFFS, nullptr);
    if (!expect(transfer.startReceive("/rx.bin"), "receiver should start")) {
        return false;
    }

    if (!expect(mesh.sentPackets.empty(), "receiver should not emit a mesh packet before it learns the sender")) {
        return false;
    }

    MeshPacket invalid = makeIncomingPacket(0xBB, 0, {0x11});
    invalid.decoded.payload.storage[0] = 0;
    transfer.processDataPacket(invalid);
    invalid = makeIncomingPacket(0, 0, {0x11});
    transfer.processDataPacket(invalid);
    invalid = makeIncomingPacket(0xBB, 0, {});
    transfer.processDataPacket(invalid);
    if (!expect(mesh.sentPackets.empty(), "malformed packets must not claim the receiver")) return false;

    MeshPacket probe = makeIncomingPacket(0x10203040u, 0, {0x00, 0x01, 0x02});
    transfer.processDataPacket(probe);

    if (!expect(mesh.sentPackets.size() == 1, "receiver should flush the buffered ZRINIT once the sender is known")) {
        return false;
    }

    const MeshPacket& reply = mesh.sentPackets.back();
    return expect(reply.to == 0x10203040u, "receiver reply should target the sender node") &&
           expect(reply.decoded.portnum == AKZ_ZMODEM_DATA_PORTNUM, "receiver reply should stay on the ZMODEM data port") &&
           expect(reply.decoded.datatype == MeshPacket_DataType_OPAQUE, "receiver reply should be marked as opaque binary") &&
           expect(reply.hopLimit == mesh.getHopLimit(), "receiver reply should inherit the Meshtastic hop limit") &&
           expect(reply.decoded.payload.length() <= AKZ_DEFAULT_MAX_PACKET_SIZE, "receiver reply should respect the Meshtastic payload limit");
}

bool testSenderUsesOpaqueMeshtasticPackets()
{
    fakeMillis = 0;
    SPIFFS = FS();
    std::vector<uint8_t> fileData(64, 0x5A);
    SPIFFS.setFileData("/tx.bin", fileData);

    Meshtastic mesh;
    mesh.hopLimit = 7;

    AkitaCourier transfer;
    transfer.begin(mesh, SPIFFS, nullptr);
    if (!expect(transfer.startSend("/tx.bin", 0x42u), "sender should start")) {
        return false;
    }

    advanceMillis(1001);
    transfer.loop();
    if (!expect(mesh.sentPackets.size() == 1, "sender should emit ZRQINIT on the first loop")) {
        return false;
    }

    const MeshPacket& packet = mesh.sentPackets.back();
    return expect(packet.to == 0x42u, "sender should target the requested destination") &&
           expect(packet.decoded.portnum == AKZ_ZMODEM_DATA_PORTNUM, "sender should use the ZMODEM data port") &&
           expect(packet.decoded.datatype == MeshPacket_DataType_OPAQUE, "sender should mark ZMODEM packets as opaque") &&
           expect(!packet.wantAck, "sender should leave mesh link ACKs disabled by default") &&
           expect(packet.hopLimit == mesh.getHopLimit(), "sender should inherit the Meshtastic hop limit") &&
           expect(packet.decoded.payload.length() <= AKZ_DEFAULT_MAX_PACKET_SIZE, "sender should stay within the Meshtastic payload budget");
}

bool testDefaultPacketBudgetMatchesMeshtasticPayload()
{
    return expect(AKZ_DEFAULT_MAX_PACKET_SIZE == AKZ_MESHTASTIC_MAX_PAYLOAD_LEN,
                  "default packet budget should match the Meshtastic decoded payload limit");
}

void forwardPackets(Meshtastic& fromMesh, AkitaCourier& toTransfer, int dropSequence = -1)
{
    for (MeshPacket packet : fromMesh.sentPackets) {
        if (dropSequence >= 0 && packet.decoded.payload.length() >= 3) {
            const uint8_t* payload = packet.decoded.payload.getBuffer();
            const uint16_t sequence = static_cast<uint16_t>((payload[1] << 8) | payload[2]);
            if (sequence == static_cast<uint16_t>(dropSequence)) {
                continue;
            }
        }
        toTransfer.processDataPacket(packet);
    }
    fromMesh.clearSentPackets();
}

bool pumpUntilComplete(AkitaCourier& sender, Meshtastic& senderMesh,
                       AkitaCourier& receiver, Meshtastic& receiverMesh,
                       int dropSequence = -1, int dropReply = -1)
{
    int complete = 0;
    for (int i = 0; i < 2000 && complete != 3; ++i) {
        advanceMillis(25);
        const auto senderState = sender.loop();
        const auto receiverState = receiver.loop();
        forwardPackets(senderMesh, receiver, dropSequence);
        forwardPackets(receiverMesh, sender, dropReply);
        if (senderState == AkitaCourier::TransferState::ERROR ||
            receiverState == AkitaCourier::TransferState::ERROR) {
            return false;
        }
        if (senderState == AkitaCourier::TransferState::COMPLETE) complete |= 1;
        if (receiverState == AkitaCourier::TransferState::COMPLETE) complete |= 2;
    }
    return complete == 3;
}

bool testMeshTransferAndRestart()
{
    fakeMillis = 0;
    FS senderFs;
    FS receiverFs;
    std::vector<uint8_t> payload(400);
    for (std::size_t i = 0; i < payload.size(); ++i) {
        payload[i] = static_cast<uint8_t>(i * 9 + 1);
    }
    senderFs.setFileData("/tx.bin", payload);

    Meshtastic senderMesh;
    Meshtastic receiverMesh;
    senderMesh.nodeNum = 0xA1;
    receiverMesh.nodeNum = 0xB2;

    AkitaCourier sender;
    AkitaCourier receiver;
    sender.begin(senderMesh, senderFs, nullptr);
    receiver.begin(receiverMesh, receiverFs, nullptr);

    if (!expect(receiver.startReceive("/rx.bin"), "receiver should start") ||
        !expect(sender.startSend("/tx.bin", receiverMesh.nodeNum), "sender should start")) {
        return false;
    }
    if (!expect(receiver.getCurrentState() == AkitaCourier::TransferState::RECEIVING,
                "startReceive should report RECEIVING")) {
        return false;
    }

    advanceMillis(50);
    receiver.loop();
    if (!expect(receiver.getCurrentState() == AkitaCourier::TransferState::RECEIVING,
                "receiver must not flip to SENDING after loop()")) {
        return false;
    }

    if (!expect(pumpUntilComplete(sender, senderMesh, receiver, receiverMesh),
                "mesh transfer should complete")) {
        return false;
    }
    if (!expect(receiverFs.getFileData("/rx.bin") == payload, "received mesh file should match")) {
        return false;
    }

    if (!expect(receiver.startReceive("/rx2.bin"), "receiver should restart after COMPLETE") ||
        !expect(sender.startSend("/tx.bin", receiverMesh.nodeNum), "sender should restart after COMPLETE")) {
        return false;
    }
    if (!expect(pumpUntilComplete(sender, senderMesh, receiver, receiverMesh),
                "second mesh transfer should complete")) {
        return false;
    }
    return expect(receiverFs.getFileData("/rx2.bin") == payload, "second received file should match");
}

bool testPacketLoss(int drop, int dropReply, const std::vector<uint8_t>& payload, size_t budget = AKZ_DEFAULT_MAX_PACKET_SIZE)
{
    fakeMillis = 0;
    FS senderFs;
    FS receiverFs;
    senderFs.setFileData("/gap.bin", payload);

    Meshtastic senderMesh;
    Meshtastic receiverMesh;
    senderMesh.nodeNum = 0x11;
    receiverMesh.nodeNum = 0x22;

    AkitaCourier sender;
    AkitaCourier receiver;
    sender.begin(senderMesh, senderFs, nullptr);
    receiver.begin(receiverMesh, receiverFs, nullptr);

    sender.setMaxPacketSize(budget);
    receiver.setMaxPacketSize(budget);
    if (!expect(receiver.startReceive("/gap-rx.bin"), "gap receiver should start") ||
        !expect(sender.startSend("/gap.bin", receiverMesh.nodeNum), "gap sender should start")) {
        return false;
    }
    if (!expect(pumpUntilComplete(sender, senderMesh, receiver, receiverMesh, drop, dropReply),
                "transfer should recover after a lost packet")) {
        return false;
    }
    return expect(receiverFs.getFileData("/gap-rx.bin") == payload, "file should survive a dropped mesh packet");
}

bool testPathAndDestinationValidation()
{
    fakeMillis = 0;
    FS fs;
    std::vector<uint8_t> payload = {1, 2, 3};
    fs.setFileData("/ok.bin", payload);
    Meshtastic mesh;
    AkitaCourier transfer;
    transfer.begin(mesh, fs, nullptr);

    return expect(!transfer.startSend("ok.bin", 0x42u), "relative send path should be rejected") &&
           expect(!transfer.startSend("/../ok.bin", 0x42u), "parent-directory send path should be rejected") &&
           expect(!transfer.startSend("/ok.bin", 0), "node 0 should be rejected") &&
           expect(!transfer.startSend("/ok.bin", 0xFFFFFFFFu), "broadcast destination should be rejected") &&
           expect(!transfer.startReceive("rx.bin"), "relative receive path should be rejected") &&
           expect(!transfer.startReceive("/../rx.bin"), "parent-directory receive path should be rejected") &&
           expect(transfer.startReceive("/rx.bin"), "absolute receive path should be accepted") &&
           expect(!transfer.startReceive("/rx2.bin"), "second receive while busy should be rejected") &&
           expect(transfer.isBusy(), "active receive should report busy");
}

} // namespace

unsigned long millis()
{
    return fakeMillis;
}

int main()
{
    const bool receiverOk = testReceiverLearnsSenderAndFlushesBufferedZrinit();
    const bool senderOk = testSenderUsesOpaqueMeshtasticPackets();
    const bool budgetOk = testDefaultPacketBudgetMatchesMeshtasticPayload();
    const bool meshOk = testMeshTransferAndRestart();
    bool gapOk = true;
    // Drop each packet in turn, including the last data fragment and final confirmation.
    for (int direction = 0; direction < 2; ++direction) {
        for (int n = 0; n < 11; ++n) {
            if (!testPacketLoss(direction ? -1 : n, direction ? n : -1, std::vector<uint8_t>(580, 0x3C))) {
                std::cerr << "Loss at sequence " << n << " direction " << direction << std::endl;
                gapOk = false;
            }
        }
    }
    gapOk &= testPacketLoss(-1, -1, std::vector<uint8_t>(512, ZDLE));
    std::vector<uint8_t> fragmented(800);
    for (size_t i = 0; i < fragmented.size(); ++i) fragmented[i] = static_cast<uint8_t>(i);
    gapOk &= testPacketLoss(16, -1, fragmented, 24);
    const bool validationOk = testPathAndDestinationValidation();

    if (!receiverOk || !senderOk || !budgetOk || !meshOk || !gapOk || !validationOk) {
        return 1;
    }

    std::cout << "All Akita Courier transport regression tests passed." << std::endl;
    return 0;
}
