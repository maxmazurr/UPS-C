"""Static generated paper, shared image caches, and live ink lettering.

File: client/paper_ui.py
Author: Maksym Mazur
Project: KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
"""
from __future__ import annotations

from collections import OrderedDict
from functools import cache
import math
from pathlib import Path
import random
import tkinter as tk
from tkinter import font as tkfont

import customtkinter as ctk
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat, ImageTk

# Average of texture.png: flat label backgrounds then vanish into the paper grain.
PAPER = "#F8F7F8"
INK = "#294D70"
RED_INK = "#A33F36"
MUTED = "#596F80"
GREEN_INK = "#41705C"
AMBER_INK = "#936B2C"
GRID = "#C5DAE8"
HEADING_SIZE = 28
ACTION_SIZE = 16
BODY_SIZE = 14
HOVER_INTERVAL_MS = 140
# ponytail: ~24 MB of Tk images at most; active screens need ~3–4 MP, resizing churns the rest.
CACHE_PIXELS = 6_000_000
_ENTRY_INNER_LUT = [round(a * 0.30) for a in range(256)]
_SHADOW_LUTS = {
    "raised": [round(a * 0.30) for a in range(256)],
    "pressed": [round(a * 0.17) for a in range(256)],
    "rest": [round(a * 0.25) for a in range(256)],
}
HAND_FAMILIES = ("Segoe Print", "Purisa", "Comic Neue", "Comic Sans MS")
ASSET_DIR = Path(__file__).resolve().parent / "assets" / "paper"


@cache
def hand_family():
    """First installed handwriting font: Segoe Print ships only with Windows."""
    installed = set(tkfont.families())
    return next((family for family in HAND_FAMILIES if family in installed), HAND_FAMILIES[0])


