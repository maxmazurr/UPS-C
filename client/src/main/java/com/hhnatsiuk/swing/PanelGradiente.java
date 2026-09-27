package com.hhnatsiuk.swing;

import lombok.Getter;
import lombok.Setter;

import javax.swing.*;
import java.awt.*;

/**
 * Custom Swing container providing configurable gradient background rendering.
 *
 * This component extends {@link JLayeredPane} and paints a gradient background
 * according to the selected gradient type and configured primary and secondary colors.
 *
 * It is used as a visual wrapper for other UI components and is responsible
 * purely for graphical appearance, without any application or business logic.
 */
@Getter
@Setter
public class PanelGradiente extends JLayeredPane {

    /**
     * Enumeration of supported gradient types.
     */
    public enum Gradiente {
        HORIZONTAL,
        VERTICAL,
        ESQUINA_1,
        ESQUINA_2,
        ESQUINA_3,
        ESQUINA_4,
        CIRCULAR,
        CENTRAL,
        AQUA
    }

    /**
     * Selected gradient rendering mode.
     */
    private Gradiente gradiente = Gradiente.HORIZONTAL;

    /**
     * Primary gradient color.
     */
    private Color colorPrimario = Color.WHITE;

    /**
     * Secondary gradient color.
     */
    private Color colorSecundario = Color.WHITE;

    /**
     * Paints the gradient background according to the selected configuration.
     *
     * @param graphics graphics context
     */
    @Override
    protected void paintComponent(Graphics graphics) {
        Graphics2D g2 = (Graphics2D) graphics.create();
        g2.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
        Paint gp = getGradientePaint();
        g2.setPaint(gp);
        g2.fillRect(0, 0, getWidth(), getHeight());
        g2.setColor(getForeground());
        g2.setRenderingHint(
                RenderingHints.KEY_TEXT_ANTIALIASING,
                RenderingHints.VALUE_TEXT_ANTIALIAS_LCD_HRGB
        );
        g2.dispose();
        super.paintComponent(graphics);
    }

    /**
     * Creates and returns the {@link Paint} instance used for gradient rendering.
     *
     * @return configured gradient paint
     */
    private Paint getGradientePaint() {
        int x1;
        int x2 = getWidth();
        int y1;
        int y2 = getHeight();

        switch (gradiente) {
            case HORIZONTAL:
                x1 = getWidth() / 2;
                y1 = 0;
                x2 = getWidth() / 2;
                y2 = getHeight();
                return new GradientPaint(x1, y1, colorPrimario, x2, y2, colorSecundario);

            case VERTICAL:
                x1 = 0;
                y1 = getHeight() / 2;
                x2 = getWidth();
                y2 = getHeight() / 2;
                return new GradientPaint(x1, y1, colorPrimario, x2, y2, colorSecundario);

            case ESQUINA_1:
                x1 = 0;
                y1 = 0;
                return new RadialGradientPaint(
                        x1, y1, getWidth(),
                        new float[]{0.0F, 1.0F},
                        new Color[]{colorPrimario, colorSecundario}
                );

            case ESQUINA_2:
                x1 = getWidth();
                y1 = 0;
                return new RadialGradientPaint(
                        x1, y1, getWidth(),
                        new float[]{0.0F, 1.0F},
                        new Color[]{colorPrimario, colorSecundario}
                );

            case ESQUINA_3:
                x1 = getWidth();
                y1 = getHeight();
                return new RadialGradientPaint(
                        x1, y1, getWidth(),
                        new float[]{0.0F, 1.0F},
                        new Color[]{colorPrimario, colorSecundario}
                );

            case ESQUINA_4:
                x1 = 0;
                y1 = getHeight();
                return new RadialGradientPaint(
                        x1, y1, getWidth(),
                        new float[]{0.0F, 1.0F},
                        new Color[]{colorPrimario, colorSecundario}
                );

            case CIRCULAR:
                x1 = getWidth() / 2;
                y1 = getHeight() / 2;
                return new RadialGradientPaint(
                        x1, y1, getWidth(),
                        new float[]{0.0F, 0.5F},
                        new Color[]{colorPrimario, colorSecundario}
                );

            case CENTRAL:
                x1 = getWidth() / 2;
                y1 = 0;
                x2 = getWidth() / 2;
                y2 = getHeight();
                return new LinearGradientPaint(
                        x1, y1, x2, y2,
                        new float[]{0.0F, 0.5F, 1.0F},
                        new Color[]{colorPrimario, colorSecundario, colorPrimario}
                );

            case AQUA:
                return new LinearGradientPaint(
                        0.0F, 0.0F, 0.0F, getHeight(),
                        new float[]{0.0F, 0.3F, 0.5F, 1.0F},
                        new Color[]{
                                colorPrimario.brighter().brighter(),
                                colorPrimario.brighter(),
                                colorSecundario.darker().darker(),
                                colorSecundario.darker()
                        }
                );

            default:
                return new GradientPaint(
                        0.0F, 0.0F, colorPrimario,
                        x2, y2, colorSecundario
                );
        }
    }
}
