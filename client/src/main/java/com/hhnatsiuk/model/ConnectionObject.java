package com.hhnatsiuk.model;

import lombok.AllArgsConstructor;
import lombok.Getter;
import lombok.Setter;

import java.io.BufferedReader;
import java.io.PrintWriter;
import java.net.Socket;

/**
 * Wrapper for an active TCP connection to the game server.
 * Provides access to socket and I/O streams.
 */
@Getter
@Setter
@AllArgsConstructor
public class ConnectionObject {

    /**
     * TCP socket connected to the server.
     */
    private Socket socket;

    /**
     * Output stream used to send messages to the server.
     */
    private PrintWriter writer;

    /**
     * Input stream used to receive messages from the server.
     */
    private BufferedReader reader;

    /**
     * Closes all connection resources.
     */
    public void close() {
        try {
            if (writer != null) writer.close();
        } catch (Exception ignored) {}

        try {
            if (reader != null) reader.close();
        } catch (Exception ignored) {}

        try {
            if (socket != null && !socket.isClosed()) socket.close();
        } catch (Exception ignored) {}
    }
}
