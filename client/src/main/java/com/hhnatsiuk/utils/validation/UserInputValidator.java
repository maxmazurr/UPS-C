package com.hhnatsiuk.utils.validation;

/**
 * Utility class for validating user input values.
 * Ensures basic constraints for authentication data.
 */
public final class UserInputValidator {

    /**
     * Maximum allowed length of input fields.
     */
    private static final int MAX_LENGTH = 32;

    /**
     * Forbidden delimiter character used in protocol messages.
     */
    private static final char FORBIDDEN_DELIMITER = ';';

    /**
     * Validates username value.
     *
     * @param username username to validate
     */
    public static void validateUsername(String username) {
        validateCommon(username, "Username");
    }

    /**
     * Validates password value.
     *
     * @param password password to validate
     */
    public static void validatePassword(String password) {
        validateCommon(password, "Password");
    }

    /**
     * Validates display name value.
     *
     * @param name display name to validate
     */
    public static void validateName(String name) {
        validateCommon(name, "Name");
    }

    /**
     * Performs common validation checks for user input fields.
     *
     * @param value input value
     * @param fieldName logical field name
     */
    private static void validateCommon(String value, String fieldName) {
        if (value == null || value.isBlank()) {
            throw new IllegalArgumentException(fieldName + " must not be empty.");
        }

        if (value.length() > MAX_LENGTH) {
            throw new IllegalArgumentException(
                    fieldName + " must not exceed " + MAX_LENGTH + " characters."
            );
        }

        if (value.indexOf(FORBIDDEN_DELIMITER) >= 0) {
            throw new IllegalArgumentException(
                    fieldName + " must not contain '" + FORBIDDEN_DELIMITER + "' character."
            );
        }
    }
}
