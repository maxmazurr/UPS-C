package com.hhnatsiuk.swing.scrollbar;

import javax.swing.*;
import javax.swing.border.EmptyBorder;
import javax.swing.plaf.basic.BasicScrollBarUI;
import java.awt.*;

/**
 * Custom UI delegate providing a modern look for scroll bars.
 *
 * Extends {@link BasicScrollBarUI} and overrides default rendering
 * to provide a minimalistic track, rounded thumb and hidden
 * increase/decrease buttons.
 *
 * This class is responsible purely for scrollbar appearance
 * and does not contain any application or business logic.
 */
public class ModernScrollBarUI extends BasicScrollBarUI {

    /**
     * Minimum size of the scrollbar thumb.
     */
    private static final int MIN_THUMB_SIZE = 30;

    /**
     * Returns the minimum allowed thumb size depending on orientation.
     *
     * @return minimum thumb dimension
     */
    @Override
    protected Dimension getMinimumThumbSize() {
        return scrollbar.getOrientation() == Adjustable.VERTICAL
                ? new Dimension(0, MIN_THUMB_SIZE)
                : new Dimension(MIN_THUMB_SIZE, 0);
    }

    /**
     * Creates a custom increase button.
     * The button is visually hidden.
     *
     * @param orientation scrollbar orientation
     * @return custom scrollbar button
     */
    @Override
    protected JButton createIncreaseButton(int orientation) {
        return new ScrollBarButton();
    }

    /**
     * Creates a custom decrease button.
     * The button is visually hidden.
     *
     * @param orientation scrollbar orientation
     * @return custom scrollbar button
     */
    @Override
    protected JButton createDecreaseButton(int orientation) {
        return new ScrollBarButton();
    }

    /**
     * Paints the scrollbar track.
     *
     * @param g graphics context
     * @param c component being painted
     * @param trackBounds track bounds
     */
    @Override
    protected void paintTrack(Graphics g, JComponent c, Rectangle trackBounds) {
        Graphics2D g2 = (Graphics2D) g;
        g2.setRenderingHint(
                RenderingHints.KEY_ANTIALIASING,
                RenderingHints.VALUE_ANTIALIAS_ON
        );
        g2.setColor(new Color(240, 240, 240));
        g2.fillRect(
                trackBounds.x,
                trackBounds.y,
                trackBounds.width,
                trackBounds.height
        );
    }

    /**
     * Paints the scrollbar thumb with rounded corners.
     *
     * @param g graphics context
     * @param c component being painted
     * @param thumbBounds thumb bounds
     */
    @Override
    protected void paintThumb(Graphics g, JComponent c, Rectangle thumbBounds) {
        if (!scrollbar.isEnabled() || thumbBounds.height <= 0) return;

        Graphics2D g2 = (Graphics2D) g.create();
        g2.setRenderingHint(
                RenderingHints.KEY_ANTIALIASING,
                RenderingHints.VALUE_ANTIALIAS_ON
        );

        int arc = 10;
        g2.setColor(scrollbar.getForeground());
        g2.fillRoundRect(
                thumbBounds.x,
                thumbBounds.y,
                thumbBounds.width,
                thumbBounds.height,
                arc,
                arc
        );

        g2.dispose();
    }

    /**
     * Custom scrollbar button used to hide default increase/decrease buttons.
     */
    private static class ScrollBarButton extends JButton {

        /**
         * Creates an invisible scrollbar button.
         */
        public ScrollBarButton() {
            setBorder(new EmptyBorder(0, 0, 0, 0));
            setOpaque(false);
            setContentAreaFilled(false);
        }

        /**
         * Overrides painting to suppress default button rendering.
         *
         * @param g graphics context
         */
        @Override
        public void paint(Graphics g) {
        }
    }
}
