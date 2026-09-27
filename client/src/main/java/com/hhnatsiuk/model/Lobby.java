package com.hhnatsiuk.model;

import lombok.*;
import java.util.ArrayList;
import java.util.List;

/**
 * Represents a single game lobby received from the server.
 * Holds lobby metadata and player list.
 */
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@ToString
public class Lobby {

    /**
     * Lobby index assigned by the server.
     */
    private int index;

    /**
     * Display name of the lobby.
     */
    private String name;

    /**
     * Current number of players in the lobby.
     */
    private int currentPlayers;

    /**
     * Maximum number of players allowed.
     */
    private int capacity;

    /**
     * Indicates whether a game is currently running.
     */
    private boolean inGame;

    /**
     * List of player names currently in the lobby.
     */
    private List<String> players = new ArrayList<>();
}
