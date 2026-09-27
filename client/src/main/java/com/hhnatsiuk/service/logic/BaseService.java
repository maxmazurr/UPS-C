package com.hhnatsiuk.service.logic;

import com.hhnatsiuk.container.MainContainer;
import com.hhnatsiuk.model.ConnectionObject;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.PrintWriter;

/**
 * Base class for client logic services.
 * Provides common connection validation and message sending.
 */
public abstract class BaseService {

    private static final Logger log = LoggerFactory.getLogger(BaseService.class);

    /**
     * Ensures that an active connection is available.
     *
     * @throws IllegalStateException if no connection is present
     */
    protected void requireConnection() {
        ConnectionObject conn = MainContainer.getConnectionObject();
        if (conn == null || conn.getWriter() == null) {
            log.error("Attempt to send message without active connection");
            throw new IllegalStateException("Not connected to server.");
        }
    }

    /**
     * Sends a raw protocol message to the server.
     *
     * @param msg message to send
     */
    protected void send(String msg) {
        PrintWriter printWriter = MainContainer.getConnectionObject().getWriter();
        printWriter.print(msg);
        printWriter.flush();
    }
}
