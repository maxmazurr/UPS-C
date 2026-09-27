package com.hhnatsiuk.swing;

import lombok.Getter;
import lombok.Setter;

import javax.swing.*;
import java.awt.*;

/**
 * Custom text field component with optional prefix and suffix icons.
 *
 * Extends {@link JTextField} and provides enhanced visual styling,
 * including custom borders, focus highlighting and icon rendering.
 *
 * This component is intended for use in application forms and
 * handles only visual appearance and basic value access.
 */
@Getter
@Setter
public class MyTextField extends JTextField {

    /**
     * Optional icon displayed on the left side of the text field.
     */
    private Icon prefixIcon;

    /**
     * Optional icon displayed on the right side of the text field.
     */
    private Icon suffixIcon;

    /**
     * Creates a styled text field with default appearance settings.
     */
    public MyTextField() {
        setBorder(BorderFactory.createEmptyBorder(7, 5, 7, 5));
        setOpaque(true);
        setBackground(Color.WHITE);
        setForeground(Color.BLACK);
    }

    /**
     * Returns the trimmed text value of the field.
     *
     * @return text field value
     */
    public String getValue() {
        return getText().trim();
    }

    /**
     * Paints the component including custom border and icons.
     *
     * @param graphics graphics context
     */
    @Override
    protected void paintComponent(Graphics graphics) {
        super.paintComponent(graphics);
        paintIcons(graphics);

        graphics.setColor(isFocusOwner()
                ? new Color(6, 135, 196)
                : new Color(76, 181, 195));
        graphics.drawRect(0, 0, getWidth() - 1, getHeight() - 1);
        graphics.drawRect(1, 1, getWidth() - 3, getHeight() - 3);
    }

    /**
     * Paints prefix and suffix icons inside the text field.
     *
     * @param graphics graphics context
     */
    private void paintIcons(Graphics graphics) {
        Graphics2D g2 = (Graphics2D) graphics;

        if (prefixIcon != null) {
            Image prefix = ((ImageIcon) prefixIcon).getImage();
            int y = (getHeight() - prefixIcon.getIconHeight()) / 2;
            g2.drawImage(prefix, 3, y, this);
        }

        if (suffixIcon != null) {
            Image suffix = ((ImageIcon) suffixIcon).getImage();
            int y = (getHeight() - suffixIcon.getIconHeight()) / 2;
            g2.drawImage(
                    suffix,
                    getWidth() - suffixIcon.getIconWidth() - 3,
                    y,
                    this
            );
        }
    }
}
