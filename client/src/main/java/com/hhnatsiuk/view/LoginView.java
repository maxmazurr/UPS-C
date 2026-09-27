package com.hhnatsiuk.view;

import com.hhnatsiuk.swing.MyButton;
import com.hhnatsiuk.swing.MyPassword;
import com.hhnatsiuk.swing.MyTextField;
import lombok.Getter;

import javax.swing.*;
import java.awt.event.ActionListener;

/**
 * Swing view representing the user login screen.
 *
 * Provides input fields for username and password and actions
 * for submitting login credentials or navigating to the
 * registration screen.
 *
 * This class is responsible only for UI layout and user interaction
 * and does not contain any authentication or networking logic.
 */
@Getter
public class LoginView extends JPanel {

    private MyTextField usernameMyTextField;
    private MyPassword passwordMyPassword;
    private MyButton loginMyButton;
    private JButton registerButton;

    private JLabel usernameLabel;
    private JLabel passwordLabel;
    private JLabel titleLabel;

    public LoginView() {
        initComponents();
    }

    public void login() {
        usernameMyTextField.grabFocus();
    }

    public void addRegisterAction(ActionListener event) {
        registerButton.addActionListener(event);
    }

    @SuppressWarnings("unchecked")
    private void initComponents() {
        usernameMyTextField = new MyTextField();
        passwordMyPassword = new MyPassword();
        loginMyButton = new MyButton();
        registerButton = new JButton();

        usernameLabel = new JLabel();
        passwordLabel = new JLabel();
        titleLabel = new JLabel();

        setBackground(new java.awt.Color(255, 255, 255));

        titleLabel.setFont(new java.awt.Font("sansserif", 1, 48));
        titleLabel.setForeground(new java.awt.Color(69, 68, 68));
        titleLabel.setHorizontalAlignment(SwingConstants.CENTER);
        titleLabel.setText("Login");

        usernameLabel.setText("Username");
        passwordLabel.setText("Password");

        loginMyButton.setBackground(new java.awt.Color(125, 229, 251));
        loginMyButton.setForeground(new java.awt.Color(40, 40, 40));
        loginMyButton.setText("Login");

        registerButton.setFont(new java.awt.Font("sansserif", 1, 12));
        registerButton.setForeground(new java.awt.Color(30, 122, 236));
        registerButton.setText("Register Now");
        registerButton.setContentAreaFilled(false);
        registerButton.setCursor(new java.awt.Cursor(java.awt.Cursor.HAND_CURSOR));

        GroupLayout layout = new GroupLayout(this);
        this.setLayout(layout);
        layout.setHorizontalGroup(
                layout.createParallelGroup(GroupLayout.Alignment.LEADING)
                        .addGroup(layout.createSequentialGroup()
                                .addContainerGap(50, Short.MAX_VALUE)
                                .addGroup(layout.createParallelGroup(GroupLayout.Alignment.LEADING, false)
                                        .addComponent(passwordLabel)
                                        .addComponent(usernameLabel)
                                        .addComponent(usernameMyTextField, GroupLayout.DEFAULT_SIZE, GroupLayout.DEFAULT_SIZE, Short.MAX_VALUE)
                                        .addComponent(titleLabel, GroupLayout.DEFAULT_SIZE, 257, Short.MAX_VALUE)
                                        .addComponent(passwordMyPassword, GroupLayout.DEFAULT_SIZE, GroupLayout.DEFAULT_SIZE, Short.MAX_VALUE)
                                        .addComponent(loginMyButton, GroupLayout.DEFAULT_SIZE, GroupLayout.DEFAULT_SIZE, Short.MAX_VALUE)
                                        .addComponent(registerButton, GroupLayout.DEFAULT_SIZE, GroupLayout.DEFAULT_SIZE, Short.MAX_VALUE))
                                .addContainerGap(50, Short.MAX_VALUE))
        );
        layout.setVerticalGroup(
                layout.createParallelGroup(GroupLayout.Alignment.LEADING)
                        .addGroup(layout.createSequentialGroup()
                                .addContainerGap(50, Short.MAX_VALUE)
                                .addComponent(titleLabel)
                                .addGap(18, 18, 18)
                                .addComponent(usernameLabel, GroupLayout.PREFERRED_SIZE, 24, GroupLayout.PREFERRED_SIZE)
                                .addGap(0, 0, 0)
                                .addComponent(usernameMyTextField, GroupLayout.PREFERRED_SIZE, GroupLayout.DEFAULT_SIZE, GroupLayout.PREFERRED_SIZE)
                                .addPreferredGap(LayoutStyle.ComponentPlacement.RELATED)
                                .addComponent(passwordLabel, GroupLayout.PREFERRED_SIZE, 24, GroupLayout.PREFERRED_SIZE)
                                .addGap(0, 0, 0)
                                .addComponent(passwordMyPassword, GroupLayout.PREFERRED_SIZE, GroupLayout.DEFAULT_SIZE, GroupLayout.PREFERRED_SIZE)
                                .addGap(30, 30, 30)
                                .addComponent(loginMyButton, GroupLayout.PREFERRED_SIZE, GroupLayout.DEFAULT_SIZE, GroupLayout.PREFERRED_SIZE)
                                .addPreferredGap(LayoutStyle.ComponentPlacement.RELATED, 50, Short.MAX_VALUE)
                                .addComponent(registerButton)
                                .addGap(30, 30, 30))
        );
    }
}
