package com.hhnatsiuk.view;

import lombok.Getter;
import lombok.Setter;

import javax.swing.*;
import java.awt.*;
import java.awt.event.MouseAdapter;
import java.awt.event.MouseEvent;
import java.util.function.BiConsumer;

/**
 * Swing view representing the TicTacToe game screen.
 *
 * Displays the game board, current turn information and handles
 * user interaction with board cells. Cell clicks are delegated
 * via a callback to the controller layer.
 *
 * This class is responsible only for rendering the game state
 * and user interaction and does not contain any game or network logic.
 */
@Getter
public final class GameView extends JPanel {

    private final char[][] board = new char[3][3];

    @Setter
    private BiConsumer<Integer, Integer> onCellClick;

    private final JLabel turnLabel = new JLabel("Waiting for game...");

    public GameView() {
        setLayout(new BoxLayout(this, BoxLayout.Y_AXIS));
        setBackground(Color.WHITE);

        turnLabel.setAlignmentX(Component.CENTER_ALIGNMENT);

        BoardPanel boardPanel = new BoardPanel();
        boardPanel.setAlignmentX(Component.CENTER_ALIGNMENT);

        add(Box.createVerticalStrut(35));
        add(turnLabel);
        add(Box.createVerticalStrut(30));
        add(boardPanel);
        add(Box.createVerticalGlue());
    }

    /**
     * Resets the game board to the initial empty state.
     */
    public void resetBoard() {
        for (int r = 0; r < 3; r++)
            for (int c = 0; c < 3; c++)
                board[r][c] = ' ';
        repaint();
    }

    /**
     * Updates a single board cell with the given symbol.
     *
     * @param row board row index
     * @param col board column index
     * @param symbol symbol to display
     */
    public void updateCell(int row, int col, char symbol) {
        board[row][col] = symbol;
        repaint();
    }

    /**
     * Updates the turn indicator text displayed above the board.
     *
     * @param text turn information text
     */
    public void showTurnIndicator(String text) {
        turnLabel.setText(text);
    }

    /**
     * Displays an informational message dialog.
     *
     * @param msg message text
     */
    public void showMessage(String msg) {
        JOptionPane.showMessageDialog(this, msg);
    }

    /**
     * Displays an error message dialog.
     *
     * @param msg error message text
     */
    public void showError(String msg) {
        JOptionPane.showMessageDialog(
                this,
                msg,
                "Error",
                JOptionPane.ERROR_MESSAGE
        );
    }

    private final class BoardPanel extends JPanel {
        public BoardPanel() {
            setPreferredSize(new Dimension(420, 420));
            setBackground(Color.WHITE);

            addMouseListener(new MouseAdapter() {
                @Override
                public void mouseClicked(MouseEvent e) {
                    int size = Math.min(getWidth(), getHeight());
                    int cell = size / 3;
                    int col = e.getX() / cell;
                    int row = e.getY() / cell;
                    if (col >= 0 && col < 3 && row >= 0 && row < 3 && onCellClick != null)
                        onCellClick.accept(row, col);
                }
            });
        }

        @Override
        protected void paintComponent(Graphics g) {
            super.paintComponent(g);
            int size = Math.min(getWidth(), getHeight());
            int cell = size / 3;
            Graphics2D g2 = (Graphics2D) g;
            g2.setStroke(new BasicStroke(3f));

            for (int i = 1; i < 3; i++) {
                g2.drawLine(i * cell, 0, i * cell, size);
                g2.drawLine(0, i * cell, size, i * cell);
            }

            g2.setFont(getFont().deriveFont(Font.BOLD, cell * 0.6f));
            FontMetrics fm = g2.getFontMetrics();

            for (int r = 0; r < 3; r++) {
                for (int c = 0; c < 3; c++) {
                    char s = board[r][c];
                    if (s == ' ') continue;
                    String text = String.valueOf(s);
                    int tx = c * cell + (cell - fm.stringWidth(text)) / 2;
                    int ty = r * cell + (cell + fm.getAscent() - fm.getDescent()) / 2;
                    g2.drawString(text, tx, ty);
                }
            }
        }
    }
}
