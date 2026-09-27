package com.hhnatsiuk.service.connection;

import com.hhnatsiuk.config.AppConfig;
import com.hhnatsiuk.container.MainContainer;
import com.hhnatsiuk.events.core.EventBus;
import com.hhnatsiuk.events.reconnect.ReconnectedEvent;
import com.hhnatsiuk.model.ConnectionObject;
import com.hhnatsiuk.model.ConnectionSettings;
import com.hhnatsiuk.model.UserStateStore;
import com.hhnatsiuk.utils.MessageBuilder;
import com.hhnatsiuk.utils.ServerListener;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.*;
import java.net.InetSocketAddress;
import java.net.Socket;

/**
 * Background service responsible for automatic client reconnection.
 * Attempts to restore the previous session within a limited time window.
 */
public final class ReconnectService implements Runnable {

    private static final Logger log = LoggerFactory.getLogger(ReconnectService.class);

    /**
     * Delay between reconnect attempts.
     */
    private static final int RETRY_INTERVAL_MS = 5_000;

    /**
     * Maximum total time for automatic reconnect attempts.
     */
    private static final int TIMEOUT_MS = 45_000;

    /**
     * TCP connection timeout.
     */
    private static final int CONNECT_TIMEOUT_MS = 5_000;

    /**
     * Read timeout after successful connection.
     */
    private static final int READ_TIMEOUT_MS = 3_000;

    /**
     * Controls the reconnect loop execution.
     */
    private volatile boolean running = true;

    /**
     * Main reconnect loop.
     */
    @Override
    public void run() {
        log.warn("ReconnectService started - attempting to restore connection...");

        long start = System.currentTimeMillis();

        while (running && System.currentTimeMillis() - start < TIMEOUT_MS) {

            try {
                Thread.sleep(RETRY_INTERVAL_MS);
            } catch (InterruptedException e) {
                log.info("ReconnectService interrupted.");
                return;
            }

            if (attemptReconnect()) {
                log.info("Reconnect success - session restored.");
                EventBus.postRaw(new ReconnectedEvent());
                return;
            }

            log.warn("Reconnect attempt failed - retrying...");
        }

        MainContainer.clearConnection();
        log.error("ReconnectService timed out - switching to manual reconnection.");
    }

    /**
     * Attempts to establish a new connection and restore the session.
     *
     * @return true if reconnect was successful
     */
    private boolean attemptReconnect() {
        Socket socket = null;

        try {
            ConnectionSettings settings = MainContainer.getConnectionSettings();

            String host;
            int port;

            if (settings != null) {
                host = settings.host();
                port = settings.port();
            } else {
                host = AppConfig.get("server.hostname", "localhost").trim();
                port = AppConfig.getInt("server.port", 5000);
            }

            log.warn("Reconnect: attempting connect to {}:{}", host, port);

            socket = new Socket();
            socket.connect(
                    new InetSocketAddress(host, port),
                    CONNECT_TIMEOUT_MS
            );

            socket.setSoTimeout(READ_TIMEOUT_MS);

            PrintWriter writer = new PrintWriter(
                    new OutputStreamWriter(socket.getOutputStream()),
                    true
            );
            BufferedReader reader = new BufferedReader(
                    new InputStreamReader(socket.getInputStream())
            );

            String login = UserStateStore.getLogin();
            String password = UserStateStore.getPassword();

            if (login == null || password == null) {
                log.error("Cannot reconnect - credentials missing.");
                socket.close();
                return false;
            }

            String loginMsg = MessageBuilder.buildLogin(
                    new com.hhnatsiuk.model.User(login, password, "")
            );

            writer.print(loginMsg);
            writer.flush();

            log.info("Reconnect: LOGIN sent");

            String resp = reader.readLine();
            log.info("Reconnect: server reply: {}", resp);

            if (resp == null) {
                socket.close();
                return false;
            }

            if (!resp.contains("LOGIN_RECONNECT_OK")
                    && !resp.contains("LOGIN_OK")) {

                log.warn("Reconnect rejected by server: {}", resp);
                socket.close();
                return false;
            }

            ConnectionObject conn = new ConnectionObject(socket, writer, reader);
            MainContainer.setConnectionObject(conn);
            MainContainer.setConnected(true);

            Thread listenerThread = new Thread(
                    new ServerListener(conn),
                    "ServerListener"
            );
            listenerThread.setDaemon(true);
            listenerThread.start();

            MainContainer.startPingService();

            return true;

        } catch (Exception e) {
            log.warn("Reconnect exception: {}", e.getMessage());

            try {
                if (socket != null) socket.close();
            } catch (IOException ignored) {}

            return false;
        }
    }

    /**
     * Stops the reconnect service.
     */
    public void stop() {
        running = false;
    }
}
