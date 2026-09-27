package com.hhnatsiuk.model;

/**
 * Immutable connection configuration.
 *
 * Stores server address and port resolved at application startup
 * (CLI arguments or application.properties).
 *
 * This configuration must survive connection loss in order to
 * support automatic reconnect.
 */
public record ConnectionSettings(String host, int port) {}
