package com.hhnatsiuk.swing;

import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import javax.swing.JLayeredPane;

/**
 * Custom Swing container providing a rounded border background.
 *
 * This component extends {@link JLayeredPane} and paints a rounded
 * rectangle using the component background color. It is typically
 * used as a visual wrapper around other UI components to provide
 * a card-like appearance.
 *
 * This class is responsible only for visual styling and rendering
 * and does not contain any application logic.
 */
public class PanelBorder extends JLayeredPane {

    /**
     * Creates a new panel with rounded border rendering.
     */
    public PanelBorder() {
    }

    /**
     * Paints the rounded background of the panel.
     *
     * @param graphics graphics context
     */
    @Override
    protected void paintComponent(Graphics graphics) {
        super.paintComponent(graphics);
        Graphics2D g2 = (Graphics2D) graphics;
        g2.setRenderingHint(
                RenderingHints.KEY_ANTIALIASING,
                RenderingHints.VALUE_ANTIALIAS_ON
        );
        g2.setColor(getBackground());
        g2.fillRoundRect(0, 0, getWidth(), getHeight(), 25, 25);
    }
}
