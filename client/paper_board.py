"""Cached generated notebook paper and event-driven pencil strokes.

File: client/paper_board.py
Author: Maksym Mazur
Project: KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
"""
from __future__ import annotations

from functools import lru_cache
import math
import random
import time
import tkinter as tk

from PIL import Image, ImageDraw, ImageFilter, ImageTk, ImageChops

from .paper_ui import GRID, PAPER, RED_INK, assets_for

GRAPHITE = "#304F6B"
MOTION_MODES = ("On move", "Always", "Off")
DRAW_FRAME_MS = 16  # only while a stroke or winning line is drawn; idle boiling stays at 200 ms
# Prime variant count keeps every 3x3 neighborhood visually distinct while capping cached Tk images.
MARK_VARIANTS = 11
LAST_MOVE_WASH = {"X": "#F4E2DE", "O": "#E1E9F0"}
# Ink body, the softer dust around it and the darker pressure line in its middle.
INKS = {"X": (RED_INK, "#D9A9A2", "#7A2A24"), "O": (GRAPHITE, "#A9B6C0", "#1C344A"),
        "win": ("#171717", "#8F8E8A", "#000000")}
_GRAIN_TILE: Image.Image | None = None
_GRAIN_LUT = [140 + v * 115 // 255 for v in range(256)]
_DUST_LUT = [v * 45 // 100 for v in range(256)]
_CORE_LUT = [v * 55 // 100 for v in range(256)]


def _ease(progress):
    """Pencil pressure: a stroke starts and lands gently instead of moving at constant speed."""
    progress = max(0.0, min(1.0, progress))
    return progress * progress * (3 - 2 * progress)


@lru_cache(maxsize=256)
def mark_strokes(symbol, seed, pose=0):
    """Pen paths of one hand-drawn mark in cell units around 0, as (x, y, pressure).

    The seed fixes the mark's character; other poses only nudge it smoothly, so
    the line boils like a redrawn frame instead of jittering point by point.
    """
    shape, nudge = random.Random(seed), random.Random(seed * 7919 + pose)

    def vary(amount):
        """Small shift for the other poses; pose 0 stays exact."""
        return nudge.uniform(-amount, amount) if pose else 0.0

    angle, tilt = shape.uniform(-.07, .07) + vary(.015), shape.uniform(-.05, .05)
    paths = []
    if symbol == "X":
        for (x1, y1, x2, y2), hook in (((-.27, -.29, .28, .29), 1), ((.28, -.28, -.29, .28), -1)):
            x1, y1 = x1 + shape.uniform(-.03, .02) + vary(.01), y1 + shape.uniform(-.03, .02) + vary(.01)
            x2, y2 = x2 + shape.uniform(-.02, .03) + vary(.01), y2 + shape.uniform(-.02, .03) + vary(.01)
            bow = shape.uniform(-.04, .04) + vary(.012)
            dx, dy = x2 - x1, y2 - y1
            length = math.hypot(dx, dy)
            nx, ny = -dy / length, dx / length
            path = []
            for index in range(29):
                t = index / 28
                # A slight bow and a tiny lift-off flick read as a hand, not a ruler.
                bend = bow * math.sin(math.pi * t) + hook * .035 * max(0.0, (t - .84) / .16) ** 2
                pressure = .18 + .82 * math.sin(math.pi * min(1.0, .1 + t * .95)) ** .6
                path.append((x1 + dx * t + nx * bend, y1 + dy * t + ny * bend, pressure))
            paths.append(path)
    else:
        start, turns = shape.uniform(-2.0, -1.5) + vary(.04), shape.uniform(1.08, 1.15)
        rx = .262 + shape.uniform(-.012, .012) + vary(.006)
        ry = .29 + shape.uniform(-.012, .012) + vary(.006)
        drift, lobe = shape.uniform(-.13, -.07), shape.uniform(0, math.tau) + vary(.5)
        path = []
        for index in range(81):
            t = index / 80
            # Counter-clockwise like most hands; the tail ends just inside the start.
            a = start - t * turns * math.tau
            radius = 1 + .05 * math.sin(2 * a + lobe) + drift * t ** 3
            pressure = min(1.0, .25 + t * 6) ** .7 * (1 - .65 * max(0.0, (t - .8) / .2))
            path.append((math.cos(a) * rx * radius, math.sin(a) * ry * radius, pressure))
        paths.append(path)
    cos, sin = math.cos(angle), math.sin(angle)
    return tuple(tuple((x * cos - y * sin + y * tilt, x * sin + y * cos, p) for x, y, p in path) for path in paths)


def _graphite_grain(width, height):
    """Pencil grain in the given size, tiled from one 128x128 image."""
    global _GRAIN_TILE
    if _GRAIN_TILE is None:
        noise = Image.frombytes("L", (128, 128), random.Random(5).randbytes(128 * 128))
        _GRAIN_TILE = noise.filter(ImageFilter.BoxBlur(.8)).point(_GRAIN_LUT)
    if width <= 128 and height <= 128:
        return _GRAIN_TILE.crop((0, 0, width, height))
    tiled = Image.new("L", (width, height))
    for y in range(0, height, 128):
        for x in range(0, width, 128):
            tiled.paste(_GRAIN_TILE, (x, y))
    return tiled


def ink_image(paths, size, colors, width, progress=1.0, opacity=1.0, supersample=3):
    """Antialiased, tapered pencil ink as an RGBA image.

    Tk Canvas lines are aliased on Windows, so marks are drawn here instead.
    paths hold pixel-space (x, y, pressure) points; progress reveals them in order.
    """
    if progress <= 0 or opacity <= 0:
        return Image.new("RGBA", size)
    scale = supersample
    mask = Image.new("L", (size[0] * scale, size[1] * scale))
    core = mask.copy()
    draw, draw_core = ImageDraw.Draw(mask), ImageDraw.Draw(core)
    for index, path in enumerate(paths):
        fraction = max(0.0, min(1.0, progress * len(paths) - index))
        if fraction <= 0:
            break
        end = fraction * (len(path) - 1)
        whole = int(end)
        points = list(path[:whole + 1])
        if whole < len(path) - 1:
            (x0, y0, p0), (x1, y1, p1) = path[whole], path[whole + 1]
            part = end - whole
            points.append((x0 + (x1 - x0) * part, y0 + (y1 - y0) * part, p0 + (p1 - p0) * part))
        previous = None
        for x, y, pressure in points:
            # Width follows pressure; round dabs at every point keep the taper smooth.
            radius = max(.6, width * pressure * scale / 2)
            x, y = x * scale, y * scale
            inner = radius * .42 * pressure
            if previous is not None:
                draw.line((*previous, x, y), fill=255, width=max(1, round(radius * 2)))
                draw_core.line((*previous, x, y), fill=255, width=max(1, round(inner * 2)))
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=255)
            draw_core.ellipse((x - inner, y - inner, x + inner, y + inner), fill=255)
            previous = x, y
    grain = _graphite_grain(*size)
    mask = ImageChops.multiply(mask.resize(size, Image.Resampling.BOX), grain)
    core = ImageChops.multiply(core.resize(size, Image.Resampling.BOX), grain)
    if opacity < 1:
        opacity_lut = [round(v * opacity) for v in range(256)]
        mask = mask.point(opacity_lut)
        core = core.point(opacity_lut)
    ink, dust, pressed = colors
    image = Image.new("RGBA", size, dust)
    image.putalpha(mask.filter(ImageFilter.GaussianBlur(max(.7, width * .3))).point(_DUST_LUT))
    for color, alpha in ((ink, mask), (pressed, core.point(_CORE_LUT))):
        layer = Image.new("RGBA", size, color)
        layer.putalpha(alpha)
        image.alpha_composite(layer)
    return image


def mark_image(symbol, cell, seed, pose=0, progress=1.0, opacity=1.0):
    """One X or O for a cell of `cell` pixels, drawn on a transparent square."""
    side = max(1, math.ceil(cell))
    paths = [[(x * cell + side / 2, y * cell + side / 2, p) for x, y, p in path]
             for path in mark_strokes(symbol, seed, pose)]
    return ink_image(paths, (side, side), INKS[symbol], max(2.0, cell * .072), progress, opacity)


def winning_segment(board):
    """Find a completed straight run; callers show it only after a result."""
    for row in range(10):
        for column in range(10):
            symbol = board[row][column]
            if symbol not in ("X", "O"):
                continue
            for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
                pr, pc = row - dr, column - dc
                if 0 <= pr < 10 and 0 <= pc < 10 and board[pr][pc] == symbol:
                    continue
                r, c, count = row, column, 0
                while 0 <= r < 10 and 0 <= c < 10 and board[r][c] == symbol:
                    count += 1
                    r, c = r + dr, c + dc
                if count >= 5:
                    return (row, column), (r - dr, c - dc)
    return None


class PaperBoard(tk.Canvas):
    """Canvas with the paper, the grid and the drawn marks.

    It only shows a position; rules are checked by the model and the server.
    """

    def __init__(self, master, **kwargs):
        """Create an empty canvas; the first render() draws the paper."""
        super().__init__(master, bg=PAPER, highlightthickness=0, **kwargs)
        self._timer_owner = self.winfo_toplevel()
        self.animation_timer: str | None = None
        self.motion = MOTION_MODES[0]
        self._size = None
        self._board = None
        self._images = None
        self._pieces = {}  # drawn cell -> symbol; optional PNG pieces are not listed
        self._pose_cache = set()
        self._ink = {}  # finished mark photos for the current cell size
        self._drawing_photo = None
        self._drawing = None
        self._last_piece = None
        self._last_move = None
        self._boil_until = 0.0
        self._pose = 0
        self._hover = None
        self._winning = None
        self._win_drawing = None
        self._win_points = ()
        self._win_box = None
        self._win_width = 0.0
        self._win_full = None
        self._win_photo = None
        self.bind("<Unmap>", lambda event: self.pause())
        self.bind("<Map>", lambda event: self._wake())
        self.bind("<Destroy>", lambda event: self.pause())

    def geometry(self):
        """Left edge, top edge and cell size of the grid in pixels."""
        width, height = max(1, self.winfo_width()), max(1, self.winfo_height())
        side = min(width, height) - 4
        return (width - side) / 2, (height - side) / 2, side / 10

    def cell_at(self, x, y):
        """Row and column under the mouse, or None outside the grid."""
        left, top, cell = self.geometry()
        if cell <= 0 or not (left <= x < left + cell * 10 and top <= y < top + cell * 10):
            return None
        return int((y - top) / cell), int((x - left) / cell)

    def _paper(self):
        """Draw the paper and the grid lines."""
        width, height = self.winfo_width(), self.winfo_height()
        self._paper_photo = assets_for(self).photo("paper", width, height)
        self.create_image(0, 0, image=self._paper_photo, anchor="nw", tags="paper")
        left, top, cell = self.geometry()
        for index in range(11):
            offset = index * cell
            color = "#B7D0E2" if index in (0, 5, 10) else GRID
            self.create_line(left + offset, top, left + offset, top + cell * 10,
                             fill=color, tags="paper")
            self.create_line(left, top + offset, left + cell * 10, top + offset,
                             fill=color, tags="paper")

    @staticmethod
    def _seed(key, symbol):
        """Pick one of the prepared shapes so that neighboring marks differ."""
        variant = (key[0] * 5 + key[1] * 3) % MARK_VARIANTS
        return variant * 103 + (1 if symbol == "X" else 7)

    def _cell_center(self, key):
        """Canvas coordinates of the middle of a cell."""
        left, top, cell = self.geometry()
        return left + (key[1] + .5) * cell, top + (key[0] + .5) * cell

    def _mark_photo(self, key, pose=0, progress=1.0, opacity=1.0, symbol=None):
        """Image of one mark for the current cell size."""
        # Finished marks share the bounded hand-drawn variant pool; partial frames are transient.
        symbol = symbol or self._pieces[key]
        seed = self._seed(key, symbol)
        cache_key = symbol, seed, pose, opacity
        photo = self._ink.get(cache_key) if progress >= 1 else None
        if photo is None:
            image = mark_image(symbol, self.geometry()[2], seed, pose, progress, opacity)
            photo = ImageTk.PhotoImage(image, master=self)
            if progress >= 1:
                self._ink[cache_key] = photo
        return photo

    def _place_pose(self, key, pose, state="normal"):
        """Put one variant of a mark on the canvas."""
        tag = f"piece-{key[0]}-{key[1]}"
        self.create_image(*self._cell_center(key), image=self._mark_photo(key, pose), state=state,
                          tags=("piece", "pencil", tag, f"pose-{pose}", f"{tag}-pose-{pose}"))

    def _create_piece(self, key, symbol, images):
        """Add a mark: an optional PNG picture, otherwise a pencil drawing."""
        image = images.get(symbol)
        if image is not None:
            self.create_image(*self._cell_center(key), image=image,
                              tags=("piece", f"piece-{key[0]}-{key[1]}"))
            return
        self._pieces[key] = symbol
        self._place_pose(key, 0)

    def _cache_poses(self, key):
        """Prepare the other variants of a mark, hidden until the animation needs them."""
        if key in self._pose_cache or key not in self._pieces:
            return
        for pose in range(1, 4):
            self._place_pose(key, pose, state="hidden")
        self._pose_cache.add(key)

    def _paint(self, key, progress=1.0):
        """Show a mark drawn only up to the given progress."""
        if key not in self._pieces:
            return
        # Keep the partial frame alive while Tk shows it.
        self._drawing_photo = self._mark_photo(key, 0, progress)
        self.itemconfigure(f"piece-{key[0]}-{key[1]}-pose-0", image=self._drawing_photo)

    def render(self, board, images=None, *, animate=True, finished=False):
        """Show a position and redraw only the cells that changed.

        A single new mark is drawn with an animation; finished adds the winning line.
        """
        images = images or {}
        size = self.winfo_width(), self.winfo_height()
        if min(size) <= 4:
            return
        cells = tuple(tuple(row) for row in board)
        image_key = tuple(images.items())
        rebuild = self._size != size or self._images != image_key
        winning = winning_segment(cells) if finished else None
        if not rebuild and cells == self._board and winning == self._winning:
            return
        previous = self._board
        if rebuild:
            self.pause()
            self.delete("all")
            self._pieces.clear()
            self._pose_cache.clear()
            self._ink.clear()
            self._hover = None
            self._last_piece = None
            self._paper()
        changed = [(r, c) for r in range(10) for c in range(10)
                   if rebuild or previous is None or cells[r][c] != previous[r][c]]
        if changed:
            self.pause()
            self.preview(None)
        added = []
        for key in changed:
            row, column = key
            self.delete(f"piece-{row}-{column}")
            self._pieces.pop(key, None)
            self._pose_cache.discard(key)
            if cells[row][column]:
                self._create_piece(key, cells[row][column], images)
                if previous is not None and previous[row][column] is None:
                    added.append(key)
        self._board, self._size, self._images = cells, size, image_key
        if len(added) == 1:
            self._last_move = added[0]
        elif added or (self._last_move and not cells[self._last_move[0]][self._last_move[1]]):
            self._last_move = None
        if rebuild or changed:
            self._mark_last_move()
        if animate and not rebuild and len(changed) == 1 and len(added) == 1 and self.motion != "Off":
            key = added[0]
            self._last_piece = key
            if key in self._pieces:
                self._drawing = key, time.monotonic()
                self._boil_until = time.monotonic() + 1.55
                self._paint(key, progress=0)
        if rebuild or winning != self._winning:
            self._winning = winning
            self.delete("winning-line")
            self._win_points = ()
            self._win_full = self._win_photo = None
            if winning:
                (r1, c1), (r2, c2) = winning
                left, top, cell = self.geometry()
                dx, dy = c2 - c1, r2 - r1
                length = math.hypot(dx, dy)
                x1, y1 = left + (c1 + .5 - dx / length * .3) * cell, top + (r1 + .5 - dy / length * .3) * cell
                x2, y2 = left + (c2 + .5 + dx / length * .3) * cell, top + (r2 + .5 + dy / length * .3) * cell
                # One confident pen stroke: pressed in the middle, lifting at both ends.
                self._win_points = tuple((x1 + (x2 - x1) * i / 24,
                                           y1 + (y2 - y1) * i / 24 + math.sin(i * 1.7) * .45,
                                           .55 + .45 * math.sin(math.pi * min(1.0, .08 + i / 24 * .9)) ** .4)
                                          for i in range(25))
                self._win_width = max(3.2, cell * .095)
                pad = self._win_width + 3
                box_left = math.floor(min(x1, x2) - pad)
                box_top = math.floor(min(y1, y2) - pad)
                self._win_box = (box_left, box_top, math.ceil(max(x1, x2) + pad) - box_left,
                                 math.ceil(max(y1, y2) + pad) - box_top)
                self.create_image(box_left, box_top, anchor="nw", state="hidden", tags="winning-line")
                if animate and not rebuild and self.motion != "Off":
                    self._win_drawing = time.monotonic() + (.32 if self._drawing else 0)
                    self._boil_until = 0
                    self._paint_win(0)
                else:
                    self._paint_win(1)
        self._wake()

    def _mark_last_move(self):
        """Highlight the cell of the latest move."""
        # A faint wash in the mover's ink makes the latest move easy to find on 10x10.
        self.delete("last-move")
        if self._last_move is None:
            return
        row, column = self._last_move
        left, top, cell = self.geometry()
        x, y, inset = left + column * cell, top + row * cell, max(2, cell * .07)
        self.create_rectangle(x + inset, y + inset, x + cell - inset, y + cell - inset, outline="",
                              fill=LAST_MOVE_WASH.get(self._board[row][column], "#EFEFEC"), tags="last-move")
        self.tag_lower("last-move", "piece")

    def _win_image(self, progress=1.0):
        """Winning line drawn up to the given progress."""
        left, top, width, height = self._win_box
        path = [(x - left, y - top, pressure) for x, y, pressure in self._win_points]
        # 2x supersampling is enough for a thick stroke and keeps per-frame cost low.
        return ink_image([path], (width, height), INKS["win"], self._win_width, progress, supersample=2)

    def _paint_win(self, progress):
        """Show the winning line up to the given progress; zero hides it."""
        if not self._win_points:
            return
        progress = max(0, min(1, progress))
        if progress >= 1 and self._win_full is not None:
            self._win_photo = self._win_full
        elif progress > 0:
            self._win_photo = ImageTk.PhotoImage(self._win_image(progress), master=self)
            if progress >= 1:
                self._win_full = self._win_photo
        for item in self.find_withtag("winning-line"):
            if progress > 0:
                self.itemconfigure(item, image=self._win_photo, state="normal")
            else:
                self.itemconfigure(item, state="hidden")

    def _wake(self):
        """Plan the next animation frame if there is anything to animate."""
        if self.animation_timer is None and self.winfo_viewable() and self.motion != "Off":
            if self._drawing or self._win_drawing is not None or self._pieces and (self.motion == "Always" or
                                                   time.monotonic() < self._boil_until):
                drawing = self._drawing or self._win_drawing is not None
                self.animation_timer = self._timer_owner.after(DRAW_FRAME_MS if drawing else 200, self._frame)

    def _frame(self):
        """One animation step: a new mark, a change of variants, or the winning line."""
        self.animation_timer = None
        if not self.winfo_viewable() or self.motion == "Off":
            self.pause()
            return
        now = time.monotonic()
        if self._drawing:
            key, started = self._drawing
            progress = min(1.0, (now - started) / .32)
            self._paint(key, progress=_ease(progress))
            if progress >= 1:
                self._drawing = None
        elif self._win_drawing is None:
            old_pose = self._pose
            self._pose = (self._pose + 1) % 4
            if self.motion == "Always":
                # ponytail: the first Always frame renders every pose (~160 ms for 100 marks);
                # spread it over frames if that one-time pause ever matters.
                for key in self._pieces:
                    self._cache_poses(key)
                # Tk switches whole cached pose groups: just two calls per boil frame.
                self.itemconfigure(f"pose-{old_pose}", state="hidden")
                self.itemconfigure(f"pose-{self._pose}", state="normal")
            elif self._last_piece in self._pieces:
                self._cache_poses(self._last_piece)
                tag = f"piece-{self._last_piece[0]}-{self._last_piece[1]}"
                self.itemconfigure(f"{tag}-pose-{old_pose}", state="hidden")
                self.itemconfigure(f"{tag}-pose-{self._pose}", state="normal")
        if self._win_drawing is not None:
            progress = min(1, (now - self._win_drawing) / .5)
            self._paint_win(_ease(progress))
            if progress >= 1:
                self._win_drawing = None
        self._wake()

    def pause(self):
        """Stop the animations and show all marks finished."""
        if self.animation_timer is not None:
            self._timer_owner.after_cancel(self.animation_timer)
            self.animation_timer = None
        if self.winfo_exists():
            self._paint_win(1)
            if self._drawing:
                key, _ = self._drawing
                if key in self._pieces:
                    self._paint(key)
            self.itemconfigure("pencil", state="hidden")
            self.itemconfigure("pose-0", state="normal")
        self._pose = 0
        self._drawing = None
        self._win_drawing = None
        self._boil_until = 0.0

    def set_motion(self, mode):
        """Choose when marks move: after a move, always or never."""
        self.pause()
        self.motion = mode if mode in MOTION_MODES else MOTION_MODES[0]
        self._wake()

    def preview(self, key, symbol=None):
        """Sketch a mark in the cell under the mouse; None removes the sketch."""
        value = key, symbol
        if value == self._hover:
            return
        self._hover = value
        self.delete("hover")
        if key is None or symbol not in ("X", "O"):
            return
        row, column = key
        left, top, cell = self.geometry()
        x, y = left + column * cell, top + row * cell
        self.create_rectangle(x + 2, y + 2, x + cell - 2, y + cell - 2,
                              fill="#EFEFEC", outline="", tags="hover")
        # A faint pencil sketch of exactly the mark a click would draw.
        self.create_image(*self._cell_center(key), tags="hover",
                          image=self._mark_photo(key, opacity=.36, symbol=symbol))
        self.tag_lower("hover", "piece") if self.find_withtag("piece") else None
