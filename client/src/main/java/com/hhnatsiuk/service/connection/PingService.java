package com.hhnatsiuk.service.connection;

import com.hhnatsiuk.container.MainContainer;
import com.hhnatsiuk.model.ConnectionObject;
import com.hhnatsiuk.utils.MessageBuilder;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.PrintWriter;

/**
 * Periodic heartbeat service for maintaining server connection.
 * Sends regular PING messages while the client is connected.
 */
public class PingService implements Runnable {

    private static final Logger log = LoggerFactory.getLogger(PingService.class);

    /**
     * Interval between PING messages.
     */
    private static final long PING_INTERVAL_MS = 25_000;

    /**
     * Controls the ping loop execution.
     */
    private volatile boolean running = true;

    /**
     * Main ping loop sending periodic heartbeat messages.
     */
    @Override
    public void run() {
        log.info("PingService started.");

        while (running) {
            try {
                Thread.sleep(PING_INTERVAL_MS);
            } catch (InterruptedException e) {
                log.info("PingService interrupted.");
                break;
            }

            if (!MainContainer.isConnected()) {
                log.warn("PingService stopped — no connection.");
                break;
            }

            ConnectionObject conn = MainContainer.getConnectionObject();
            if (conn == null || conn.getWriter() == null) {
                log.warn("PingService stopped — writer missing.");
                break;
            }

            try {
                PrintWriter w = conn.getWriter();
                String pingMsg = MessageBuilder.buildPing();
                w.print(pingMsg);
                w.flush();

                log.info("PING sent.");
            } catch (Exception ex) {
                log.error("Failed to send PING: {}", ex.getMessage());
                break;
            }
        }

        log.info("PingService terminated.");
    }

    /**
     * Stops the ping service execution.
     */
    public void stop() {
        running = false;
    }
}
