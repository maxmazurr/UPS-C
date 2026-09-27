package com.hhnatsiuk.controller;

import com.hhnatsiuk.events.auth.RegisterFailedEvent;
import com.hhnatsiuk.events.auth.RegisterSuccessEvent;
import com.hhnatsiuk.events.core.EventBus;
import com.hhnatsiuk.service.logic.RegistrationService;
import com.hhnatsiuk.view.MainWindow;
import com.hhnatsiuk.view.RegistrationView;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import javax.swing.*;

/**
 * Controller handling user registration workflow.
 *
 * Binds the registration view with registration service,
 * processes user input and reacts to registration result events.
 */
public class RegistrationController extends BaseController {

    private static final Logger log = LoggerFactory.getLogger(RegistrationController.class);

    /**
     * Registration view controlled by this controller.
     */
    private final RegistrationView registrationView;

    /**
     * Service responsible for registration logic.
     */
    private final RegistrationService registrationService;

    /**
     * Creates the controller and initializes UI actions and event listeners.
     *
     * @param registrationView registration view instance
     */
    public RegistrationController(RegistrationView registrationView) {
        super(registrationView);
        this.registrationView = registrationView;
        this.registrationService = new RegistrationService();

        registrationView.getRegisterMyButton().addActionListener(e -> sendRegistration());

        EventBus.registerRaw(event -> {
            if (event instanceof RegisterSuccessEvent ev) {
                onRegisterSuccess(ev.message());
            }
            else if (event instanceof RegisterFailedEvent ev) {
                onRegisterFailed(ev.message());
            }
        });
    }

    // ────────────────────────────────────────────────────────────────
    //                          SEND
    // ────────────────────────────────────────────────────────────────

    /**
     * Sends registration request based on current input values.
     */
    private void sendRegistration() {
        String username = registrationView.getUsernameMyTextField().getValue();
        String password = new String(registrationView.getPasswordMyPassword().getPassword());
        String name = registrationView.getNameMyTextField().getValue();

        try {
            registrationService.registerUser(username, password, name);
            clearInputs();

        } catch (IllegalArgumentException e) {
            showWarning(e.getMessage());

        } catch (IllegalStateException e) {
            showError(e.getMessage());

        } catch (Exception e) {
            showError("Unexpected error during registration.");
        }
    }

    // ────────────────────────────────────────────────────────────────
    //                          EVENTS
    // ────────────────────────────────────────────────────────────────

    /**
     * Handles successful registration event.
     *
     * @param message server response message
     */
    private void onRegisterSuccess(String message) {
        log.info("Register success: {}", message);
        showInfo("Registration successful: " + message);

        SwingUtilities.invokeLater(() -> {
            MainWindow window =
                    (MainWindow) SwingUtilities.getWindowAncestor(registrationView);
            window.getSlide().show(0);
        });
    }

    /**
     * Handles failed registration event.
     *
     * @param message server response message
     */
    private void onRegisterFailed(String message) {
        log.warn("Registration failed: {}", message);
        showError("Registration failed: " + message);
    }

    // ────────────────────────────────────────────────────────────────
    //                              UI
    // ────────────────────────────────────────────────────────────────

    /**
     * Clears all registration input fields.
     */
    private void clearInputs() {
        registrationView.getUsernameMyTextField().setText("");
        registrationView.getPasswordMyPassword().setText("");
        registrationView.getNameMyTextField().setText("");
    }
}
