package com.hhnatsiuk.view;

import com.hhnatsiuk.controller.GameController;
import com.hhnatsiuk.controller.MainMenuController;
import com.hhnatsiuk.controller.LoginController;
import com.hhnatsiuk.controller.RegistrationController;
import com.hhnatsiuk.events.auth.LoginSuccessEvent;
import com.hhnatsiuk.events.core.EventBus;
import com.hhnatsiuk.swing.PanelBorder;
import com.hhnatsiuk.swing.PanelGradiente;
import com.hhnatsiuk.swing.PanelSlide;
import lombok.Getter;

import javax.swing.*;
import java.awt.*;
import java.awt.event.ActionEvent;
import java.awt.event.ActionListener;

/**
 * Main application window of the TicTacToe client.
 *
 * Responsible for initializing and composing all main GUI components,
 * wiring views with their corresponding controllers and managing
 * screen navigation between login, registration, lobby and game views.
 *
 * This class acts as the top-level UI container and coordinates
 * view transitions based on user actions and application events,
 * while keeping business logic delegated to controllers and services.
 */
public class MainWindow extends JFrame {

    private PanelGradiente panelGradiente;
    private PanelBorder panelBorder;
    @Getter
    private PanelSlide slide;

    public MainWindow() {
        initComponents();
        setSize(600, 700);
        setResizable(false);
        setLocationRelativeTo(null);

        LoginView login = new LoginView();
        RegistrationView register = new RegistrationView();
        LobbyView lobbyView = new LobbyView();
        GameView gameView = new GameView();

        new LoginController(login);
        new RegistrationController(register);
        new MainMenuController(lobbyView);
        new GameController(gameView);

        slide.setAnimate(5);
        slide.init(login, register, lobbyView, gameView);


        EventBus.registerRaw(event -> {
            if (event instanceof LoginSuccessEvent) {
                SwingUtilities.invokeLater(() -> slide.show(2));
            }
        });

        login.addRegisterAction(new ActionListener() {
            @Override
            public void actionPerformed(ActionEvent e) {
                slide.show(1);
                register.register();
            }
        });

        register.addBackAction(new ActionListener() {
            @Override
            public void actionPerformed(ActionEvent e) {
                slide.show(0);
                login.login();
            }
        });
    }

    @SuppressWarnings("unchecked")
    private void initComponents() {
        panelGradiente = new PanelGradiente();
        panelBorder = new PanelBorder();
        slide = new PanelSlide();

        setDefaultCloseOperation(WindowConstants.EXIT_ON_CLOSE);
        setUndecorated(false);

        panelGradiente.setColorPrimario(new Color(146, 233, 251));
        panelGradiente.setColorSecundario(new Color(12, 137, 163));

        panelBorder.setBackground(Color.WHITE);
        slide.setBackground(Color.WHITE);

        GroupLayout slideLayout = new GroupLayout(slide);
        slide.setLayout(slideLayout);
        slideLayout.setHorizontalGroup(
                slideLayout.createParallelGroup(GroupLayout.Alignment.LEADING)
                        .addGap(0, 373, Short.MAX_VALUE)
        );
        slideLayout.setVerticalGroup(
                slideLayout.createParallelGroup(GroupLayout.Alignment.LEADING)
                        .addGap(0, 508, Short.MAX_VALUE)
        );

        panelBorder.setLayer(slide, JLayeredPane.DEFAULT_LAYER);

        GroupLayout panelBorderLayout = new GroupLayout(panelBorder);
        panelBorder.setLayout(panelBorderLayout);
        panelBorderLayout.setHorizontalGroup(
                panelBorderLayout.createParallelGroup(GroupLayout.Alignment.LEADING)
                        .addGroup(panelBorderLayout.createSequentialGroup()
                                .addContainerGap()
                                .addComponent(slide, GroupLayout.DEFAULT_SIZE, GroupLayout.DEFAULT_SIZE, Short.MAX_VALUE)
                                .addContainerGap())
        );
        panelBorderLayout.setVerticalGroup(
                panelBorderLayout.createParallelGroup(GroupLayout.Alignment.LEADING)
                        .addGroup(panelBorderLayout.createSequentialGroup()
                                .addContainerGap()
                                .addComponent(slide, GroupLayout.DEFAULT_SIZE, GroupLayout.DEFAULT_SIZE, Short.MAX_VALUE)
                                .addContainerGap())
        );

        panelGradiente.setLayer(panelBorder, JLayeredPane.DEFAULT_LAYER);

        GroupLayout panelGradienteLayout = new GroupLayout(panelGradiente);
        panelGradiente.setLayout(panelGradienteLayout);
        panelGradienteLayout.setHorizontalGroup(
                panelGradienteLayout.createParallelGroup(GroupLayout.Alignment.LEADING)
                        .addGroup(GroupLayout.Alignment.TRAILING, panelGradienteLayout.createSequentialGroup()
                                .addContainerGap(100, Short.MAX_VALUE)
                                .addComponent(panelBorder, GroupLayout.PREFERRED_SIZE, GroupLayout.DEFAULT_SIZE, GroupLayout.PREFERRED_SIZE)
                                .addContainerGap(100, Short.MAX_VALUE))
        );
        panelGradienteLayout.setVerticalGroup(
                panelGradienteLayout.createParallelGroup(GroupLayout.Alignment.LEADING)
                        .addGroup(GroupLayout.Alignment.TRAILING, panelGradienteLayout.createSequentialGroup()
                                .addContainerGap(100, Short.MAX_VALUE)
                                .addComponent(panelBorder, GroupLayout.PREFERRED_SIZE, GroupLayout.DEFAULT_SIZE, GroupLayout.PREFERRED_SIZE)
                                .addContainerGap(100, Short.MAX_VALUE))
        );

        getContentPane().setLayout(new GroupLayout(getContentPane()));
        GroupLayout layout = (GroupLayout) getContentPane().getLayout();
        layout.setHorizontalGroup(
                layout.createParallelGroup(GroupLayout.Alignment.LEADING)
                        .addComponent(panelGradiente, GroupLayout.DEFAULT_SIZE, GroupLayout.DEFAULT_SIZE, Short.MAX_VALUE)
        );
        layout.setVerticalGroup(
                layout.createParallelGroup(GroupLayout.Alignment.LEADING)
                        .addComponent(panelGradiente, GroupLayout.DEFAULT_SIZE, GroupLayout.DEFAULT_SIZE, Short.MAX_VALUE)
        );

        pack();
    }

    /**
     * Client application entry point for GUI startup.
     * Initializes Look & Feel and displays the main window.
     *
     * @param args command-line arguments (not used)
     */
    public static void main(String[] args) {
        try {
            for (UIManager.LookAndFeelInfo info : UIManager.getInstalledLookAndFeels()) {
                if ("Nimbus".equals(info.getName())) {
                    UIManager.setLookAndFeel(info.getClassName());
                    break;
                }
            }
        } catch (Exception ignored) {}

        EventQueue.invokeLater(() -> new MainWindow().setVisible(true));
    }
}
