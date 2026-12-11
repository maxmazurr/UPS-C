"""Measure actual process CPU and verify idle/hidden animation cancellation."""
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from client.preview import PaperPreview


def sample(app, seconds=3):
    started, cpu = time.monotonic(), time.process_time()
    app.after(int(seconds * 1000), app.quit)
    app.mainloop()
    return round(100 * (time.process_time() - cpu) / (time.monotonic() - started), 2)


if __name__ == "__main__":
    app = PaperPreview(start_page="game")
    app.title("CPU check · closes automatically")
    app.motion_control.configure(state="disabled")
    app.ready_button.configure(state="disabled")
    app.leave_button.configure(state="disabled")
    app.canvas.unbind("<Button-1>")
    app.canvas.unbind("<Motion>")
    errors = []
    app.report_callback_exception = lambda *args: errors.append(str(args[1]))
    try:
        app.update()
        sample(app, 1)  # Let initial window mapping/DPI/titlebar work settle.
        idle = sample(app)
        assert app.canvas.animation_timer is None, (app.canvas.motion, app.canvas._drawing, app.state())
        for row in range(10):
            for column in range(10):
                app.game.board[row][column] = "X" if (row + column) % 2 else "O"
        app._draw_board()
        app.canvas.set_motion("Off")
        sample(app, 1)
        disabled = sample(app)
        assert app.canvas.animation_timer is None
        app.canvas.set_motion("Always")
        sample(app, 1)  # Cache the four poses before measuring their playback.
        boiling = sample(app)
        assert app.canvas.animation_timer is not None, (app.canvas.motion, len(app.canvas._pieces), app.state())
        # Static paper and piece IDs must survive every boil frame.
        items = app.canvas.find_all()
        def visible_coordinates():
            # Boil poses are separate cached images at the same place.
            return tuple((app.canvas.coords(i), app.canvas.itemcget(i, "image"))
                         for i in app.canvas.find_withtag("piece")
                         if app.canvas.itemcget(i, "state") != "hidden")
        coords = visible_coordinates()
        sample(app, .3)
        assert app.canvas.find_all() == items
        assert visible_coordinates() != coords
        app.iconify()
        app.update()
        assert app.canvas.animation_timer is None
        hidden = sample(app, 1)
        assert not errors, errors
        print(json.dumps({"cpu_percent_of_one_core": {
            "idle_preview": idle, "boiling_100_marks": boiling,
            "minimized": hidden, "motion_off_100_marks": disabled},
            "canvas_items_100_marks": len(items), "errors": errors}, indent=2))
    finally:
        app._close()
        assert not errors, errors
