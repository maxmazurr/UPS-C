package com.hhnatsiuk.service.logic;

import com.hhnatsiuk.model.Lobby;
import com.hhnatsiuk.model.UserStateStore;
import com.hhnatsiuk.utils.MessageBuilder;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.List;
import java.util.Optional;

/**
 * Service handling main menu and lobby-related actions.
 * Manages lobby join, leave and ready operations.
 */
public class MainMenuService extends BaseService {

    private static final Logger log = LoggerFactory.getLogger(MainMenuService.class);

    /**
     * Sends a request to join the specified lobby.
     *
     * @param lobbyName lobby name
     */
    public void joinLobby(String lobbyName) {
        requireConnection();
        send(MessageBuilder.buildJoinLobby(lobbyName));
        UserStateStore.setCurrentLobby(lobbyName);
        log.info("JOIN sent for lobby {}", lobbyName);
    }

    /**
     * Sends a request to leave the specified lobby.
     *
     * @param lobbyName lobby name
     */
    public void leaveLobby(String lobbyName) {
        requireConnection();
        send(MessageBuilder.buildLeaveLobby(lobbyName));
        UserStateStore.clearLobby();
        UserStateStore.setReady(false);
        log.info("LEAVE sent for lobby {}", lobbyName);
    }

    /**
     * Marks the user as ready in the given lobby.
     *
     * @param lobbyName lobby name
     */
    public void ready(String lobbyName) {
        requireConnection();
        if (!UserStateStore.isInLobby(lobbyName)) {
            throw new IllegalStateException("READY in foreign lobby");
        }
        send(MessageBuilder.buildReady());
        log.info("READY sent");
    }

    /**
     * Detects the lobby in which the current user is present.
     *
     * @param lobbies list of lobbies received from the server
     * @return detected lobby name if present
     */
    public Optional<String> detectMyLobby(List<Lobby> lobbies) {
        String myLogin = UserStateStore.getLogin();

        return lobbies.stream()
                .filter(l -> l.getPlayers().contains(myLogin))
                .map(Lobby::getName)
                .findFirst();
    }

    /**
     * Synchronizes local lobby state with server data.
     *
     * @param lobbies list of lobbies received from the server
     * @return true if local state was changed
     */
    public boolean updateLobbyStateFromServer(List<Lobby> lobbies) {
        Optional<String> detected = detectMyLobby(lobbies);
        String current = UserStateStore.getCurrentLobby();

        if (detected.isPresent()) {
            String lobby = detected.get();
            if (!UserStateStore.isInLobby(lobby)) {
                UserStateStore.setCurrentLobby(lobby);
                log.info("Auto-detected lobby: {}", lobby);
                return true;
            }
        } else {
            if (current != null) {
                log.info("Player '{}' is in no lobby → clearing local state",
                        UserStateStore.getLogin());
                UserStateStore.clearLobby();
                UserStateStore.setReady(false);
                return true;
            }
        }
        return false;
    }
}
