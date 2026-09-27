package com.hhnatsiuk.model;

import lombok.Getter;
import lombok.Setter;

/**
 * Holds the current state of the TicTacToe game.
 * Stores board data and turn-related information.
 */
@Getter
@Setter
public final class GameState {

    /**
     * Game board representation.
     */
    private final char[][] board = new char[3][3];

    /**
     * Symbol assigned to the local player.
     */
    private char mySymbol = ' ';

    /**
     * Symbol of the player whose turn is currently active.
     */
    private char currentTurn = ' ';

    /**
     * Creates a new game state and initializes the board.
     */
    public GameState() {
        reset();
    }

    /**
     * Resets the board and turn state.
     */
    public void reset() {
        for (int r = 0; r < 3; r++)
            for (int c = 0; c < 3; c++)
                board[r][c] = ' ';
        currentTurn = ' ';
    }

    /**
     * Checks whether the given cell is empty.
     *
     * @param row board row index
     * @param col board column index
     * @return true if the cell is empty
     */
    public boolean isCellEmpty(int row, int col) {
        return board[row][col] == ' ';
    }

    /**
     * Determines whether it is the local player's turn.
     *
     * @return true if it is the player's turn
     */
    public boolean isMyTurn() {
        return currentTurn == mySymbol;
    }

    /**
     * Sets a symbol in the specified board cell.
     *
     * @param row board row index
     * @param col board column index
     * @param symbol symbol to place
     */
    public void setCell(int row, int col, char symbol) {
        board[row][col] = symbol;
    }
}
