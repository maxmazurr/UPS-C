package com.hhnatsiuk.controller;

import com.hhnatsiuk.events.auth.LoginFailedEvent;
import com.hhnatsiuk.events.auth.LoginSuccessEvent;
import com.hhnatsiuk.events.core.EventBus;
import com.hhnatsiuk.service.logic.LoginService;
import com.hhnatsiuk.view.LoginView;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Controller handling user login workflow.
 *
 * Connects the login view with the login service,
 * processes user input and reacts to login result events.
 */
public class LoginController extends BaseController {

    private static final Logger log = LoggerFactory.getLogger(LoginController.class);

    /**
     * Login view controlled by this controller.
     */
    private final LoginView loginView;

    /**
     * Service responsible for login logic.
     */
    private final LoginService loginService;

    /**
     * Creates the controller and initializes UI actions and event listeners.
     *
     * @param loginView login view instance
     */
    public LoginController(LoginView loginView) {
        super(loginView);
        this.loginView = loginView;
        this.loginService = new LoginService();

        loginView.getLoginMyButton().addActionListener(e -> sendLogin());

        EventBus.registerRaw(event -> {
            if (event instanceof LoginSuccessEvent ev) {
                onLoginSuccess(ev.message());
            }
            else if (event instanceof LoginFailedEvent ev) {
                onLoginFailed(ev.message());
            }
        });
    }

    // ────────────────────────────────────────────────────────────────
    //                          SEND
    // ────────────────────────────────────────────────────────────────

    /**
     * Sends login request based on current input values.
     */
    private void sendLogin() {
        String username = loginView.getUsernameMyTextField().getValue();
        String password = new String(loginView.getPasswordMyPassword().getPassword());

        try {
            loginService.loginUser(username, password);
            clearInputs();

        } catch (IllegalArgumentException e) {
            showWarning(e.getMessage());

        } catch (IllegalStateException e) {
            showError(e.getMessage());

        } catch (Exception e) {
            showError("Unexpected error during login.");
        }
    }

    // ────────────────────────────────────────────────────────────────
    //                          EVENTS
    // ────────────────────────────────────────────────────────────────

    /**
     * Handles successful login event.
     *
     * @param message server response message
     */
    private void onLoginSuccess(String message) {
        log.info("Login success: {}", message);
        showInfo("Login successful: " + message);
    }

    /**
     * Handles failed login event.
     *
     * @param message server response message
     */
    private void onLoginFailed(String message) {
        log.warn("Login failed: {}", message);
        showError("Login failed: " + message);
    }

    // ────────────────────────────────────────────────────────────────
    //                              UI
    // ────────────────────────────────────────────────────────────────

    /**
     * Clears all login input fields.
     */
    private void clearInputs() {
        loginView.getUsernameMyTextField().setText("");
        loginView.getPasswordMyPassword().setText("");
    }
}
