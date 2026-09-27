package com.hhnatsiuk.service.logic;

import com.hhnatsiuk.model.User;
import com.hhnatsiuk.model.UserStateStore;
import com.hhnatsiuk.utils.MessageBuilder;
import com.hhnatsiuk.utils.validation.UserInputValidator;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Service responsible for user authentication.
 * Validates credentials and sends login request to the server.
 */
public class LoginService extends BaseService {

    private static final Logger log = LoggerFactory.getLogger(LoginService.class);

    /**
     * Logs in a user using provided credentials.
     *
     * @param username user login
     * @param password user password
     */
    public void loginUser(String username, String password) {

        if (username == null || username.isEmpty()
                || password == null || password.isEmpty()) {
            throw new IllegalArgumentException("Please fill in all fields.");
        }

        UserInputValidator.validateUsername(username);
        UserInputValidator.validatePassword(password);

        requireConnection();

        UserStateStore.setLogin(username);
        UserStateStore.setPassword(password);

        User user = new User(username, password, "");
        String message = MessageBuilder.buildLogin(user);

        send(message);
        log.info("Sent LOGIN: {}", message);
    }
}
