package com.hhnatsiuk.controller;

import javax.swing.*;
import java.awt.*;

/**
 * Base class for all UI controllers.
 *
 * Provides common helper methods for displaying dialog messages
 * and holds a reference to the parent UI component.
 */
public class BaseController {

    /**
     * Parent UI component used as dialog owner.
     */
    protected final Component parent;

    /**
     * Creates a controller bound to the given parent component.
     *
     * @param parent parent UI component
     */
    protected BaseController(Component parent) {
        this.parent = parent;
    }

    /**
     * Displays an informational message dialog.
     *
     * @param message message text
     */
    protected void showInfo(String message) {
        show(message, "Info", JOptionPane.INFORMATION_MESSAGE);
    }

    /**
     * Displays an error message dialog.
     *
     * @param message error message text
     */
    protected void showError(String message) {
        show(message, "Error", JOptionPane.ERROR_MESSAGE);
    }

    /**
     * Displays a warning message dialog.
     *
     * @param message warning message text
     */
    protected void showWarning(String message) {
        show(message, "Warning", JOptionPane.WARNING_MESSAGE);
    }

    /**
     * Displays a message dialog on the Swing Event Dispatch Thread.
     *
     * @param message message text
     * @param title dialog title
     * @param type dialog message type
     */
    protected void show(String message, String title, int type) {
        SwingUtilities.invokeLater(() ->
                JOptionPane.showMessageDialog(parent, message, title, type)
        );
    }
}
