package com.hhnatsiuk.config;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.IOException;
import java.io.InputStream;
import java.util.Properties;

/**
 * Central configuration holder for the client application.
 *
 * Loads values from {@code application.properties} once at startup
 * and provides typed access to configuration and protocol constants.
 */
public final class AppConfig {

    private static final Logger log = LoggerFactory.getLogger(AppConfig.class);

    /**
     * Loaded application properties.
     */
    private static final Properties props = new Properties();

    /**
     * Loads configuration from classpath on class initialization.
     */
    static {
        try (InputStream in = AppConfig.class.getClassLoader()
                .getResourceAsStream("application.properties")) {
            if (in != null) {
                props.load(in);
                log.info("AppConfig loaded: {}", props);
            } else {
                log.warn("application.properties not found in classpath");
            }
        } catch (IOException e) {
            log.error("Failed to load application.properties: {}", e.getMessage());
        }
    }

    /**
     * Returns a configuration value by key.
     *
     * @param key property key
     * @return property value or null if missing
     */
    public static String get(String key) {
        return props.getProperty(key);
    }

    /**
     * Returns a configuration value or a default if missing.
     *
     * @param key property key
     * @param defaultValue default value
     * @return property value or default
     */
    public static String get(String key, String defaultValue) {
        return props.getProperty(key, defaultValue);
    }

    /**
     * Returns an integer configuration value with fallback.
     *
     * @param key property key
     * @param defaultValue default value
     * @return parsed integer or default if invalid
     */
    public static int getInt(String key, int defaultValue) {
        try {
            return Integer.parseInt(props.getProperty(key, String.valueOf(defaultValue)));
        } catch (NumberFormatException e) {
            log.warn("Invalid number format for {} -> using default {}", key, defaultValue);
            return defaultValue;
        }
    }

    /**
     * Returns the protocol message header.
     *
     * @return protocol header string
     */
    public static String header() {
        return get("protocol.header", "HHTTT");
    }

    /**
     * Returns the registration opcode.
     */
    public static String opcodeRegister() {
        return get("opcode.register", "00");
    }

    /**
     * Returns the login opcode.
     */
    public static String opcodeLogin() {
        return get("opcode.login", "01");
    }

    /**
     * Returns the lobby list request opcode.
     */
    public static String opcodeLobbyList() {
        return get("opcode.lobbyList", "02");
    }

    /**
     * Returns the join lobby opcode.
     */
    public static String opcodeJoinLobby() {
        return get("opcode.joinLobby", "03");
    }

    /**
     * Returns the leave lobby opcode.
     */
    public static String opcodeLeaveLobby() {
        return get("opcode.leaveLobby", "04");
    }

    /**
     * Returns the game action opcode.
     */
    public static String opcodeGameAction() {
        return get("opcode.gameAction", "05");
    }

    /**
     * Returns the ping opcode.
     */
    public static String opcodePing() {
        return get("opcode.ping", "06");
    }
}
