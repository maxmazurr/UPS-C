"""Run a real Tk window against the C++ server. Optional Windows screenshot path."""
import pathlib
import socket
import subprocess
import sys
import time
import tkinter as tk

from integration import Peer, test_server
from client.app import TicTacToeApp


def exercise_gui(port, screenshot=None):
    app = TicTacToeApp()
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
        for name, value in {"host":"127.0.0.1", "port":str(port), "login":"gui_a",
                            "password":"test-only", "display_name":"GUI Player"}.items():
            app.form_vars[name].set(value)
        app.register_button.invoke()
        wait(lambda: app.page == "rooms" and len(app.rooms) == 5)
        app._join("Lobby1")
        wait(lambda: app.page == "game")
        app.ready_button.invoke()
        wait(lambda: app.game.self_ready)
        peer.request(0, "gui_b;test-only;Opponent", "REGISTER_OK")
        peer.request(1, "gui_b;test-only", "LOGIN_OK")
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
        wait(lambda: app.connection_state == "connected" and app.game.turn == "O")
        assert app.game.board[9][9] == "X"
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
        wait(lambda: app.page == "rooms" and bool(app.game.result))
        assert app.game.result in app.room_notice.cget("text")
        app._join("Lobby2")
        wait(lambda: app.page == "game")
        app.leave_button.invoke()
        wait(lambda: app.page == "rooms")
        app._change_account()
        assert app.page == "login" and not app.form_vars["password"].get()
        app.form_vars["login"].set("missing_account")
        app.form_vars["password"].set("test-only")
        app.login_button.invoke()
        wait(lambda: app.connection_state == "auth_error")
        assert app.page == "login" and "USER_NOT_FOUND" in app.notice
        assert app.login_button.cget("state") == "normal"
        print("PASS: GUI registration, rooms, ready, clicks, recovery, result, rejoin, leave, logout")
    finally:
        peer.close()
        app._close()


if __name__ == "__main__":
    with test_server(sys.argv[1]) as port:
        exercise_gui(port, sys.argv[2] if len(sys.argv) > 2 else None)
