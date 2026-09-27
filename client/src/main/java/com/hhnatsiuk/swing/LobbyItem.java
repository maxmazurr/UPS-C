package com.hhnatsiuk.swing;

import com.hhnatsiuk.model.Lobby;
import com.hhnatsiuk.model.UserStateStore;
import lombok.Getter;

import javax.swing.*;
import java.awt.*;
import java.awt.geom.RoundRectangle2D;

/**
 * Swing component representing a single lobby item in the lobby list.
 *
 * Displays lobby information such as name, players and current status,
 * and provides action buttons for joining, leaving and marking readiness.
 *
 * The visual state of the component is dynamically adjusted based on
 * the current user state and lobby state.
 *
 * This class is responsible only for rendering and UI interaction
 * and does not perform any networking or business logic.
 */
@Getter
public class LobbyItem extends JPanel {

    /**
     * Button used to join the lobby.
     */
    private final MyButton joinButton = new MyButton();

    /**
     * Button used to leave the lobby.
     */
    private final MyButton leaveButton = new MyButton();

    /**
     * Button used to mark the user as ready.
     */
    private final MyButton readyButton = new MyButton();

    /**
     * Corner radius used for rounded lobby item background.
     */
    private final int cornerRadius = 20;

    /**
     * Lobby data associated with this UI component.
     */
    private final Lobby lobby;

    /**
     * Creates a lobby item view for the given lobby.
     *
     * @param lobby lobby data to display
     */
    public LobbyItem(Lobby lobby) {
        this.lobby = lobby;
        setLayout(new BorderLayout());
        setOpaque(false);

        JLabel nameLabel = new JLabel(lobby.getName(), SwingConstants.CENTER);
        nameLabel.setFont(new Font("SansSerif", Font.BOLD, 18));
        nameLabel.setForeground(new Color(33, 37, 41));

        JPanel topPanel = new JPanel(new BorderLayout());
        topPanel.setBackground(Color.WHITE);
        topPanel.setBorder(BorderFactory.createEmptyBorder(10, 25, 5, 25));
        topPanel.add(nameLabel, BorderLayout.CENTER);

        boolean inGame = lobby.isInGame();
        JLabel statusLabel = new JLabel(inGame ? "PLAYING" : "WAITING", SwingConstants.RIGHT);
        statusLabel.setFont(new Font("SansSerif", Font.BOLD, 15));
        statusLabel.setForeground(inGame ? new Color(220, 53, 69) : new Color(40, 167, 69));

        JPanel statusPanel = new JPanel(new BorderLayout());
        statusPanel.setBackground(Color.WHITE);
        statusPanel.setBorder(BorderFactory.createEmptyBorder(0, 0, 0, 25));
        statusPanel.add(statusLabel, BorderLayout.CENTER);

        String player1 = lobby.getPlayers().size() > 0 ? lobby.getPlayers().get(0) : "—";
        String player2 = lobby.getPlayers().size() > 1 ? lobby.getPlayers().get(1) : "—";

        JLabel p1 = new JLabel("Player 1: " + player1);
        JLabel p2 = new JLabel("Player 2: " + player2);
        p1.setFont(new Font("SansSerif", Font.PLAIN, 15));
        p2.setFont(new Font("SansSerif", Font.PLAIN, 15));
        p1.setForeground(new Color(60, 60, 60));
        p2.setForeground(new Color(60, 60, 60));

        JPanel playerPanel = new JPanel();
        playerPanel.setLayout(new BoxLayout(playerPanel, BoxLayout.Y_AXIS));
        playerPanel.setBackground(Color.WHITE);
        playerPanel.setBorder(BorderFactory.createEmptyBorder(0, 25, 0, 25));
        playerPanel.add(p1);
        playerPanel.add(Box.createVerticalStrut(5));
        playerPanel.add(p2);

        setupJoinButton();
        setupLeaveButton();
        setupReadyButton();

        JPanel buttonPanel = new JPanel(new FlowLayout(FlowLayout.CENTER, 20, 10));
        buttonPanel.setBackground(Color.WHITE);
        buttonPanel.add(joinButton);
        buttonPanel.add(readyButton);
        buttonPanel.add(leaveButton);

        JPanel centerPanel = new JPanel(new BorderLayout());
        centerPanel.setBackground(Color.WHITE);
        centerPanel.add(playerPanel, BorderLayout.CENTER);
        centerPanel.add(statusPanel, BorderLayout.EAST);

        JPanel mainContent = new JPanel(new BorderLayout());
        mainContent.setBackground(Color.WHITE);
        mainContent.add(topPanel, BorderLayout.NORTH);
        mainContent.add(centerPanel, BorderLayout.CENTER);
        mainContent.add(buttonPanel, BorderLayout.SOUTH);
        mainContent.setBorder(BorderFactory.createEmptyBorder(5, 10, 5, 10));

        add(mainContent, BorderLayout.CENTER);
        setBorder(BorderFactory.createEmptyBorder(3, 15, 3, 15));
    }

