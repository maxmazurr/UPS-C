package com.hhnatsiuk.swing;

import lombok.Getter;
import lombok.Setter;

import javax.swing.*;
import java.awt.*;
import java.awt.event.MouseAdapter;
import java.awt.event.MouseEvent;

/**
 * Custom button component with enhanced visual styling and mouse interaction.
 *
 * Extends {@link JButton} and provides custom background colors for
 * normal, hover and click states, along with antialiased rendering.
 *
 * This component is responsible only for visual appearance and
 * user interaction feedback and does not contain any application logic.
 */
@Getter
@Setter
public class MyButton extends JButton {

    /**
     * Indicates whether the mouse cursor is currently over the button.
     */
    private boolean over;

    /**
     * Background color used when the mouse hovers over the button.
     */
    private Color colorOver = new Color(181, 242, 254);

    /**
     * Default background color of the button.
     */
    private Color color = new Color(125, 224, 237);

    /**
     * Background color used when the button is pressed.
     */
    private Color colorClick = new Color(158, 212, 237);

    /**
     * Creates a styled button and initializes mouse interaction handling.
     */
    public MyButton() {
        setContentAreaFilled(false);
        setBackground(color);

        addMouseListener(new MouseAdapter() {
            @Override
            public void mouseEntered(MouseEvent e) {
                setBackground(colorOver);
                over = true;
            }

            @Override
            public void mouseExited(MouseEvent e) {
                setBackground(color);
                over = false;
            }

            @Override
            public void mousePressed(MouseEvent e) {
                if (SwingUtilities.isLeftMouseButton(e)) {
                    setBackground(colorClick);
                }
            }

            @Override
            public void mouseReleased(MouseEvent e) {
                if (SwingUtilities.isLeftMouseButton(e)) {
                    setBackground(over ? colorOver : color);
                }
            }
        });
    }

    /**
     * Paints the button with custom background and border styling.
     *
     * @param graphics graphics context
     */
    @Override
    protected void paintComponent(Graphics graphics) {
        Graphics2D g2 = (Graphics2D) graphics;
        g2.setRenderingHint(
                RenderingHints.KEY_ANTIALIASING,
                RenderingHints.VALUE_ANTIALIAS_ON
        );

        g2.setColor(new Color(76, 181, 195));
        g2.fillRect(0, 0, getWidth(), getHeight());

        g2.setColor(getBackground());
        g2.fillRect(2, 2, getWidth() - 4, getHeight() - 4);

        super.paintComponent(graphics);
    }
}
