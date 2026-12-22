#include <cassert>
#include <iostream>
#include "modules/ZmodemModule.h"

class NullLog : public Stream {
public:
    int available() override { return 0; }
    int read() override { return -1; }
    int peek() override { return -1; }
    size_t write(uint8_t) override { return 1; }
};

static NullLog logger;
static unsigned long ticks;
unsigned long millis() { return ticks; }
FS SPIFFS;
FS& Filesystem = SPIFFS;
Stream& Log = logger;

static std::string command(ZmodemModule& module, Meshtastic& mesh, const std::string& text)
{
    MeshPacket packet;
    packet.set_from(0x1234);
    packet.set_to(mesh.nodeNum);
    packet.set_portnum(AKZ_ZMODEM_COMMAND_PORTNUM);
    packet.set_datatype(MeshPacket_DataType_OPAQUE);
    packet.set_payload(reinterpret_cast<const uint8_t*>(text.data()), text.size());
    if (!module.handleReceived(packet)) return {};
    assert(!mesh.sentPackets.empty());
    auto reply = mesh.sentPackets.back();
    mesh.sentPackets.pop_back();
    assert(reply.to == 0x1234 && reply.from == mesh.nodeNum);
    assert(reply.decoded.portnum == AKZ_ZMODEM_COMMAND_PORTNUM);
    auto& bytes = reply.decoded.payload.storage;
    return std::string(bytes.begin(), bytes.end());
}

static void deliver(Meshtastic& from, ZmodemModule& to)
{
    for (auto& packet : from.sentPackets) to.handleReceived(packet);
    from.clearSentPackets();
}

int main()
{
    Meshtastic source, target;
    source.nodeNum = 0xaa;
    target.nodeNum = 0xbb;
    ZmodemModule sender(source), receiver(target);
    sender.setup();
    receiver.setup();
    const std::vector<uint8_t> data(600, 0x18);
    SPIFFS.setFileData("/survey.csv", data);
    MeshPacket broadcast;
    broadcast.set_from(0x1234);
    broadcast.set_portnum(AKZ_ZMODEM_COMMAND_PORTNUM);
    broadcast.set_payload(reinterpret_cast<const uint8_t*>("RECV:/survey.csv"), 16);
    assert(!sender.handleReceived(broadcast));
    assert(SPIFFS.getFileData("/survey.csv") == data);
    assert(command(sender, source, "SEND:-2:/survey.csv").find("Error:") == 0);
    assert(command(receiver, target, "RECV:/received.csv").find("OK: Starting RECV") == 0);
    assert(command(receiver, target, "ABORTED").find("Unknown command:") == 0);
    assert(command(receiver, target, std::string("ABORT\0extra", 11)).empty());
    assert(command(receiver, target, "STATUS") == "State: 1 bytes: 0 / 0 file: /received.csv");
    assert(command(sender, source, "SEND:!000000bb:/survey.csv").find("OK: Starting SEND") == 0);
    for (int i = 0; i < 1000; ++i) {
        ticks += 25;
        sender.loop();
        receiver.loop();
        deliver(source, receiver);
        deliver(target, sender);
    }
    assert(SPIFFS.getFileData("/received.csv") == data);
    const auto result = command(receiver, target, "STATUS");
    assert(result == "State: 3 bytes: 600 / 600 file: /received.csv");
    assert(command(sender, source, "STATUS") == "State: 3 bytes: 600 / 600 file: /survey.csv");
    assert(command(sender, source, result).empty()); // Replies must not start a loop.
    assert(command(receiver, target, "RECV:/again.csv").find("OK:") == 0);
    ticks += AKZ_DEFAULT_ZMODEM_TIMEOUT + 1;
    receiver.loop();
    assert(command(receiver, target, "STATUS") == "State: 4 bytes: 0 / 0 file: /again.csv");
    assert(command(receiver, target, "RECV:/retry.csv").find("OK:") == 0);
    assert(command(receiver, target, "ABORT") == "OK: Transfer aborted");
    assert(command(receiver, target, "STATUS") == "State: 0 bytes: 0 / 0 file: ");
    std::cout << "All ZmodemModule command tests passed." << std::endl;
}
