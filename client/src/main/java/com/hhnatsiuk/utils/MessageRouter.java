package com.hhnatsiuk.utils;

import com.hhnatsiuk.container.MainContainer;
import com.hhnatsiuk.events.auth.*;
import com.hhnatsiuk.events.core.EventBus;
import com.hhnatsiuk.events.game.*;
import com.hhnatsiuk.events.lobby.*;
import com.hhnatsiuk.events.reconnect.ConnectionLostEvent;
import com.hhnatsiuk.service.connection.ReconnectService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Central router for server messages and connection events.
 *
 * Converts parsed protocol messages into application events
 * and dispatches them via the EventBus.
 */
public final class MessageRouter {

    private static final Logger log = LoggerFactory.getLogger(MessageRouter.class);

    /**
     * Initializes message routing and registers core event handlers.
     */
    public static void init() {
        EventBus.registerRaw(event -> {
            if (event instanceof ServerListener.ServerResponseEvent ev) {
                route(ev.message());
            }
            if (event instanceof ConnectionLostEvent) {
                Thread t = new Thread(new ReconnectService(), "ReconnectServiceThread");
                t.setDaemon(true);
                t.start();
            }
        });
    }

    /**
     * Routes a parsed server message based on its opcode.
     *
     * @param message parsed protocol message
     */
    private static void route(MessageParser.ParsedMessage message) {
        switch (message.opcode()) {
            case "00" -> handleRegister(message);
            case "01" -> handleLogin(message);
            case "02" -> handleLobbyList(message);
            case "03" -> handleJoinLobby(message);
            case "04" -> handleLeaveLobby(message);
            case "05" -> handleGame(message);
            case "06" -> handlePong(message);
            default -> log.warn("Unhandled opcode: {}", message.opcode());
        }
    }

    /**
     * Handles registration response messages.
     */
    private static void handleRegister(MessageParser.ParsedMessage parsedMessage) {
        var ackResponse = MessageParser.parseAck(parsedMessage.payload());

        if (ackResponse.success()) {
            log.info("Register success: {}", ackResponse.message());
            EventBus.postRaw(new RegisterSuccessEvent(ackResponse.message()));
        } else {
            log.warn("Register failed: {}", ackResponse.message());
            EventBus.postRaw(new RegisterFailedEvent(ackResponse.message()));
        }
    }

    /**
     * Handles login response messages.
     */
    private static void handleLogin(MessageParser.ParsedMessage parsedMessage) {
        var ackResponse = MessageParser.parseAck(parsedMessage.payload());

        if (ackResponse.success()) {
            log.info("Login success -> requesting lobby list");

            EventBus.postRaw(new LoginSuccessEvent(ackResponse.message()));

            try {
                var conn = MainContainer.getConnectionObject();
                var writer = conn.getWriter();
                String request = MessageBuilder.buildLobbyListRequest();
                writer.print(request);
                writer.flush();
                log.info("Sent lobby list request: {}", request);

            } catch (Exception e) {
                log.error("Failed to request lobby list: {}", e.getMessage());
            }
        } else {
            log.warn("Login failed: {}", ackResponse.message());
            EventBus.postRaw(new LoginFailedEvent(ackResponse.message()));
        }
    }

    /**
     * Handles lobby list messages.
     */
    private static void handleLobbyList(MessageParser.ParsedMessage parsedMessage) {
        log.info("Processing lobby list message");

        try {
            var lobbies = MessageParser.parseLobbyList(parsedMessage.payload());
            EventBus.postRaw(new LobbyListEvent(lobbies));

        } catch (Exception e) {
            log.error("Failed to parse lobby list", e);
        }
    }

