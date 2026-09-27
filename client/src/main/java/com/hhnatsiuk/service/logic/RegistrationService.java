package com.hhnatsiuk.service.logic;

import com.hhnatsiuk.model.User;
import com.hhnatsiuk.utils.MessageBuilder;
import com.hhnatsiuk.utils.validation.UserInputValidator;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Service responsible for user registration.
 * Validates input and sends registration request to the server.
 */
public class RegistrationService extends BaseService {

    private static final Logger log = LoggerFactory.getLogger(RegistrationService.class);

    /**
     * Registers a new user on the server.
     *
     * @param username user login
     * @param password user password
     * @param name display name
     */
    public void registerUser(String username, String password, String name) {

        if (username == null || username.isEmpty()
                || password == null || password.isEmpty()
                || name == null || name.isEmpty()) {
            throw new IllegalArgumentException("All fields must be filled.");
        }

        UserInputValidator.validateUsername(username);
        UserInputValidator.validatePassword(password);
        UserInputValidator.validateName(name);

        requireConnection();

        User user = new User(username, password, name);
        String msg = MessageBuilder.buildRegistration(user);

        send(msg);
        log.info("Sent REGISTER: {}", msg);
    }
}