class PaperAssets:
    """Paper images of one window, created on demand and shared by its widgets."""

    def __init__(self, root):
        """Load the paper texture and compute its average color."""
        self.root = root
        with Image.open(ASSET_DIR / "texture.png") as image:
            self.texture = image.convert("RGB")
        self.paper_color = "#%02x%02x%02x" % tuple(round(v) for v in ImageStat.Stat(self.texture).mean)
        self._photos = OrderedDict()
        self._pixels = 0

    def photo(self, kind, width, height):
        """Image of the given kind and size, from the cache if it was used recently."""
        key = kind, max(1, int(width)), max(1, int(height))
        photo = self._photos.get(key)
        if photo is None:
            image = (self._torn_piece(*key[1:], pose=kind) if kind.startswith("strip") else
                     self._grain(*key[1:]))
            photo = self._photos[key] = ImageTk.PhotoImage(image, master=self.root)
            self._pixels += key[1] * key[2]
            # Widgets keep their displayed image alive; the budget only bounds reuse.
            while self._pixels > CACHE_PIXELS and len(self._photos) > 1:
                (_, old_width, old_height), _ = self._photos.popitem(last=False)
                self._pixels -= old_width * old_height
        self._photos.move_to_end(key)
        return photo

    def _grain(self, width, height):
        """Flat paper of the given size."""
        # Seamless tile at native 1:1 grain: no large upscaled intermediate buffer.
        tw, th = self.texture.size
        if width <= tw and height <= th:
            return self.texture.crop((0, 0, width, height))
        canvas = Image.new("RGB", (width, height))
        for y in range(0, height, th):
            for x in range(0, width, tw):
                canvas.paste(self.texture, (x, y))
        return canvas

    def _torn_piece(self, width, height, pose="strip"):
        """Strip or sheet of paper with torn edges and a soft shadow."""
        # Only the 1-channel tear mask is rasterized at 2x for antialiased edges;
        # grain and compositing stay at 1x to avoid 4x RGBA allocations and Lanczos cost.
        w, h = width * 2, height * 2
        sheet = pose.startswith("strip-sheet")
        scale = max(1.4, min(w / 640, h / 240)) if sheet else max(1.4, h / 52)
        margin, step = round((8 if sheet else 4) * scale), max(8, round(8 * scale))
        rng = random.Random(42)
        edge = [(x, margin + rng.randrange(max(2, round(3 * scale))))
                for x in range(margin, w - margin, step)]
        edge += [(w - margin - rng.randrange(max(2, round(2 * scale))), y)
                 for y in range(margin, h - margin * 2, step)]
        edge += [(x, h - margin * 2 - rng.randrange(max(2, round(3 * scale))))
                 for x in range(w - margin, margin - 1, -step)]
        edge += [(margin + rng.randrange(max(2, round(2 * scale))), y)
                 for y in range(h - margin * 2, margin - 1, -step)]
        raised = pose.startswith("strip-raised") or pose == "strip-sheet-raised"
        if pose.startswith("strip-raised-"):
            wobble = random.Random(42 + int(pose.rsplit("-", 1)[1]) * 17)
            edge = [(x + wobble.uniform(-.65, .65) * scale,
                     y + wobble.uniform(-.65, .65) * scale) for x, y in edge]
        offset = -4 if raised else 2 if pose == "strip-pressed" else 0
        edge = [(x, y + offset) for x, y in edge]
        mask2 = Image.new("L", (w, h))
        ImageDraw.Draw(mask2).polygon(edge, fill=255)
        mask = mask2.resize((width, height), Image.Resampling.BOX)
        piece = self._grain(width, height).convert("RGBA")
        # Use the plain paper grain; a second strip layer bakes in a cool band.
        edge1 = [(x * 0.5, y * 0.5) for x, y in edge]
        ImageDraw.Draw(piece).line(edge1 + [edge1[0]], fill="#CFCEC9", width=1)
        if pose == "strip-entry":
            # A shallow inset follows the torn edge; it is cached with the paper.
            recessed = Image.new("L", (width, height))
            recessed.paste(mask, (max(1, round(.35 * scale)), max(1, round(.5 * scale))))
            inner_alpha = ImageChops.multiply(
                ImageChops.invert(recessed).filter(ImageFilter.GaussianBlur(.55 * scale)),
                mask)
            inner_shadow = Image.new("RGBA", (width, height), (83, 74, 62))
            inner_shadow.putalpha(inner_alpha.point(_ENTRY_INNER_LUT))
            piece.alpha_composite(inner_shadow)
        piece.putalpha(mask)
        lut = _SHADOW_LUTS["raised" if raised else "pressed" if pose == "strip-pressed" else "rest"]
        blur = 1.1 * scale if sheet else 1.2
        if width * height > 40_000:
            # Blur large sheet shadows at half resolution (4x faster, identical softness).
            small = mask.resize((max(1, width // 2), max(1, height // 2)), Image.Resampling.BILINEAR)
            shadow_alpha = small.point(lut).filter(ImageFilter.GaussianBlur(blur * 0.5)).resize(
                (width, height), Image.Resampling.BILINEAR)
        else:
            shadow_alpha = mask.point(lut).filter(ImageFilter.GaussianBlur(blur))
        shadow = Image.new("RGBA", (width, height), (76, 75, 71, 0))
        shadow.putalpha(shadow_alpha)
        shadow_drop = ((1.75 if raised else 1.25) * scale if sheet else
                       3 if raised else .75 if pose == "strip-pressed" else 1.5)
        result = Image.new("RGBA", (width, height))
        result.alpha_composite(shadow, (0, round(shadow_drop)))
        result.alpha_composite(piece)
        return result


def assets_for(widget):
    """Images for the window of this widget, created on first use."""
    root = widget.winfo_toplevel()
    if not hasattr(root, "_paper_assets"):
        root._paper_assets = PaperAssets(root)
    return root._paper_assets


class PaperPanel(ctk.CTkFrame):
    """Texture on the existing CTk canvas; no new widgets or animation loop."""
    def __init__(self, master, *, ruled=False, binding=False, torn=False, lifted=False, **kwargs):
        """Options: ruled (grid), binding (punched holes), torn (rough edges), lifted (shadow)."""
        self.ruled = ruled
        self.binding = binding
        self.torn = torn
        self.lifted = lifted
        self._paper_key = None
        self._rule_phase = None
        kwargs.setdefault("fg_color", PAPER)
        kwargs.setdefault("corner_radius", 0)
        super().__init__(master, **kwargs)
        if torn:
            tk.Misc.bind(self, "<Configure>", lambda event: self._draw(), add="+")

    def configure(self, require_redraw=False, **kwargs):
        """Add the option lifted to the standard ones."""
        if "lifted" in kwargs:
            lifted = bool(kwargs.pop("lifted"))
            require_redraw |= lifted != self.lifted
            self.lifted = lifted
        super().configure(require_redraw=require_redraw, **kwargs)

    def _draw(self, no_color_updates=False):
        """Cover the standard frame with paper; redraw it only after a size or state change."""
        super()._draw(no_color_updates)
        # Resizing children can dispatch Configure while the parent is closing.
        if not self._canvas.winfo_exists():
            return
        width = max(1, round(self._apply_widget_scaling(self._current_width)))
        height = max(1, round(self._apply_widget_scaling(self._current_height)))
        step = max(12, round(self._apply_widget_scaling(26)))
        backdrop_ruled = self.torn and getattr(self.master, "ruled", False)
        phase_x = -self.winfo_x() % step if backdrop_ruled else 0
        phase_y = -self.winfo_y() % step if backdrop_ruled else 0
        surface_key = width, height, self.lifted
        phase = phase_x, phase_y
        if surface_key != self._paper_key:
            self._paper_key = surface_key
            self._rule_phase = phase
            self._canvas.delete("paper-surface")
            assets = assets_for(self)
            if self.torn:
                # Tk child canvases are opaque: continue the parent's grid behind
                # the alpha silhouette, with its phase preserved when centering.
                self._backdrop_photo = assets.photo("paper", width, height)
                self._canvas.create_image(0, 0, image=self._backdrop_photo, anchor="nw",
                                          tags=("paper-surface", "paper-backdrop"))
                if backdrop_ruled:
                    for x in range(phase_x, width, step):
                        self._canvas.create_line(x, 0, x, height, fill="#E0EBF1",
                                                 tags=("paper-surface", "paper-rule"))
                    for y in range(phase_y, height, step):
                        self._canvas.create_line(0, y, width, y, fill="#E0EBF1",
                                                 tags=("paper-surface", "paper-rule"))
            kind = ("strip-sheet-raised" if self.lifted else "strip-sheet") if self.torn else "paper"
            self._paper_photo = assets.photo(kind, width, height)
            self._canvas.create_image(0, 0, image=self._paper_photo, anchor="nw",
                                      tags=("paper-surface", "paper-texture"))
            if self.ruled:
                for x in range(0, width, step):
                    self._canvas.create_line(x, 0, x, height, fill="#E0EBF1",
                                             tags=("paper-surface", "paper-rule"))
                for y in range(0, height, step):
                    self._canvas.create_line(0, y, width, y, fill="#E0EBF1",
                                             tags=("paper-surface", "paper-rule"))
            if self._border_width:
                self._canvas.create_rectangle(1, 1, width - 2, height - 2,
                                              outline="#D3DCE1", tags="paper-surface")
            if self.binding:
                scale = self._apply_widget_scaling
                inset = 12 if self.torn else 0
                self._canvas.create_line(scale(22 + inset), scale(14) if self.torn else 2,
                                         scale(23 + inset), height - (scale(24) if self.torn else 2),
                                         fill="#E7C1BC", tags="paper-surface")
                for y in range(round(scale(40 if self.torn else 32)),
                               height - round(scale(28 if self.torn else 12)), round(scale(42))):
                    self._canvas.create_oval(scale(6 + inset), y, scale(14 + inset), y + scale(8),
                                             fill="#E8E9E3", outline="#D9DCD6", tags="paper-surface")
        elif backdrop_ruled and phase != self._rule_phase:
            # Position-only shift: redraw just the aligned grid lines behind the torn edges.
            self._rule_phase = phase
            self._canvas.delete("paper-rule")
            for x in range(phase_x, width, step):
                self._canvas.create_line(x, 0, x, height, fill="#E0EBF1",
                                         tags=("paper-surface", "paper-rule"))
            for y in range(phase_y, height, step):
                self._canvas.create_line(0, y, width, y, fill="#E0EBF1",
                                         tags=("paper-surface", "paper-rule"))
            self._canvas.tag_lower("paper-rule", "paper-texture")
        self._canvas.tag_raise("paper-surface")


class PaperEntry(ctk.CTkEntry):
    """Torn paper around the native editor, with room for every paper edge."""
    def __init__(self, master, **kwargs):
        """Set the paper colors and the handwriting font."""
        self._paper_key = None
        kwargs.update(corner_radius=0, border_width=0, text_color=RED_INK,
                      fg_color=assets_for(master).paper_color)
        kwargs.setdefault("height", 56)
        kwargs.setdefault("font", ctk.CTkFont(family=hand_family(), size=ACTION_SIZE))
        super().__init__(master, **kwargs)
        self._entry.configure(selectbackground="#F1D6D0", selectforeground=RED_INK,
                              insertwidth=2)
        self._canvas.configure(cursor="xterm")
        self._canvas.bind("<Button-1>", lambda event: self.focus_set())

    def configure(self, require_redraw=False, **kwargs):
        """Redraw the paper also after a change of state."""
        super().configure(require_redraw=require_redraw or "state" in kwargs, **kwargs)

    def _create_grid(self):
        """Leave room for the torn edges around the text field."""
        self._canvas.grid(column=0, row=0, sticky="nsew")
        self._entry.grid(column=0, row=0, sticky="ew",
                         padx=round(self._apply_widget_scaling(16)),
                         pady=(round(self._apply_widget_scaling(8)),
                               round(self._apply_widget_scaling(16))))

    def _draw(self, no_color_updates=False):
        """Show the paper behind the text field."""
        super()._draw(no_color_updates)
        self._entry.configure(disabledforeground="#A7817A")
        width = max(1, round(self._apply_widget_scaling(self._current_width)))
        height = max(1, round(self._apply_widget_scaling(self._current_height)))
        if self._paper_key != (width, height):
            self._paper_key = width, height
            self._paper_photo = assets_for(self).photo("strip-entry", width, height)
        canvas = self._canvas
        if not canvas.find_withtag("entry-paper"):
            canvas.create_image(0, 0, anchor="nw", tags="entry-paper")
        canvas.itemconfigure("entry-paper", image=self._paper_photo)
        canvas.tag_raise("entry-paper")


class PaperButton(ctk.CTkButton):
    """Generated torn paper with editable Canvas text and normal CTk commands."""
    def __init__(self, master, **kwargs):
        """Extra options: tab marks a navigation button, emphasis the selected one."""
        self._paper_photo = None
        self._shown_photo = None
        self._ink_hover = False
        self._ink_focus = False
        self._pressed = False
        self._hover_timer = None
        self._hover_frame = 0
        self._hover_size = None
        self._hover_photos = ()
        self.tab = kwargs.pop("tab", False)
        self.emphasis = kwargs.pop("emphasis", False)
        # Keep CTk's public button API, replace only its painted appearance.
        kwargs.update(fg_color="transparent", hover_color=PAPER, text_color=INK,
                      text_color_disabled="#87919A", corner_radius=0, border_width=0)
        kwargs.setdefault("height", 52)
        kwargs.setdefault("font", ctk.CTkFont(family=hand_family(), size=ACTION_SIZE))
        super().__init__(master, **kwargs)
        self._timer_owner = self.winfo_toplevel()
        self._canvas.configure(takefocus=1)
        self._canvas.bind("<FocusIn>", lambda event: self._focus_changed(True))
        self._canvas.bind("<FocusOut>", lambda event: self._focus_changed(False))
        self._canvas.bind("<Return>", self._key_activate)
        self._canvas.bind("<space>", self._key_activate)
        self._canvas.bind("<ButtonPress-1>", self._on_press)
        self._canvas.bind("<Unmap>", self._on_leave, add="+")

    def destroy(self):
        """Stop the hover timer together with the button."""
        self._stop_hover()
        super().destroy()

    def _draw(self, no_color_updates=False):
        """Draw the paper and the text on the canvas instead of the standard label."""
        super()._draw(no_color_updates)
        if self._text_label is not None:
            self._text_label.grid_remove()
        width = max(1, round(self._apply_widget_scaling(self._current_width)))
        height = max(1, round(self._apply_widget_scaling(self._current_height)))
        canvas = self._canvas
        if not canvas.find_withtag("paper-button"):
            canvas.create_image(0, 0, anchor="nw", tags="paper-button")
            canvas.create_text(0, 0, tags="paper-text")
        canvas.coords("paper-text", width / 2, height / 2 - 1)
        canvas.itemconfigure("paper-text", text=self._text, font=self._apply_font_scaling(self._font))
        canvas.tag_raise("paper-button")
        canvas.tag_raise("paper-text")
        self._paint_ink()

    def configure(self, require_redraw=False, **kwargs):
        """Add the option emphasis; a new text or font causes a redraw."""
        if "emphasis" in kwargs:
            self.emphasis = kwargs.pop("emphasis")
            require_redraw = True
        super().configure(require_redraw=require_redraw or "text" in kwargs or "font" in kwargs, **kwargs)

    def _paint_ink(self):
        """Choose the paper, color and text position for the current state."""
        disabled = self._state == tk.DISABLED
        self._canvas.configure(takefocus=0 if disabled else 1)
        color = "#87919A" if disabled else INK
        selected = self.tab and self.emphasis and not disabled
        highlighted = not disabled and (self._ink_hover or self._ink_focus or self._pressed or selected)
        self._canvas.itemconfigure("paper-text", fill=color)
        width = max(1, round(self._apply_widget_scaling(self._current_width)))
        height = max(1, round(self._apply_widget_scaling(self._current_height)))
        pose = "strip-pressed" if self._pressed and not disabled else "strip-raised" if highlighted else "strip"
        if self._hover_active():
            if self._hover_size != (width, height):
                self._hover_size = width, height
                self._hover_photos = tuple(assets_for(self).photo(kind, width, height) for kind in
                                           ("strip-raised", "strip-raised-1", "strip-raised-2"))
            self._paper_photo = self._hover_photos[self._hover_frame]
            if self._hover_timer is None:
                self._hover_timer = self._timer_owner.after(HOVER_INTERVAL_MS, self._advance_hover)
        else:
            self._stop_hover()
            self._paper_photo = assets_for(self).photo(pose, width, height)
        if self._paper_photo is not self._shown_photo:
            self._shown_photo = self._paper_photo
            self._canvas.itemconfigure("paper-button", image=self._paper_photo)
        lift = round(self._apply_widget_scaling(1 if self._pressed else -2 if highlighted else 0))
        self._canvas.coords("paper-text", width / 2, height / 2 - 1 + lift)

    def _hover_active(self):
        """True while the paper should move under the mouse."""
        return (self._ink_hover and not self._pressed and self._state != tk.DISABLED
                and self.winfo_viewable() and getattr(self.winfo_toplevel(), "_paper_motion", True))

    def _advance_hover(self):
        """Show the next of the three hover images."""
        self._hover_timer = None
        if not self._hover_active():
            self._paint_ink()
            return
        self._hover_frame = (self._hover_frame + 1) % 3
        self._paper_photo = self._hover_photos[self._hover_frame]
        self._shown_photo = self._paper_photo
        self._canvas.itemconfigure("paper-button", image=self._paper_photo)
        self._hover_timer = self._timer_owner.after(HOVER_INTERVAL_MS, self._advance_hover)

    def _stop_hover(self):
        """Cancel the hover timer and return to the first image."""
        if self._hover_timer is not None:
            self._timer_owner.after_cancel(self._hover_timer)
            self._hover_timer = None
        self._hover_frame = 0

    def _on_enter(self, event=None):
        """The mouse is over the button."""
        self._mouse_inside = True
        self._ink_hover = True
        self._paint_ink()

    def _on_leave(self, event=None):
        """The mouse has left, or the button was hidden."""
        self._mouse_inside = False
        self._ink_hover = False
        self._pressed = False
        self._paint_ink()

    def _on_press(self, event=None):
        """Show the pressed look and take the keyboard focus."""
        if self._state != tk.DISABLED:
            self._canvas.focus_set()
            self._pressed = True
            self._paint_ink()

    def _on_release(self, event=None):
        """Run the command if the mouse is still over the button."""
        # Event-driven feedback: no CTk click-animation timer on an unmounted button.
        self._pressed = False
        self._paint_ink()
        if self._mouse_inside:
            self.invoke()

    def _focus_changed(self, focused):
        """Highlight the button that has the keyboard focus."""
        self._ink_focus = focused
        self._paint_ink()

    def _key_activate(self, event):
        """Enter and Space work as a click."""
        self.invoke()
        return "break"

    def focus_set(self):
        """Give the keyboard focus to the canvas, which handles the keys."""
        self._canvas.focus_set()

    def focus_force(self):
        """Same as focus_set, even if another window is active."""
        self._canvas.focus_force()


class PaperChoices(ctk.CTkFrame):
    """A small row of paper buttons with the same set/get behavior as a selector."""
    def __init__(self, master, *, values, command, height=38, font=None):
        """Create one button for each value."""
        super().__init__(master, height=height, fg_color="transparent", corner_radius=0)
        self.grid_propagate(False)
        self._command = command
        self._value = ""
        self._buttons = {}
        for column, value in enumerate(values):
            self.grid_columnconfigure(column, weight=1, uniform="paper_choices")
            button = PaperButton(self, text=value, width=1, height=height, tab=True,
                                 font=font or ctk.CTkFont(family=hand_family(), size=BODY_SIZE),
                                 command=lambda choice=value: self._choose(choice))
            button.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 2, 0))
            self._buttons[value] = button
        self.grid_rowconfigure(0, weight=1)

    def _choose(self, value):
        """Select the clicked value and report it."""
        self.set(value)
        self._command(value)

    def set(self, value):
        """Select a value without calling the command."""
        if value not in self._buttons:
            raise ValueError("Unknown paper choice")
        self._value = value
        for choice, button in self._buttons.items():
            button.configure(emphasis=choice == value)

    def get(self):
        """Return the selected value."""
        return self._value

    def configure(self, **kwargs):
        """Apply state to all buttons."""
        if "state" in kwargs:
            state = kwargs.pop("state")
            for button in self._buttons.values():
                button.configure(state=state)
        super().configure(**kwargs)