    /**
     * Configures the appearance of the join button.
     */
    private void setupJoinButton() {
        joinButton.setText("Join");
        joinButton.setPreferredSize(new Dimension(75, 30));
        joinButton.setFont(new Font("SansSerif", Font.BOLD, 14));
        joinButton.setForeground(Color.WHITE);
        joinButton.setColor(new Color(40, 167, 69));
        joinButton.setColorOver(new Color(48, 194, 81));
        joinButton.setColorClick(new Color(33, 136, 56));
        joinButton.setBackground(joinButton.getColor());
        joinButton.setBorder(BorderFactory.createLineBorder(new Color(33, 136, 56), 2, true));
    }

    /**
     * Configures the appearance of the leave button.
     */
    private void setupLeaveButton() {
        leaveButton.setText("Leave");
        leaveButton.setPreferredSize(new Dimension(75, 30));
        leaveButton.setFont(new Font("SansSerif", Font.BOLD, 14));
        leaveButton.setForeground(Color.WHITE);
        leaveButton.setColor(new Color(220, 53, 69));
        leaveButton.setColorOver(new Color(235, 77, 92));
        leaveButton.setColorClick(new Color(200, 35, 51));
        leaveButton.setBackground(leaveButton.getColor());
        leaveButton.setBorder(BorderFactory.createLineBorder(new Color(200, 35, 51), 2, true));
    }

    /**
     * Configures the appearance of the ready button.
     */
    private void setupReadyButton() {
        readyButton.setText("Ready");
        readyButton.setPreferredSize(new Dimension(90, 30));
        readyButton.setFont(new Font("SansSerif", Font.BOLD, 14));
        readyButton.setForeground(Color.WHITE);
        readyButton.setColor(new Color(0, 123, 255));
        readyButton.setColorOver(new Color(51, 153, 255));
        readyButton.setColorClick(new Color(0, 105, 217));
        readyButton.setBackground(readyButton.getColor());
        readyButton.setBorder(BorderFactory.createLineBorder(new Color(0, 92, 179), 2, true));
    }

    /**
     * Applies current user and lobby state to update button visibility
     * and readiness indication.
     */
    public void applyUserState() {

        boolean iAmHere = UserStateStore.isInLobby(lobby.getName());
        boolean fullLobby = lobby.getPlayers().size() == 2;
        boolean gameStarted = lobby.isInGame();
        boolean ready = UserStateStore.isReady();

        if (!iAmHere) {
            joinButton.setVisible(true);
            readyButton.setVisible(false);
            leaveButton.setVisible(false);
            return;
        }

        joinButton.setVisible(false);
        leaveButton.setVisible(true);

        readyButton.setVisible(fullLobby && !gameStarted);

        if (ready) {
            readyButton.setText("READY");
            readyButton.setBackground(new Color(40, 167, 69));
        } else {
            readyButton.setText("Ready");
            readyButton.setBackground(new Color(0, 123, 255));
        }
    }

    /**
     * Paints the rounded background and border of the lobby item.
     *
     * @param g graphics context
     */
    @Override
    protected void paintComponent(Graphics g) {
        super.paintComponent(g);
        Graphics2D g2 = (Graphics2D) g.create();
        g2.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);

        int width = getWidth();
        int height = getHeight();
        int offset = 2;
        int drawW = width - 2 * offset;
        int drawH = height - 2 * offset;

        g2.setColor(Color.WHITE);
        g2.fill(new RoundRectangle2D.Double(
                offset, offset, drawW, drawH, cornerRadius, cornerRadius
        ));

        g2.setStroke(new BasicStroke(2.5f));
        g2.setColor(new Color(76, 181, 195));
        g2.draw(new RoundRectangle2D.Double(
                offset, offset, drawW, drawH, cornerRadius, cornerRadius
        ));

        g2.dispose();
    }
}
