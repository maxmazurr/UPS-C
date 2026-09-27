package com.hhnatsiuk.events.core;

/**
 * Simple event bus for decoupled communication inside the client.
 *
 * Allows components to publish and listen for events without
 * direct dependencies. All events are dispatched on the Swing
 * Event Dispatch Thread.
 */
public final class EventBus {

    /**
     * Registered raw event listeners.
     */
    private static final java.util.List<java.util.function.Consumer<Object>> rawListeners =
            new java.util.concurrent.CopyOnWriteArrayList<>();

    /**
     * Registers a new event listener.
     *
     * @param listener listener to register
     */
    public static void registerRaw(java.util.function.Consumer<Object> listener) {
        rawListeners.add(listener);
    }

    /**
     * Dispatches an event to all registered listeners.
     *
     * @param event event to publish
     */
    public static void postRaw(Object event) {
        for (var l : rawListeners) {
            javax.swing.SwingUtilities.invokeLater(() -> l.accept(event));
        }
    }
}
