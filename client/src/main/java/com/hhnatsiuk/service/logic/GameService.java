package com.hhnatsiuk.service.logic;

import com.hhnatsiuk.utils.MessageBuilder;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Service handling game-related actions.
 * Sends player moves to the server.
 */
public class GameService extends BaseService {

    private static final Logger log = LoggerFactory.getLogger(GameService.class);

    /**
     * Sends a move action to the server.
     *
     * @param row board row index
     * @param col board column index
     */
    public void move(int row, int col) {
        requireConnection();
        send(MessageBuilder.buildGameMove(row, col));
        log.info("MOVE sent: ({},{})", row, col);
    }
}
