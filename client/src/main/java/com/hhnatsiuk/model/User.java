package com.hhnatsiuk.model;

import lombok.*;

/**
 * Represents a client-side user entity.
 * Used for authentication and registration.
 */
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@ToString
public class User {

    /**
     * User login identifier.
     */
    private String login;

    /**
     * User password.
     */
    private String password;

    /**
     * Display name of the user.
     */
    private String name;

    /**
     * Converts user data to registration message format.
     *
     * @return formatted registration string
     */
    public String toRegistrationString() {
        return login + ";" + password + ";" + name;
    }

    /**
     * Converts user data to login message format.
     *
     * @return formatted login string
     */
    public String toLoginString() {
        return login + ";" + password;
    }
}
