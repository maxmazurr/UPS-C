package com.hhnatsiuk.utils;

import com.hhnatsiuk.config.AppConfig;
import com.hhnatsiuk.model.Lobby;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * Utility class for parsing protocol messages.
 * Converts raw protocol strings into structured objects.
 */
public final class MessageParser {

    private static final Logger log = LoggerFactory.getLogger(MessageParser.class);

    /**
     * Parsed outer protocol message.
     */
    public record ParsedMessage(String opcode, int length, String payload) {}

    /**
     * Parsed acknowledgement response.
     */
    public record AckResponse(boolean success, String message) {}

    /**
     * Parsed game-related message.
     */
    public record ParsedGameMessage(String subtype, List<String> parts) {}

    /**
     * Parses a raw protocol message into header, opcode and payload.
     *
     * @param raw raw protocol message
     * @return parsed message
     */
    public static ParsedMessage parse(String raw) {
        if (raw == null || raw.length() < 11) {
            throw new IllegalArgumentException("Message too short or null: " + raw);
        }

        if (!raw.startsWith(AppConfig.header())) {
            throw new IllegalArgumentException("Invalid header: " + raw);
        }

        try {
            String opcode = raw.substring(5, 7);
            int len = Integer.parseInt(raw.substring(7, 11));

            String payload = raw.length() > 11 ? raw.substring(11) : "";

            if (payload.length() != len) {
                log.warn("Declared length {} differs from actual {}: {}", len, payload.length(), raw);
            }

            return new ParsedMessage(opcode, len, payload);
        } catch (Exception e) {
            throw new IllegalArgumentException("Failed to parse message: " + raw, e);
        }
    }

    /**
     * Parses acknowledgement payload.
     *
     * @param payload acknowledgement payload
     * @return parsed acknowledgement response
     */
    public static AckResponse parseAck(String payload) {
        if (payload == null || payload.isBlank()) {
            throw new IllegalArgumentException("Empty payload");
        }

        String[] parts = payload.split(";", 2);
        if (parts.length < 2) {
            throw new IllegalArgumentException("Invalid ACK response format: " + payload);
        }

        boolean success = parts[0].trim().equals("1");
        String message = parts[1].trim();
        return new AckResponse(success, message);
    }

    /**
     * Parses lobby list payload into lobby objects.
     *
     * @param payload lobby list payload
     * @return list of parsed lobbies
     */
    public static List<Lobby> parseLobbyList(String payload) {
        List<Lobby> result = new ArrayList<>();
        if (payload == null || payload.isBlank()) {
            log.warn("Empty payload");
            return result;
        }

        if (payload.startsWith("1;") || payload.startsWith("0;")) {
            payload = payload.substring(2);
            log.debug("Trimmed payload after prefix: {}", payload);
        }

        if (!payload.startsWith("MENU[")) {
            log.warn("Payload does not start with MENU[: {}", payload);
            return result;
        }

        int start = payload.indexOf('[') + 1;
        int end = payload.lastIndexOf(']');
        if (start <= 0 || end <= start) {
            log.warn("Invalid bracket positions: start={}, end={}", start, end);
            return result;
        }

        String content = payload.substring(start, end).trim();
        if (content.isEmpty()) {
            log.info("MENU is empty");
            return result;
        }

        String[] lobbyParts = content.split("(?=LOBBY\\[)");

        for (String part : lobbyParts) {
            part = part.trim();
            if (!part.startsWith("LOBBY[")) continue;

            int s = part.indexOf('[') + 1;
            int e = part.lastIndexOf(']');
            if (s <= 0 || e <= s) continue;

            String body = part.substring(s, e);
            String[] fields = body.split(";", -1);

            if (fields.length < 5) {
                continue;
            }

            try {
                int index = Integer.parseInt(fields[0]);
                String name = fields[1];

                String[] counts = fields[2].split("/");
                int current = Integer.parseInt(counts[0]);
                int max = Integer.parseInt(counts[1]);

                boolean inGame = "1".equals(fields[3]);

                List<String> players = new ArrayList<>();
                if (!fields[4].isBlank()) {
                    players = Arrays.asList(fields[4].split(","));
                }

                Lobby lobby = new Lobby(index, name, current, max, inGame, players);
                result.add(lobby);

            } catch (Exception ex) {
                log.error("Failed to parse lobby part '{}': {}", part, ex.getMessage());
            }
        }

        log.info("Parsed total lobbies: {}", result.size());
        return result;
    }

    /**
     * Parses game action payload.
     *
     * @param payload game action payload
     * @return parsed game message
     */
    public static ParsedGameMessage parseGameAction(String payload) {
        if (payload == null || payload.isBlank()) {
            throw new IllegalArgumentException("Empty game payload");
        }

        String[] tokens = payload.split(";");
        String subtype = tokens[0];
        List<String> args = new ArrayList<>();
        for (int i = 1; i < tokens.length; i++) {
            args.add(tokens[i]);
        }
        return new ParsedGameMessage(subtype, args);
    }

    /**
     * Checks whether the payload represents an acknowledgement.
     *
     * @param payload message payload
     * @return true if payload is acknowledgement
     */
    public static boolean isAck(String payload) {
        if (payload == null || payload.isBlank()) return false;
        return payload.startsWith("1;") || payload.startsWith("0;");
    }
}
