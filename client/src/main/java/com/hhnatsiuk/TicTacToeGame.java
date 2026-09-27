package com.hhnatsiuk;

import com.hhnatsiuk.config.AppConfig;
import com.hhnatsiuk.container.MainContainer;
import com.hhnatsiuk.utils.MessageRouter;
import com.hhnatsiuk.model.ConnectionObject;
import com.hhnatsiuk.model.ConnectionSettings;
import com.hhnatsiuk.utils.ServerListener;
import com.hhnatsiuk.view.MainWindow;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import javax.swing.*;
import java.io.*;
import java.net.Socket;
import java.nio.charset.StandardCharsets;

/**
 * Entry point of the TicTacToe client.
 * Initializes configuration, network connection and GUI.
 */
public final class TicTacToeGame {

    private static final Logger log = LoggerFactory.getLogger(TicTacToeGame.class);

    /**
     * Starts the client application.
     * Resolves server address, establishes connection and launches UI.
     *
     * @param args optional command-line arguments: host and port
     */
    public static void main(String[] args) {
        log.info("TicTacToe Client starting");

        String host;
        int port;

        if (args.length >= 2) {
            host = args[0].trim();
            try {
                port = Integer.parseInt(args[1]);
            } catch (NumberFormatException e) {
                log.error("Invalid port argument: {}", args[1]);
                return;
            }
        } else {
            host = AppConfig.get("server.hostname", "localhost").trim();
            port = AppConfig.getInt("server.port", 5000);
        }

        if (host.isEmpty() || port <= 0 || port > 65535) {
            log.error("Invalid server configuration: {}:{}", host, port);
            return;
        }
        MainContainer.setConnectionSettings(new ConnectionSettings(host, port));
        log.info("Try to connect to server: {}:{}", host, port);
        try {
            Socket socket = new Socket(host, port);
            socket.setSoTimeout(15_000);
            log.info("Connected to server {}:{}", host, port);

            PrintWriter writer = new PrintWriter(
                    new OutputStreamWriter(socket.getOutputStream(), StandardCharsets.UTF_8),
                    true
            );
            BufferedReader reader = new BufferedReader(
                    new InputStreamReader(socket.getInputStream(), StandardCharsets.UTF_8)
            );

            ConnectionObject connection = new ConnectionObject(socket, writer, reader);
            MainContainer.setConnectionObject(connection);
            MainContainer.setConnected(true);
            log.info("Connection stored in MainContainer. Ready for communication.");

            MessageRouter.init();
            Thread listenerThread = new Thread(new ServerListener(connection));
            listenerThread.setDaemon(true);
            listenerThread.start();
            MainContainer.startPingService();

            SwingUtilities.invokeLater(() -> new MainWindow().setVisible(true));

        } catch (IOException e) {
            log.error("Failed to connect to {}:{} -> {}", host, port, e.getMessage());
            MainContainer.setConnected(false);
        }
    }
}
