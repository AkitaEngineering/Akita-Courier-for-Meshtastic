/**
 * @file ZmodemModule.h
 * @author Akita Engineering
 * @brief Akita Courier for Meshtastic firmware module.
 * @version 1.1.0
 * @date 2025-11-17 // Updated date
 *
 * @copyright Copyright (C) 2024-2026 Akita Labs Inc.
 *
 */

#pragma once // Use pragma once for header guard

#include "globals.h"   // Access to global objects like mesh, Filesystem
#include "module.h"    // Base class for Meshtastic modules
#include <AkitaCourier.h> // Include the ZModem library we created
#include "AkitaCourierConfig.h" // Include our port definitions

/**
 * @brief Connects Akita Courier to the Meshtastic firmware packet handlers.
 */
class ZmodemModule : public Module {
public:
    /**
     * @brief Constructor.
     * @param mesh Reference to the primary MeshInterface object.
     */
    ZmodemModule(MeshInterface& mesh);

    /**
     * @brief Module setup function, called once during firmware initialization.
     */
    virtual void setup() override;

    /**
     * @brief Module loop function, called repeatedly.
     */
    virtual void loop() override;

    /**
     * @brief Handles received packets intended for this module.
     * @param packet The received MeshPacket.
     * @return true if the packet was processed by this module.
     * @return false otherwise.
     */
    virtual bool handleReceived(MeshPacket& packet) override;

private:
    // MeshInterface& mesh; // Already a member of the base Module class
    AkitaCourier courier; // Instance of our ZModem library handler

    // Optional: Add methods for handling MQTT, Serial commands if needed later

    /**
     * @brief Parses incoming text commands for SEND/RECV operations.
     * @param msg The command string.
     * @param fromNodeId The Node ID of the sender.
     */
    void handleCommand(const char* msg, NodeNum fromNodeId);

    /**
     * @brief Helper to send a reply text message back to the command sender.
     * @param message The text message to send.
     * @param destinationNodeId The Node ID to send the reply to.
     */
    void sendReply(const char* message, NodeNum destinationNodeId);
};
