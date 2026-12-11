"""Run a real Tk window against the C server. Optional Windows screenshot path."""
import pathlib
import socket
import subprocess
import sys
import time
import tkinter as tk
import tempfile

from integration import Peer, test_server
from client.app import TicTacToeApp


def exercise_gui(port, screenshot=None):
    directory = tempfile.TemporaryDirectory()
    session_path = pathlib.Path(directory.name) / 'session.json'
    app = TicTacToeApp(session_path)
    errors = []
    app.report_callback_exception = lambda *args: errors.append(args)
    peer = Peer(port)

    def wait(predicate):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            app.update()
            assert not errors, errors
            if predicate():
                return
            time.sleep(.02)
        raise AssertionError(f"GUI timeout: page={app.page}, state={app.connection_state}, notice={app.notice}")

    def click(row, column):
        canvas = app.canvas
        side = min(canvas.winfo_width(), canvas.winfo_height()) - 4
        left = (canvas.winfo_width() - side) / 2
        top = (canvas.winfo_height() - side) / 2
        canvas.event_generate("<Button-1>", x=int(left + (column + .5) * side / 10),
                              y=int(top + (row + .5) * side / 10))

    try:
        wait(lambda: app.winfo_viewable())
        assert app.page == "menu" and app.menu_play_button.cget("text") == "Play"
        assert app.client is None
        app.menu_play_button.invoke()
        wait(lambda: app.page == "login")
        for name, value in {"host":"127.0.0.1", "port":str(port), "name":"gui_a"}.items():
            app.form_vars[name].set(value)
        app.join_server_button.invoke()
        wait(lambda: app.page == "rooms" and len(app.rooms) == 5)
        assert app.connection_badge.cget("text") == "Online"
        app._join("Lobby1")
        wait(lambda: app.page == "game")
        app.ready_button.invoke()
        wait(lambda: app.game.self_ready)
        peer.request(7, "gui_b;" + "b" * 64, "GUEST_OK")
        peer.request(3, "Lobby1", "JOIN_OK")
        peer.request(5, "READY", "READY_OK")
        wait(lambda: app.game.can_move(9, 9))
        # Exercise optional oversized PNG-style images without writing user assets.
        app._images["X"] = tk.PhotoImage(master=app, width=512, height=512)
        app._images["X"].put("#168C83", to=(0, 0, 512, 512))
        app._piece_size = 0
        app._draw_board()
        assert app._piece_images["X"].width() <= app._piece_size
        app._images.clear()
        app._piece_size = 0
        app._draw_board()
        click(9, 9)
        click(9, 8)
        wait(lambda: app.game.board[9][9] == "X" and app.game.turn == "O")
        assert app.game.board[9][8] is None
        old_client = app.client
        with old_client._lock:
            old_client._socket.shutdown(socket.SHUT_RDWR)
        wait(lambda: app.connection_state == "reconnecting")
        assert app.connection_badge.cget("text") == "Reconnecting"
        wait(lambda: app.connection_state == "connected" and app.game.turn == "O")
        assert app.connection_badge.cget("text") == "Online"
        assert app.game.board[9][9] == "X"
        # Restart the entire GUI: read the saved identity and restore without a password.
        for callback in app.tk.call('after', 'info'):
            app.after_cancel(callback)
        app._close()
        app = TicTacToeApp(session_path)
        app.report_callback_exception = lambda *args: errors.append(args)
        app.menu_play_button.invoke()
        assert app.form_vars['name'].get() == 'gui_a'
        app.join_server_button.invoke()
        wait(lambda: app.page == 'game' and app.game.turn == 'O')
        assert app.game.board[9][9] == 'X'
        for column in (9, 8, 7, 6):
            peer.request(5, f"MOVE;8;{column}", "MOVE_OK")
            wait(lambda: app.game.can_move(9, column - 1))
            if column == 6 and screenshot:
                app.update()
                x, y = app.winfo_rootx(), app.winfo_rooty()
                width, height = app.winfo_width(), app.winfo_height()
                capture = (
                    "Add-Type -AssemblyName System.Drawing; "
                    f"$bmp = New-Object Drawing.Bitmap {width},{height}; "
                    "$g = [Drawing.Graphics]::FromImage($bmp); "
                    f"$g.CopyFromScreen({x},{y},0,0,$bmp.Size); "
                    f"$bmp.Save('{str(pathlib.Path(screenshot).resolve()).replace(chr(39), chr(39)*2)}'); "
                    "$g.Dispose(); $bmp.Dispose()"
                )
                subprocess.run(["powershell.exe", "-NoProfile", "-Command", capture],
                               check=True, creationflags=subprocess.CREATE_NO_WINDOW)
            click(9, column - 1)
            if column != 6:
                wait(lambda: app.game.turn == "O")
        wait(lambda: app._result_board is not None)
        assert app.page == "game" and app.canvas.find_withtag("winning-line")
        assert app.result_title.cget("text") == "You win!"
        wait(lambda: app.page == "rooms" and bool(app.game.result))
        assert app._result_board is None and app.canvas.animation_timer is None
        assert app.room_notice.cget("text") == "", "Result belongs on its card, not a stale room notice"
        app._join("Lobby2")
        wait(lambda: app.page == "game")
        app.leave_button.invoke()
        wait(lambda: app.page == "rooms")
        app._change_name()
        assert app.connection_badge.cget("text") == "Offline"
        assert app.page == "login" and not app.form_vars["name"].get()
        app.form_vars["name"].set("gui_b")
        app.join_server_button.invoke()
        wait(lambda: app.connection_state == "auth_error")
        assert app.connection_badge.cget("text") == "Offline"
        assert app.page == "login" and "NAME_IN_USE" in app.notice
        assert app.join_server_button.cget("state") == "normal"
        print("PASS: guest entry, rooms, ready, clicks, automatic/cold recovery, result, rejoin, leave, name conflict")
    finally:
        peer.close()
        app._close()
        directory.cleanup()


if __name__ == "__main__":
    with test_server(sys.argv[1]) as port:
        exercise_gui(port, sys.argv[2] if len(sys.argv) > 2 else None)
