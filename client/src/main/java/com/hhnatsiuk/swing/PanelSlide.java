package com.hhnatsiuk.swing;

import lombok.Getter;
import lombok.Setter;

import javax.swing.*;
import java.awt.*;
import java.awt.event.ActionEvent;
import java.awt.event.ActionListener;
import java.util.ArrayList;
import java.util.List;

/**
 * Swing panel providing animated sliding transitions between multiple components.
 *
 * Manages a list of child components and allows switching between them
 * using a horizontal slide animation. This component is typically used
 * as a container for switching between different application views
 * such as login, registration, lobby and game screens.
 *
 * This class handles only visual transitions and layout management
 * and does not contain any application or business logic.
 */
@Getter
@Setter
public class PanelSlide extends JPanel {

    /**
     * Animation step size controlling slide speed.
     */
    private int animate = 1;

    /**
     * Swing timer driving the slide animation.
     */
    private Timer timer;

    /**
     * Currently visible component.
     */
    private Component component1;

    /**
     * Component being animated into view.
     */
    private Component component2;

    /**
     * List of all managed components.
     */
    private final List<Component> list = new ArrayList<>();

    /**
     * Index of the currently displayed component.
     */
    private int currentShowing;

    /**
     * Direction of the slide animation.
     * True for right-to-left, false for left-to-right.
     */
    private boolean animateRight;

    /**
     * Creates the panel and initializes animation timer.
     */
    public PanelSlide() {
        initComponents();
        timer = new Timer(0, new ActionListener() {
            @Override
            public void actionPerformed(ActionEvent ae) {
                animate();
            }
        });
    }

    /**
     * Initializes the panel with a set of components.
     * The first component is shown by default.
     *
     * @param components components to be managed by the panel
     */
    public void init(Component... components) {
        if (components.length > 0) {
            for (Component c : components) {
                list.add(c);
                c.setSize(getSize());
                c.setVisible(false);
                this.add(c);
            }
            Component show = list.get(0);
            show.setVisible(true);
            show.setLocation(0, 0);
        }
    }

    /**
     * Slides to the component at the specified index.
     *
     * @param index index of the component to display
     */
    public void show(int index) {
        if (!timer.isRunning()) {
            if (list.size() >= 2 && index < list.size() && index != currentShowing) {
                component2 = list.get(index);
                component1 = list.get(currentShowing);
                animateRight = index < currentShowing;
                currentShowing = index;
                component2.setVisible(true);
                if (animateRight) {
                    component2.setLocation(-component2.getWidth(), 0);
                } else {
                    component2.setLocation(getWidth(), 0);
                }
                timer.start();
            }
        }
    }

    /**
     * Performs a single animation step for sliding transition.
     */
    private void animate() {
        if (animateRight) {
            if (component2.getLocation().x < 0) {
                component2.setLocation(component2.getLocation().x + animate, 0);
                component1.setLocation(component1.getLocation().x + animate, 0);
            } else {
                component2.setLocation(0, 0);
                timer.stop();
                component1.setVisible(true);
            }
        } else {
            if (component2.getLocation().x > 0) {
                component2.setLocation(component2.getLocation().x - animate, 0);
                component1.setLocation(component1.getLocation().x - animate, 0);
            } else {
                component2.setLocation(0, 0);
                timer.stop();
                component1.setVisible(true);
            }
        }
    }

    /**
     * Initializes the panel layout.
     */
    private void initComponents() {
        GroupLayout layout = new GroupLayout(this);
        this.setLayout(layout);
        layout.setHorizontalGroup(
                layout.createParallelGroup(GroupLayout.Alignment.LEADING)
                        .addGap(0, 626, Short.MAX_VALUE)
        );
        layout.setVerticalGroup(
                layout.createParallelGroup(GroupLayout.Alignment.LEADING)
                        .addGap(0, 454, Short.MAX_VALUE)
        );
    }
}
