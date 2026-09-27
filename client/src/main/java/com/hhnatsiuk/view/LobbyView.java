package com.hhnatsiuk.view;

import com.hhnatsiuk.model.Lobby;
import com.hhnatsiuk.swing.LobbyItem;
import lombok.Getter;

import javax.swing.*;
import java.awt.*;
import java.util.ArrayList;
import java.util.List;

/**
 * Swing view representing the lobby selection screen.
 *
 * Displays a scrollable list of available game lobbies received
 * from the server and provides visual representation of lobby state
 * and player participation.
 *
 * This class is responsible only for rendering lobby data and UI
 * updates and does not contain any networking or game logic.
 */
@Getter
public class LobbyView extends JPanel {

    private final JPanel lobbyListPanel = new JPanel();
    private final List<LobbyItem> lobbyItems = new ArrayList<>();

    public LobbyView() {
        setLayout(new BorderLayout());
        setBackground(Color.WHITE);

        JLabel title = new JLabel("Available Lobbies", SwingConstants.CENTER);
        title.setFont(new Font("SansSerif", Font.BOLD, 26));
        title.setBorder(BorderFactory.createEmptyBorder(10, 0, 10, 0));
        add(title, BorderLayout.NORTH);

        lobbyListPanel.setLayout(new BoxLayout(lobbyListPanel, BoxLayout.Y_AXIS));
        lobbyListPanel.setBackground(Color.WHITE);

        JScrollPane scrollPane = new JScrollPane(lobbyListPanel);
        scrollPane.setBorder(BorderFactory.createEmptyBorder());

        scrollPane.setVerticalScrollBar(new com.hhnatsiuk.swing.scrollbar.ScrollBarCustom());
        scrollPane.setHorizontalScrollBarPolicy(ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);

        scrollPane.getVerticalScrollBar().setUnitIncrement(16);

        add(scrollPane, BorderLayout.CENTER);
    }

    /**
     * Updates the displayed list of lobbies based on server data.
     *
     * @param lobbies list of lobbies received from the server
     */
    public void updateLobbyList(List<Lobby> lobbies) {
        lobbyListPanel.removeAll();
        lobbyItems.clear();

        for (Lobby lobby : lobbies) {
            LobbyItem item = new LobbyItem(lobby);
            item.applyUserState();
            item.setMaximumSize(new Dimension(Integer.MAX_VALUE, 150));

            lobbyListPanel.add(item);
            lobbyListPanel.add(Box.createVerticalStrut(10));
            lobbyItems.add(item);
        }

        lobbyListPanel.revalidate();
        lobbyListPanel.repaint();
    }

    /**
     * Finds a lobby item by its lobby name.
     *
     * @param name lobby name
     * @return corresponding lobby item or null if not found
     */
    public LobbyItem getLobbyItemByName(String name) {
        for (LobbyItem item : lobbyItems) {
            if (item.getLobby().getName().equals(name)) {
                return item;
            }
        }
        return null;
    }
}
