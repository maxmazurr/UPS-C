package com.hhnatsiuk.utils;

import com.hhnatsiuk.config.AppConfig;
import com.hhnatsiuk.model.User;

/**
 * Utility class for building protocol messages.
 * Produces formatted messages according to the client-server protocol.
 */
public final class MessageBuilder {

    /**
     * Builds a protocol message with the given opcode and payload.
     *
     * @param opcodeKey configuration key for opcode
     * @param defaultOpcode default opcode value
     * @param payload message payload
     * @return formatted protocol message
     */
    private static String build(String opcodeKey, String defaultOpcode, String payload) {
        String opcode = AppConfig.get(opcodeKey, defaultOpcode);
        String lenStr = String.format("%04d", payload == null ? 0 : payload.length());
        return AppConfig.header() + opcode + lenStr + (payload == null ? "" : payload);
    }

    /**
     * Builds a registration request message.
     *
     * @param user user data
     * @return registration message
     */
    public static String buildRegistration(User user) {
        return build("opcode.register", "00", user.toRegistrationString());
    }

    /**
     * Builds a login request message.
     *
     * @param user user data
     * @return login message
     */
    public static String buildLogin(User user) {
        return build("opcode.login", "01", user.toLoginString());
    }

    /**
     * Builds a lobby list request message.
     *
     * @return lobby list request message
     */
    public static String buildLobbyListRequest() {
        return build("opcode.lobbyList", "02", "");
    }

    /**
     * Builds a request to join a lobby.
     *
     * @param lobbyName lobby name
     * @return join lobby message
     */
    public static String buildJoinLobby(String lobbyName) {
        return build("opcode.joinLobby", "03", lobbyName);
    }

    /**
     * Builds a request to leave a lobby.
     *
     * @param lobbyName lobby name
     * @return leave lobby message
     */
    public static String buildLeaveLobby(String lobbyName) {
        return build("opcode.leaveLobby", "04", lobbyName);
    }

    /**
     * Builds a ready notification message.
     *
     * @return ready message
     */
    public static String buildReady() {
        return build("opcode.gameAction", "05", "READY");
    }

    /**
     * Builds a game move message.
     *
     * @param row board row index
     * @param col board column index
     * @return game move message
     */
    public static String buildGameMove(int row, int col) {
        String body = String.format("MOVE;%d;%d", row, col);
        return build("opcode.gameAction", "05", body);
    }

    /**
     * Builds a ping message.
     *
     * @return ping message
     */
    public static String buildPing() {
        return build("opcode.ping", "06", "PING");
    }
}