    /**
     * Handles join lobby response messages.
     */
    private static void handleJoinLobby(MessageParser.ParsedMessage parsedMessage) {
        var resp = MessageParser.parseAck(parsedMessage.payload());

        if (resp.success()) {
            log.info("Join lobby success: {}", resp.message());
            EventBus.postRaw(new LobbyJoinSuccessEvent(resp.message()));

        } else {
            log.warn("Join lobby failed: {}", resp.message());
            EventBus.postRaw(new LobbyJoinFailedEvent(resp.message()));
        }
    }

    /**
     * Handles leave lobby response messages.
     */
    private static void handleLeaveLobby(MessageParser.ParsedMessage parsedMessage) {
        var resp = MessageParser.parseAck(parsedMessage.payload());

        if (resp.success()) {
            log.info("Leave lobby success");
            EventBus.postRaw(new LobbyLeaveSuccessEvent(resp.message()));

        } else {
            log.warn("Leave lobby failed: {}", resp.message());
            EventBus.postRaw(new LobbyLeaveFailedEvent(resp.message()));
        }
    }

    /**
     * Handles all game-related messages.
     */
    private static void handleGame(MessageParser.ParsedMessage parsedMessage) {
        try {
            String payload = parsedMessage.payload();

            if (MessageParser.isAck(payload)) {
                var resp = MessageParser.parseAck(payload);
                String code = resp.message().toUpperCase();

                switch (code) {

                    case "READY_OK"         -> EventBus.postRaw(new GameReadyOkEvent());
                    case "MOVE_OK"          -> log.info("MOVE_OK received");
                    case "OPP_SHORT_LOSS"   -> EventBus.postRaw(new PlayerShortLossEvent());
                    case "OPP_LONG_LOSS"    -> EventBus.postRaw(new PlayerLongLossEvent());
                    case "OPP_BACK"         -> EventBus.postRaw(new PlayerBackEvent());
                    case "OPP_DISCONNECTED" -> log.info("OPP_DISCONNECTED received");

                    default -> log.warn("Unknown game ACK: {}", code);
                }
                return;
            }

            var parsed = MessageParser.parseGameAction(payload);
            String subtype = parsed.subtype().toUpperCase();
            var args = parsed.parts();

            switch (subtype) {
                case "READY" -> EventBus.postRaw(new GameReadyEvent(args.get(0)));

                case "START" -> {
                    char symbol = args.get(0).charAt(0);
                    EventBus.postRaw(new GameStartEvent(symbol));
                }

                case "UPDATE" -> {
                    int row = Integer.parseInt(args.get(0));
                    int col = Integer.parseInt(args.get(1));
                    char symbol = args.get(2).charAt(0);
                    EventBus.postRaw(new GameUpdateEvent(symbol, row, col));
                }

                case "TURN" -> {
                    char current = args.get(0).charAt(0);
                    EventBus.postRaw(new GameTurnEvent(current));
                }

                case "RESTORE" -> {
                    char symbol = args.get(0).charAt(0);
                    EventBus.postRaw(new GameStartEvent(symbol));
                }

                case "END" -> {
                    String result = args.get(0).equalsIgnoreCase("WIN")
                            ? args.get(1)
                            : "DRAW";

                    EventBus.postRaw(new GameEndEvent(result));
                }

                case "ERROR" -> EventBus.postRaw(new GameErrorEvent(args.get(0)));

                default -> log.warn("Unknown game subtype: {}", subtype);
            }

        } catch (Exception e) {
            log.error("Failed to handle game message", e);
        }
    }

    /**
     * Handles PONG heartbeat messages.
     */
    private static void handlePong(MessageParser.ParsedMessage parsedMessage) {
        try {
            var ack = MessageParser.parseAck(parsedMessage.payload());

            if (!"PONG".equalsIgnoreCase(ack.message())) {
                log.warn("Unexpected PONG payload: {}", ack.message());
                return;
            }

            log.info("PONG received from server (heartbeat OK)");

        } catch (IllegalArgumentException e) {
            log.warn("Invalid PONG message: {}", parsedMessage.payload());
        }
    }
}
