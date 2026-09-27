package com.hhnatsiuk.model;

import lombok.Getter;
import lombok.Setter;

/**
 * Stores current client-side user state.
 * Holds authentication and lobby-related information.
 */
public final class UserStateStore {

    /**
     * Login of the currently authenticated user.
     */
    @Getter
    @Setter
    private static String login;

    /**
     * Password of the currently authenticated user.
     */
    @Getter
    @Setter
    private static String password;

    /**
     * Name of the lobby the user is currently in.
     */
    @Getter
    private static String currentLobby;

    /**
     * Indicates whether the user is marked as ready.
     */
    @Getter
    @Setter
    private static boolean ready = false;

    /**
     * Sets the current lobby and resets ready state.
     *
     * @param lobbyName lobby name
     */
    public static void setCurrentLobby(String lobbyName) {
        currentLobby = lobbyName;
        ready = false;
    }

    /**
     * Clears lobby-related state.
     */
    public static void clearLobby() {
        currentLobby = null;
        ready = false;
    }

    /**
     * Checks whether the user is in the given lobby.
     *
     * @param lobbyName lobby name
     * @return true if user is in the lobby
     */
    public static boolean isInLobby(String lobbyName) {
        return currentLobby != null && currentLobby.equals(lobbyName);
    }
}
