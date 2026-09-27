package com.hhnatsiuk.controller;

import com.hhnatsiuk.container.MainContainer;
import com.hhnatsiuk.events.core.EventBus;
import com.hhnatsiuk.events.game.*;
import com.hhnatsiuk.events.reconnect.ConnectionLostEvent;
import com.hhnatsiuk.events.reconnect.ReconnectedEvent;
import com.hhnatsiuk.model.GameState;
import com.hhnatsiuk.model.UserStateStore;
import com.hhnatsiuk.service.logic.GameService;
import com.hhnatsiuk.utils.MessageBuilder;
import com.hhnatsiuk.view.GameView;
import com.hhnatsiuk.view.MainWindow;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import javax.swing.*;

/**
 * Controller responsible for game logic and gameplay flow.
 *
 * Handles game-related server events, user interactions with the game board,
 * connection state changes and transitions between game and lobby views.
 */
public final class GameController extends BaseController {

    private static final Logger log = LoggerFactory.getLogger(GameController.class);

    /**
     * Local game state representation.
     */
    private final GameState state = new GameState();

    /**
     * Game view controlled by this controller.
     */
    private final GameView view;

    /**
     * Service responsible for sending game actions to the server.
     */
    private final GameService gameService;

    /**
     * Creates the controller and initializes event handlers and user actions.
     *
     * @param view game view instance
     */
    public GameController(GameView view) {
        super(view);
        this.view = view;
        this.gameService = new GameService();

        registerEventHandlers();
        initUserActions();
    }

    /**
     * Registers all game-related and connection-related event handlers.
     */
    private void registerEventHandlers() {
        EventBus.registerRaw(event -> {
            if (event instanceof GameStartEvent e) {
                SwingUtilities.invokeLater(() -> onGameStart(e));
            } else if (event instanceof GameUpdateEvent e) {
                SwingUtilities.invokeLater(() -> onGameUpdate(e));
            } else if (event instanceof GameTurnEvent e) {
                SwingUtilities.invokeLater(() -> onGameTurn(e));
            } else if (event instanceof GameEndEvent e) {
                SwingUtilities.invokeLater(() -> onGameEnd(e));
            } else if (event instanceof GameErrorEvent e) {
                SwingUtilities.invokeLater(() -> onGameError(e));
            } else if (event instanceof PlayerShortLossEvent) {
                SwingUtilities.invokeLater(() ->
                        showError("The opponent is experiencing connection issues. We are waiting..."));
            } else if (event instanceof PlayerLongLossEvent) {
                SwingUtilities.invokeLater(() ->
                        showError("We will wait another minute"));
            } else if (event instanceof PlayerDisconnectedEvent) {
                SwingUtilities.invokeLater(() ->
                        showError("Light is off."));
            } else if (event instanceof PlayerBackEvent) {
                SwingUtilities.invokeLater(() ->
                        showInfo("opponent is back"));
            } else if (event instanceof ConnectionLostEvent) {
                SwingUtilities.invokeLater(this::onConnectionLost);
            } else if (event instanceof ReconnectedEvent) {
                SwingUtilities.invokeLater(this::onReconnected);
            }
        });
    }

    /**
     * Initializes user interaction with the game board.
     */
    private void initUserActions() {
        view.setOnCellClick((row, col) -> {
            if (!MainContainer.hasConnection()) {
                log.error("Board click ignored: no active connection");
                view.showError("Not connected to server.");
                return;
            }

            if (!state.isMyTurn()) {
                log.info("Board click ignored: not player's turn (row={}, col={})", row, col);
                view.showMessage("It's not your turn.");
                return;
            }

            if (!state.isCellEmpty(row, col)) {
                log.info("Board click ignored: cell already taken (row={}, col={})", row, col);
                view.showMessage("This cell is already taken.");
                return;
            }

            sendMove(row, col);
        });
    }

    // ────────────────────────────────────────────────
    // GAME EVENTS
    // ────────────────────────────────────────────────

    /**
     * Handles game start or game restore event.
     */
    private void onGameStart(GameStartEvent e) {
        state.reset();
        state.setMySymbol(e.playerSymbol());
        view.resetBoard();
        view.showMessage("Game started/continued. You are " + e.playerSymbol());

        SwingUtilities.invokeLater(() -> {
            MainWindow window =
                    (MainWindow) SwingUtilities.getWindowAncestor(view);
            window.getSlide().show(3);
        });
    }

    /**
     * Handles game board update event.
     */
    private void onGameUpdate(GameUpdateEvent e) {
        state.setCell(e.row(), e.col(), e.symbol());
        view.updateCell(e.row(), e.col(), e.symbol());
    }

    /**
     * Handles turn change event.
     */
    private void onGameTurn(GameTurnEvent e) {
        state.setCurrentTurn(e.currentTurn());
        view.showTurnIndicator(
                state.isMyTurn() ? "Your turn" : "Opponent's turn");
    }

    /**
     * Handles game end event.
     */
    private void onGameEnd(GameEndEvent e) {
        String result = e.result();
        String message = switch (result) {
            case "DRAW" -> "It's a draw!";
            default -> result.equals(String.valueOf(state.getMySymbol()))
                    ? "You won!"
                    : "You lost.";
        };

        view.showMessage(message);

        state.reset();
        UserStateStore.setReady(false);
        view.resetBoard();

        SwingUtilities.invokeLater(() ->
                ((MainWindow) SwingUtilities.getWindowAncestor(view))
                        .getSlide().show(2));

        try {
            var writer = MainContainer
                    .getConnectionObject()
                    .getWriter();
            writer.print(MessageBuilder.buildLobbyListRequest());
            writer.flush();
        } catch (Exception ex) {
            log.error("Failed to request lobby list after game end", ex);
        }
    }

    /**
     * Handles connection lost event during the game.
     */
    private void onConnectionLost() {
        view.showError("Connection lost. Attempting to reconnect...");
    }

    /**
     * Handles successful reconnection event.
     */
    private void onReconnected() {
        view.showMessage("Connection restored!");
        log.info("GameController: Reconnected successfully.");
    }

    /**
     * Handles game error event from the server.
     */
    private void onGameError(GameErrorEvent e) {
        view.showError("Error: " + e.code());
    }

    // ────────────────────────────────────────────────
    // SEND
    // ────────────────────────────────────────────────

    /**
     * Sends move action to the server.
     */
    private void sendMove(int row, int col) {
        try {
            gameService.move(row, col);
        } catch (Exception e) {
            showError(e.getMessage());
        }
    }
}
