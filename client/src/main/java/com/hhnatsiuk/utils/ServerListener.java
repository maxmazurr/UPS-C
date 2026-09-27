package com.hhnatsiuk.utils;

import com.hhnatsiuk.container.MainContainer;
import com.hhnatsiuk.events.core.EventBus;
import com.hhnatsiuk.events.reconnect.ConnectionLostEvent;
import com.hhnatsiuk.model.ConnectionObject;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.BufferedReader;
import java.io.IOException;
import java.net.SocketTimeoutException;

/**
 * Background thread listening for incoming messages from the server.
 * Handles message reception, parsing and connection loss detection.
 */
public final class ServerListener implements Runnable {

    private static final Logger log = LoggerFactory.getLogger(ServerListener.class);

    /**
     * Maximum number of invalid messages allowed before protocol violation.
     */
    private static final int MAX_INVALID_MESSAGES = 10;

    /**
     * Maximum allowed server inactivity time.
     */
    private static final long SERVER_INACTIVITY_LIMIT_MS = 30_000;

    /**
     * Active connection used for communication with the server.
     */
    private final ConnectionObject connection;

    /**
     * Controls the listener execution loop.
     */
    private volatile boolean running = true;

    /**
     * Counter of consecutive invalid messages.
     */
    private int invalidMessageCount = 0;

    /**
     * Timestamp of the last successfully received server message.
     */
    private long lastServerActivityTs = System.currentTimeMillis();

    /**
     * Creates a new server listener for the given connection.
     *
     * @param connection active connection object
     */
    public ServerListener(ConnectionObject connection) {
        this.connection = connection;
    }

    /**
     * Event carrying a parsed server response.
     *
     * @param message parsed protocol message
     */
    public record ServerResponseEvent(MessageParser.ParsedMessage message) {}

    /**
     * Main listener loop reading and processing server messages.
     */
    @Override
    public void run() {
        log.info("ServerListener started.");

        BufferedReader reader = connection.getReader();

        while (running) {
            try {
                String line = reader.readLine();

                if (line == null) {
                    log.warn("Server closed connection (EOF).");
                    shutdownWithReconnect();
                    return;
                }

                log.debug("RAW RECEIVED: {}", line);

                try {
                    MessageParser.ParsedMessage parsed =
                            MessageParser.parse(line);

                    lastServerActivityTs = System.currentTimeMillis();
                    invalidMessageCount = 0;

                    log.info(
                            "Received message: opcode={}, len={}, payload={}",
                            parsed.opcode(),
                            parsed.length(),
                            parsed.payload()
                    );

                    EventBus.postRaw(new ServerResponseEvent(parsed));

                } catch (IllegalArgumentException ex) {
                    invalidMessageCount++;

                    log.warn(
                            "Invalid message format (count {}/{}): {}",
                            invalidMessageCount,
                            MAX_INVALID_MESSAGES,
                            ex.getMessage()
                    );

                    if (invalidMessageCount >= MAX_INVALID_MESSAGES) {
                        log.error(
                                "Protocol violation: too many invalid messages."
                        );
                        shutdownWithoutReconnect();
                        return;
                    }
                }

            } catch (SocketTimeoutException e) {
                long silenceMs = System.currentTimeMillis() - lastServerActivityTs;

                if (silenceMs < SERVER_INACTIVITY_LIMIT_MS) {
                    continue;
                }

                log.warn(
                        "Server inactivity exceeded {} ms (silence={} ms).",
                        SERVER_INACTIVITY_LIMIT_MS,
                        silenceMs
                );

                shutdownWithReconnect();
                return;

            } catch (IOException e) {
                log.error("I/O error while reading from server", e);
                shutdownWithReconnect();
                return;
            }
        }
    }

    /**
     * Handles connection loss caused by network error or server inactivity.
     * Triggers reconnect sequence.
     */
    private void shutdownWithReconnect() {
        running = false;

        MainContainer.setConnected(false);
        MainContainer.clearConnection();
        MainContainer.stopPingService();

        log.info("ServerListener stopped. Reconnect allowed.");

        EventBus.postRaw(new ConnectionLostEvent());
    }

    /**
     * Handles connection termination caused by protocol violation.
     * Reconnect is not allowed.
     */
    private void shutdownWithoutReconnect() {
        running = false;

        MainContainer.setConnected(false);
        MainContainer.clearConnection();
        MainContainer.stopPingService();

        log.info("ServerListener stopped due to protocol violation.");
    }
}
