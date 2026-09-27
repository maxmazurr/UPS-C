package com.hhnatsiuk.controller;

import com.hhnatsiuk.events.core.EventBus;
import com.hhnatsiuk.events.game.*;
import com.hhnatsiuk.events.lobby.*;
import com.hhnatsiuk.model.Lobby;
import com.hhnatsiuk.model.UserStateStore;
import com.hhnatsiuk.service.logic.MainMenuService;
import com.hhnatsiuk.swing.LobbyItem;
import com.hhnatsiuk.view.LobbyView;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import javax.swing.*;
import java.util.List;

/**
 * Controller responsible for lobby and main menu logic.
 *
 * Handles lobby list updates, join/leave actions,
 * ready state handling and related server events.
 */
public final class MainMenuController extends BaseController {

    private static final Logger log = LoggerFactory.getLogger(MainMenuController.class);

    /**
     * Lobby view controlled by this controller.
     */
    private final LobbyView lobbyView;

    /**
     * Service handling lobby-related client logic.
     */
    private final MainMenuService mainMenuService;

    /**
     * Creates the controller and registers all lobby and ready-related events.
     *
     * @param lobbyView lobby view instance
     */
    public MainMenuController(LobbyView lobbyView) {
        super(lobbyView);
        this.lobbyView = lobbyView;
        this.mainMenuService = new MainMenuService();

        registerLobbyEvents();
        registerReadyEvents();
    }

    // ────────────────────────────────────────────────
    // EVENTS
    // ────────────────────────────────────────────────

    /**
     * Registers lobby-related events (list, join, leave).
     */
    private void registerLobbyEvents() {
        EventBus.registerRaw(event -> {

            if (event instanceof LobbyListEvent ev) {
                SwingUtilities.invokeLater(() -> handleLobbyList(ev.lobbies()));

            } else if (event instanceof LobbyJoinSuccessEvent ev) {
                SwingUtilities.invokeLater(() ->
                        showInfo("Joined lobby: " + ev.message()));

            } else if (event instanceof LobbyJoinFailedEvent ev) {
                SwingUtilities.invokeLater(() ->
                        showError("Failed to join lobby: " + ev.message()));

            } else if (event instanceof LobbyLeaveSuccessEvent ev) {
                SwingUtilities.invokeLater(() ->
                        showInfo("Left lobby successfully: " + ev.message()));

            } else if (event instanceof LobbyLeaveFailedEvent ev) {
                SwingUtilities.invokeLater(() ->
                        showError("Failed to leave lobby: " + ev.message()));
            }
        });
    }

    /**
     * Registers game-ready related events.
     */
    private void registerReadyEvents() {
        EventBus.registerRaw(event -> {
            if (event instanceof GameReadyOkEvent) {
                SwingUtilities.invokeLater(this::onReadyOk);
            }
            else if (event instanceof GameReadyEvent ev) {
                SwingUtilities.invokeLater(() -> onPlayerReady(ev.login()));
            }
        });
    }

    // ────────────────────────────────────────────────
    // LOBBY LIST
    // ────────────────────────────────────────────────

    /**
     * Processes lobby list received from the server.
     *
     * @param lobbies list of available lobbies
     */
    private void handleLobbyList(List<Lobby> lobbies) {
        lobbyView.updateLobbyList(lobbies);
        attachActions();

        boolean stateChanged = mainMenuService.updateLobbyStateFromServer(lobbies);
        if (stateChanged) {
            updateLobbyButtonsForCurrentState();
        }
    }

    /**
     * Updates lobby buttons based on current user state.
     */
    private void updateLobbyButtonsForCurrentState() {
        String myLobby = UserStateStore.getCurrentLobby();

        for (LobbyItem item : lobbyView.getLobbyItems()) {
            boolean isMyLobby = item.getLobby().getName().equals(myLobby);

            item.getJoinButton().setVisible(!isMyLobby);
            item.getLeaveButton().setVisible(isMyLobby);
            item.getReadyButton().setVisible(isMyLobby);
        }
    }

    /**
     * Attaches join, leave and ready actions to lobby buttons.
     */
    private void attachActions() {
        for (LobbyItem item : lobbyView.getLobbyItems()) {
            Lobby lobby = item.getLobby();

            removeAll(item.getJoinButton());
            removeAll(item.getLeaveButton());
            removeAll(item.getReadyButton());

            item.getJoinButton().addActionListener(
                    e -> sendJoin(lobby));

            item.getLeaveButton().addActionListener(
                    e -> sendLeave(lobby));

            item.getReadyButton().addActionListener(
                    e -> sendReady(lobby));
        }
    }

    /**
     * Removes all action listeners from the given button.
     *
     * @param button target button
     */
    private void removeAll(AbstractButton button) {
        for (var actionListener : button.getActionListeners()) {
            button.removeActionListener(actionListener);
        }
    }

    // ────────────────────────────────────────────────
    // SEND
    // ────────────────────────────────────────────────

    /**
     * Sends join lobby request.
     */
    private void sendJoin(Lobby lobby) {
        try {
            mainMenuService.joinLobby(lobby.getName());
        } catch (Exception e) {
            showError(e.getMessage());
        }
    }

    /**
     * Sends leave lobby request.
     */
    private void sendLeave(Lobby lobby) {
        try {
            mainMenuService.leaveLobby(lobby.getName());
        } catch (Exception e) {
            showError(e.getMessage());
        }
    }

    /**
     * Sends ready request for the given lobby.
     */
    private void sendReady(Lobby lobby) {
        try {
            mainMenuService.ready(lobby.getName());
        } catch (Exception e) {
            showError(e.getMessage());
        }
    }

    // ────────────────────────────────────────────────
    // READY EVENTS
    // ────────────────────────────────────────────────

    /**
     * Handles READY_OK response from the server.
     */
    private void onReadyOk() {
        UserStateStore.setReady(true);

        String lobbyName = UserStateStore.getCurrentLobby();
        if (lobbyName == null) return;

        LobbyItem item = lobbyView.getLobbyItemByName(lobbyName);
        if (item == null) return;

        item.getReadyButton().setText("Ready ✓");
        item.getReadyButton().setEnabled(false);
        item.getReadyButton().setColor(new java.awt.Color(40, 167, 69));
        item.getReadyButton().setBackground(new java.awt.Color(40, 167, 69));

        log.info("READY_OK processed for lobby {}", lobbyName);
    }

    /**
     * Handles READY event from the other player.
     *
     * @param login login of the player who became ready
     */
    private void onPlayerReady(String login) {
        log.info("Other player READY: {}", login);
    }
}
