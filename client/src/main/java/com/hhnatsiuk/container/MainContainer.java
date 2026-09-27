package com.hhnatsiuk.container;

import com.hhnatsiuk.model.ConnectionObject;
import com.hhnatsiuk.model.ConnectionSettings;
import com.hhnatsiuk.service.connection.PingService;
import lombok.Getter;
import lombok.Setter;

/**
 * Global container for shared client state.
 * Stores connection-related objects and runtime flags.
 */
public final class MainContainer {

    /**
     * Indicates whether the client is currently connected to the server.
     */
    @Getter
    @Setter
    private static volatile boolean connected = false;

    /**
     * Active TCP connection wrapper used by the client.
     */
    @Getter
    @Setter
    private static volatile ConnectionObject connectionObject;

    /**
     * Client-side ping service instance.
     */
    @Getter
    @Setter
    private static volatile PingService pingService;

    /**
     * Thread running the ping service.
     */
    @Getter
    @Setter
    private static volatile Thread pingThread;

    /**
     * Connection configuration (host + port).
     * Must not be cleared on disconnect.
     */
    @Setter
    @Getter
    private static volatile ConnectionSettings connectionSettings;

    /**
     * Checks whether a connection object is present.
     *
     * @return true if connection exists
     */
    public static boolean hasConnection() {
        return connectionObject != null;
    }

    /**
     * Closes and clears the current connection.
     */
    public static synchronized void clearConnection() {
        if (connectionObject != null) {
            connectionObject.close();
        }
        connectionObject = null;
    }

    /**
     * Starts the ping service thread.
     * Stops any previously running ping service.
     */
    public static synchronized void startPingService() {
        stopPingService();

        PingService service = new PingService();
        Thread t = new Thread(service, "PingServiceThread");
        t.setDaemon(true);

        pingService = service;
        pingThread = t;

        t.start();
    }

    /**
     * Stops the ping service and its thread.
     */
    public static synchronized void stopPingService() {
        if (pingService != null) {
            pingService.stop();
            pingService = null;
        }

        if (pingThread != null) {
            pingThread.interrupt();
            pingThread = null;
        }
    }
}
