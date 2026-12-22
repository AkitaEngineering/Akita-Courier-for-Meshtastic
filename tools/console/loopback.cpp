// Two in-memory mesh nodes for the local console. No host files or radio access.
#include <iostream>
#include <iterator>
#include <vector>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

#include "AkitaMeshZmodem.h"

static unsigned long ticks = 0;
unsigned long millis() { return ticks; }

static void deliver(Meshtastic& mesh, AkitaMeshZmodem& peer) {
    for (auto& packet : mesh.sentPackets) peer.processDataPacket(packet);
    mesh.clearSentPackets();
}

int main(int argc, char** argv) {
    if (argc != 5) return 1;
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    Meshtastic source, target;
    source.nodeNum = std::stoul(argv[1]);
    target.nodeNum = std::stoul(argv[2]);
    FS sourceFs, targetFs;
    std::vector<uint8_t> input(std::istreambuf_iterator<char>(std::cin), {});
    sourceFs.setFileData(argv[3], input);
    AkitaMeshZmodem sender, receiver;
    sender.begin(source, sourceFs);
    receiver.begin(target, targetFs);
    if (!receiver.startReceive(argv[4]) || !sender.startSend(argv[3], target.nodeNum)) return 1;

    using State = AkitaMeshZmodem::TransferState;
    size_t received = 0;
    // Advance a virtual clock, reporting only the bytes the receiver has written.
    for (size_t step = 0; step < 4000 + input.size(); ++step) {
        ticks += 25;
        const auto tx = sender.loop();
        const auto rx = receiver.loop();
        deliver(source, receiver);
        deliver(target, sender);
        if (tx == State::ERROR || rx == State::ERROR) return 1;
        if (received != receiver.getBytesTransferred()) {
            received = receiver.getBytesTransferred();
            std::cout << received << std::endl;
        }
        if (tx == State::COMPLETE && rx == State::COMPLETE) {
            const auto output = targetFs.getFileData(argv[4]);
            if (output != input) return 1;
            std::cout << "OK\n";
            std::cout.write(reinterpret_cast<const char*>(output.data()), output.size());
            return 0;
        }
    }
    return 1;
}
