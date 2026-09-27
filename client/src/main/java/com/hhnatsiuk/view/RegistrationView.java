package com.hhnatsiuk.view;

import com.hhnatsiuk.swing.MyButton;
import com.hhnatsiuk.swing.MyPassword;
import com.hhnatsiuk.swing.MyTextField;
import lombok.Getter;

import javax.swing.*;
import java.awt.event.ActionListener;

/**
 * Swing view representing the user registration screen.
 * Provides input fields for username, password and display name,
 * along with actions for submitting registration and returning
 * back to the login screen.
 *
 * This class is responsible only for UI layout and user interaction
 * events and does not contain any business or network logic.
 */
@Getter
public class RegistrationView extends JPanel {

    private MyTextField usernameMyTextField;
    private MyPassword passwordMyPassword;
    private MyTextField nameMyTextField;

    private MyButton registerMyButton;
    private JButton backToLoginButton;

    private JLabel titleLabel;
    private JLabel usernameLabel;
    private JLabel passwordLabel;
    private JLabel nameLabel;

    public RegistrationView() {
        initComponents();
    }

    public void register() {
        usernameMyTextField.grabFocus();
    }

    public void addBackAction(ActionListener event) {
        backToLoginButton.addActionListener(event);
    }

    @SuppressWarnings("unchecked")
    private void initComponents() {
        usernameMyTextField = new MyTextField();
        passwordMyPassword = new MyPassword();
        nameMyTextField = new MyTextField();

        registerMyButton = new MyButton();
        backToLoginButton = new JButton();

        titleLabel = new JLabel();
        usernameLabel = new JLabel();
        passwordLabel = new JLabel();
        nameLabel = new JLabel();

        setBackground(new java.awt.Color(255, 255, 255));

        titleLabel.setFont(new java.awt.Font("sansserif", 1, 48));
        titleLabel.setForeground(new java.awt.Color(69, 68, 68));
        titleLabel.setHorizontalAlignment(SwingConstants.CENTER);
        titleLabel.setText("Register");

        usernameLabel.setText("Username");
        passwordLabel.setText("Password");
        nameLabel.setText("Name");

        registerMyButton.setBackground(new java.awt.Color(125, 229, 251));
        registerMyButton.setForeground(new java.awt.Color(40, 40, 40));
        registerMyButton.setText("Register");

        backToLoginButton.setFont(new java.awt.Font("sansserif", 1, 12));
        backToLoginButton.setForeground(new java.awt.Color(30, 122, 236));
        backToLoginButton.setText("Back to Login");
        backToLoginButton.setContentAreaFilled(false);
        backToLoginButton.setCursor(new java.awt.Cursor(java.awt.Cursor.HAND_CURSOR));

        GroupLayout layout = new GroupLayout(this);
        this.setLayout(layout);

        layout.setHorizontalGroup(
                layout.createParallelGroup(GroupLayout.Alignment.LEADING)
                        .addGroup(layout.createSequentialGroup()
                                .addContainerGap(50, Short.MAX_VALUE)
                                .addGroup(layout.createParallelGroup(GroupLayout.Alignment.LEADING, false)
                                        .addComponent(nameLabel)
                                        .addComponent(passwordLabel)
                                        .addComponent(usernameLabel)
                                        .addComponent(usernameMyTextField, GroupLayout.DEFAULT_SIZE, GroupLayout.DEFAULT_SIZE, Short.MAX_VALUE)
                                        .addComponent(titleLabel, GroupLayout.DEFAULT_SIZE, 257, Short.MAX_VALUE)
                                        .addComponent(passwordMyPassword, GroupLayout.DEFAULT_SIZE, GroupLayout.DEFAULT_SIZE, Short.MAX_VALUE)
                                        .addComponent(registerMyButton, GroupLayout.DEFAULT_SIZE, GroupLayout.DEFAULT_SIZE, Short.MAX_VALUE)
                                        .addComponent(backToLoginButton, GroupLayout.DEFAULT_SIZE, GroupLayout.DEFAULT_SIZE, Short.MAX_VALUE)
                                        .addComponent(nameMyTextField, GroupLayout.DEFAULT_SIZE, GroupLayout.DEFAULT_SIZE, Short.MAX_VALUE))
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
                                .addPreferredGap(LayoutStyle.ComponentPlacement.RELATED)
                                .addComponent(nameLabel, GroupLayout.PREFERRED_SIZE, 24, GroupLayout.PREFERRED_SIZE)
                                .addGap(0, 0, 0)
                                .addComponent(nameMyTextField, GroupLayout.PREFERRED_SIZE, GroupLayout.DEFAULT_SIZE, GroupLayout.PREFERRED_SIZE)
                                .addGap(30, 30, 30)
                                .addComponent(registerMyButton, GroupLayout.PREFERRED_SIZE, GroupLayout.DEFAULT_SIZE, GroupLayout.PREFERRED_SIZE)
                                .addPreferredGap(LayoutStyle.ComponentPlacement.RELATED, 50, Short.MAX_VALUE)
                                .addComponent(backToLoginButton)
                                .addGap(30, 30, 30))
        );
    }
}
