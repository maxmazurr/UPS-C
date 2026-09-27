package com.hhnatsiuk.swing.scrollbar;

import javax.swing.*;
import java.awt.*;

/**
 * Custom scroll bar component with modern visual styling.
 *
 * Extends {@link JScrollBar} and applies a custom UI delegate
 * to provide a compact and visually consistent scroll bar
 * appearance across the application.
 *
 * This component is responsible only for visual customization
 * and does not contain any application logic.
 */
public class ScrollBarCustom extends JScrollBar {

    /**
     * Creates a custom styled scroll bar with predefined size,
     * colors and scrolling increments.
     */
    public ScrollBarCustom() {
        setUI(new ModernScrollBarUI());
        setPreferredSize(new Dimension(8, 8));
        setForeground(new Color(96, 104, 110));
        setBackground(Color.WHITE);
        setUnitIncrement(16);
        setBlockIncrement(48);
    }
}
