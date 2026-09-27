package com.hhnatsiuk.events.lobby;

import com.hhnatsiuk.model.Lobby;
import java.util.List;

/**
 * Event carrying the full list of lobbies parsed from the server.
 * Sent when opcode 02 (LOBBY LIST) is received.
 */
public record LobbyListEvent(List<Lobby> lobbies) {}
