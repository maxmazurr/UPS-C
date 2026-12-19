"""Draw the four diagrams of Dokumentace.tex: python docs/dokumentace/figures.py

Needs Pillow and the Windows fonts Segoe UI and Consolas. One unit is 0.1 mm on
paper: a figure is as wide as the text (162 mm), so font sizes are real points.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH = 1620
DPI = 300
SCALE = 2 * DPI / 254  # drawn at double size and reduced for smooth edges
FONTS = {"body": "segoeui.ttf", "bold": "segoeuib.ttf", "mono": "consola.ttf"}
LINE = 37              # line spacing of 8pt text

INK, MUTED, GREY = "#1A2028", "#525E6C", "#828E9B"
BLUE, NAVY, GREEN, AMBER, RED = "#346E98", "#184E77", "#207060", "#A06616", "#A5302A"
FILL = {BLUE: "#E8F1F8", GREEN: "#E6F4F0", AMBER: "#FCF3E0", RED: "#FCECEB", GREY: "#F6F7F9"}


class Figure:
    def __init__(self, height):
        self.size = (WIDTH, height)
        self.image = Image.new("RGB", self._px(*self.size), "white")
        self.draw = ImageDraw.Draw(self.image)

    @staticmethod
    def _px(*values):
        return tuple(round(v * SCALE) for v in values)

    def text(self, x, y, text, color=INK, font="body", size=8, anchor="m", room=None):
        """Draw one line centred vertically on y; room is the width it must fit in."""
        face = ImageFont.truetype(f"C:/Windows/Fonts/{FONTS[font]}", round(size * 2 * DPI / 72))
        width = face.getlength(text) / SCALE
        left = x - {"l": 0, "m": width / 2, "r": width}[anchor]
        assert left >= 0 and left + width <= WIDTH, f"outside the figure: {text}"
        assert room is None or width <= room, f"{width:.0f} > {room}: {text}"
        self.draw.text(self._px(x, y), text, color, face, anchor + "m")

    def lines(self, x, y, lines, **style):
        for i, line in enumerate(lines):
            self.text(x, y + i * LINE, line, **style)

    def rect(self, x, y, w, h, color, fill=None):
        self.draw.rounded_rectangle(self._px(x, y, x + w, y + h), round(14 * SCALE),
                                    fill or FILL[color], color, round(3 * SCALE))

    def box(self, x, y, w, color, title, lines, files=None, title_size=9.5):
        """Draw a titled box and return its bottom edge."""
        h = 74 + LINE * (len(lines) + bool(files))
        self.rect(x, y, w, h, color)
        self.text(x + w / 2, y + 34, title, NAVY if color == BLUE else INK if color == GREY else color,
                  "bold", title_size, room=w - 20)
        y += 34 + LINE + 5
        if files:
            self.text(x + w / 2, y, files, MUTED, "mono", room=w - 20)
            y += LINE
        for i, line in enumerate(lines):
            self.text(x + w / 2, y + i * LINE, line, room=w - 20)
        return y + LINE * (len(lines) - 1) + 35

    def path(self, points, color, heads=1, dashed=False):
        """Horizontal/vertical polyline with an arrowhead at the end (2: both ends, 0: none)."""
        for a, b in zip(points, points[1:]):
            length = abs(b[0] - a[0]) + abs(b[1] - a[1])
            step = 22 if dashed else length
            for start in range(0, int(length), int(step)):
                ends = [start / length, min(1, (start + (13 if dashed else step)) / length)]
                self.draw.line([self._px(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for t in ends],
                               color, round(3.2 * SCALE), joint="curve")
        if heads:
            self._head(points[-2], points[-1], color)
        if heads == 2:
            self._head(points[1], points[0], color)

    def _head(self, start, tip, color):
        dx = (tip[0] > start[0]) - (tip[0] < start[0])
        dy = (tip[1] > start[1]) - (tip[1] < start[1])
        back = (tip[0] - 20 * dx, tip[1] - 20 * dy)
        self.draw.polygon([self._px(*tip), self._px(back[0] + 9 * dy, back[1] + 9 * dx),
                           self._px(back[0] - 9 * dy, back[1] - 9 * dx)], color)

    def dot(self, x, y):
        self.draw.ellipse(self._px(x - 18, y - 18, x + 18, y + 18), INK)

    def save(self, name):
        size = tuple(round(v * DPI / 254) for v in self.size)
        image = self.image.resize(size, Image.Resampling.LANCZOS).quantize(128, dither=Image.Dither.NONE)
        image.save(Path(__file__).with_name(name), dpi=(DPI, DPI), optimize=True)


def game_fsm():
    f = Figure(790)
    f.dot(22, 330)
    f.path([(40, 330), (130, 330)], INK)
    f.text(80, 305, "01/07", font="mono")
    f.box(130, 256, 320, GREY, "GENERAL", ["Hráč v hlavním lobby", "vybírá místnost"])
    f.box(690, 256, 340, BLUE, "WAITING", ["Čekárna (1–2 hráči)", "1. místo = X, 2. = O"])
    f.box(1290, 256, 320, GREEN, "ACTIVE", ["Probíhá partie 10×10", "Tah max. 60 s"])
    f.box(1290, 630, 320, AMBER, "PAUSED", ["Výpadek hráče", "Čas tahu zmrazen"])

    f.path([(450, 305), (690, 305)], NAVY)
    f.text(570, 280, "03 JOIN", NAVY, "mono")
    f.path([(690, 355), (450, 355)], GREY)
    f.text(570, 382, "LEAVE / expirace", MUTED, room=225)
    f.path([(800, 256), (800, 170), (920, 170), (920, 256)], BLUE)
    f.text(860, 143, "LEAVE / expirace soupeře (hráč zůstává jako X)", NAVY)
    f.path([(1030, 330), (1290, 330)], GREEN)
    f.lines(1155, 268, ["oba READY", "a ONLINE"], color=GREEN)
    f.text(1155, 359, "START, TURN;X", GREEN)
    f.path([(1450, 256), (1450, 70), (290, 70), (290, 256)], RED)
    f.text(870, 42, "výhra, remíza, LEAVE nebo 60 s bez tahu → END / RESULT + STATE GENERAL", RED)
    f.path([(1400, 404), (1400, 630)], AMBER)
    f.lines(1382, 498, ["ztráta spojení", "(FIN/RST nebo 30 s ticho)"], color=AMBER, anchor="r")
    f.path([(1475, 630), (1475, 404)], GREEN)
    f.lines(1492, 480, ["oba", "ONLINE,", "RESTORE"], color=GREEN, anchor="l")
    f.path([(1290, 705), (290, 705), (290, 404)], RED)
    f.text(790, 677, "60 s bez návratu nebo LEAVE → RESULT / END + STATE GENERAL", RED)
    f.save("fig_game_fsm.png")


def session_fsm():
    f = Figure(520)
    f.dot(22, 205)
    f.path([(40, 205), (75, 205)], INK)
    f.box(75, 130, 270, GREEN, "ONLINE", ["Aktivní spojení", "Ticho do 30 s"])
    f.box(505, 130, 300, AMBER, "SHORT_LOSS", ["0–60 s od výpadku", "Partie pozastavena"])
    f.box(945, 130, 300, RED, "LONG_LOSS", ["60–120 s od výpadku", "Partie ukončena"])
    f.box(1385, 130, 225, GREY, "EXPIRED", ["Od 120 s", "Slot uvolněn"])

    f.path([(345, 205), (505, 205)], AMBER)
    f.text(422, 178, "FIN/RST", AMBER, room=150)
    f.text(422, 234, "30 s ticho", AMBER, room=150)
    f.path([(805, 205), (945, 205)], RED)
    f.text(870, 178, "60 s", RED)
    f.path([(1245, 205), (1385, 205)], GREY)
    f.text(1310, 178, "120 s", MUTED)
    f.path([(1500, 130), (1500, 62), (210, 62), (210, 130)], GREY)
    f.text(855, 34, "nové přihlášení založí novou relaci (jméno hosta je opět volné)", MUTED)
    f.path([(655, 278), (655, 352), (270, 352), (270, 278)], GREEN)
    f.text(230, 380, "07 GUEST / 01 LOGIN do 60 s → RESTORE, TURN, TIMER", GREEN, anchor="l")
    f.path([(1095, 278), (1095, 430), (150, 430), (150, 278)], NAVY)
    f.text(622, 459, "ruční Reconnect za 60–120 s → uložený výsledek + STATE GENERAL", NAVY)
    f.save("fig_session_fsm.png")


def sequence():
    f = Figure(1330)
    a, server, b = 150, 810, 1470
    for x, name, color in ((a, "Klient A (X)", GREEN), (server, "Server (C11)", BLUE), (b, "Klient B (O)", GREEN)):
        f.path([(x, 80), (x, 1322)], GREY, heads=0, dashed=True)
        f.rect(x - 145, 5, 290, 72, color)
        f.text(x, 40, name, NAVY if color == BLUE else color, "bold", 10)
    left, right = (a + server) / 2, (server + b) / 2
    mono = {"font": "mono", "room": b - server - 20}

    f.path([(a, 150), (server, 150)], GREEN)
    f.text(left, 125, "07 Alice;<64-hex klíč>", GREEN, **mono)
    f.path([(server, 220), (a, 220)], NAVY)
    f.text(left, 195, "07 1;GUEST_OK + 05 STATE;-1;GENERAL;…", NAVY, **mono)
    f.path([(b, 220), (server, 220)], GREEN)
    f.text(right, 195, "07 Bob;<64-hex klíč>", GREEN, **mono)
    f.path([(server, 290), (b, 290)], NAVY)
    f.text(right, 265, "07 1;GUEST_OK + 05 STATE;-1;GENERAL;…", NAVY, **mono)
    f.path([(a, 290), (server, 290)], GREEN)
    f.text(left, 265, "03 Lobby1, potom 05 READY", GREEN, **mono)
    f.path([(b, 360), (server, 360)], GREEN)
    f.text(right, 335, "03 Lobby1, potom 05 READY", GREEN, **mono)

    f.path([(a, 470), (b, 470)], NAVY, heads=2)
    f.lines(left, 408, ["05 START;X + TURN;X", "+ TIMER;TURN;X;60000"], color=NAVY, **mono)
    f.lines(right, 408, ["05 START;O + TURN;X", "+ TIMER;TURN;X;60000"], color=NAVY, **mono)
    f.path([(a, 545), (server, 545)], GREEN)
    f.text(left, 520, "05 MOVE;4;4", GREEN, **mono)
    f.path([(a, 655), (b, 655)], NAVY, heads=2)
    f.lines(left, 593, ["05 UPDATE;4;4;X + TURN;O", "+ TIMER;TURN;O;60000 + 1;MOVE_OK"], color=NAVY, **mono)
    f.lines(right, 593, ["05 UPDATE;4;4;X + TURN;O", "+ TIMER;TURN;O;60000"], color=NAVY, **mono)

    f.rect(20, 695, 1580, 66, AMBER)
    f.text(server, 727, "Krátkodobý výpadek nebo restart klienta B (FIN/RST, 30 s ticho) – hra je PAUSED",
           AMBER, "bold", 9, room=1540)
    f.path([(server, 870), (a, 870)], AMBER)
    f.lines(left, 808, ["05 1;OPP_SHORT_LOSS", "+ TIMER;RECONNECT;O;60000"], color=AMBER, **mono)
    f.path([(b, 950), (server, 950)], GREEN)
    f.lines(right, 888, ["07 Bob;<stejný uložený klíč>", "(automatické obnovení)"], color=GREEN, **mono)
    f.path([(a, 1075), (b, 1075)], NAVY, heads=2)
    f.lines(left, 1013, ["05 1;OPP_BACK", "+ TIMER;TURN;O;<zbývající ms>"], color=NAVY, **mono)
    f.lines(right, 1013, ["07 1;GUEST_OK + 05 STATE + RESTORE;O", "+ UPDATE… + TURN;O + TIMER"], color=NAVY, **mono)

    f.path([(a, 1160), (server, 1160)], MUTED)
    f.text(left, 1135, "… další tahy až do pěti v řadě …", MUTED)
    f.path([(a, 1280), (b, 1280)], RED, heads=2)
    for x in (left, right):
        f.lines(x, 1218, ["05 END;WIN;X + STATE;-1;GENERAL;…", "(návrat do lobby)"], color=RED, **mono)
    f.save("fig_sequence.png")


def architecture():
    f = Figure(1150)
    width, gap = 700, 62
    for x, title, color in ((0, "SERVER (C11, GNU/Linux)", BLUE), (920, "KLIENT (Python 3.10+)", GREEN)):
        f.rect(x + 2, 2, width - 4, 1146, color, "#F6F7F9")
        f.text(x + width / 2, 42, title, NAVY if color == BLUE else color, "bold", 11)

    def column(x, color, parts, notes):
        y = 84
        for i, (title, files, lines) in enumerate(parts):
            log = i == len(parts) - 1
            if i:
                f.path([(x + width / 2, bottom), (x + width / 2, y)], AMBER if log else color, dashed=log)
                if notes.get(i):
                    f.text(x + width / 2 + 20, (bottom + y) / 2 - 3, notes[i], AMBER if log else color, anchor="l")
            bottom = f.box(x + 25, y, width - 50, AMBER if log else color, title, lines, files)
            y = bottom + gap

    column(0, BLUE, [
        ("Síťová smyčka a transport", "main.c, server.c, connection.c",
         ["Jedno vlákno, neblokující poll()", "Buffery: vstup 64 KiB, výstup 256 KiB",
          "Limit 12/s pro LIST, JOIN a LEAVE"]),
        ("Protokol a příkazy", "protocol.c, commands.c",
         ["Rámec: HHTTT, opkód, délka, ASCII obsah", "Validace polí a herních pravidel",
          "Po 3 odmítnutých příkazech odpojení"]),
        ("Stav serveru a herní jádro", "state.c, game.c, config.c",
         ["Pevné tabulky: User, Session, Room", "Časovače: tah 60 s, návrat 60 s, relace 120 s",
          "Bez vláken a mutexů"]),
        ("Izolovaný proces logování", "logger.c",
         ["Podproces po fork() a setsid()", "server.log, rotace při 2 MiB"]),
    ], {3: "neblokující roura"})
    column(920, GREEN, [
        ("Síťové vlákno", "network.py, protocol.py",
         ["socket + select(), probuzení socketpair()", "PING po 5 s, auto-reconnect 60 s",
          "Fronty: 256 událostí, 64 příkazů"]),
        ("Stavový model a validace", "model.py, session.py",
         ["GameState: kontrola přechodů a tahů", "GuestSession: 256bitový klíč na disku",
          "Při porušení protokolu odpojení"]),
        ("Grafické rozhraní", "app.py, paper_ui.py, paper_board.py",
         ["CustomTkinter + Pillow, pouze vlákno Tk", "Menu, přihlášení, místnosti, hra, výsledek",
          "Tahy X/O z 11 předkreslených variant"]),
        ("Klientský záznam", "event_log.py",
         ["~/.tictactoe/client.log, 1 MiB + 2 zálohy", "Bez hesel a klíčů"]),
    ], {1: "fronta událostí (60 ms)"})

    f.path([(700, 200), (920, 200)], NAVY)
    f.lines(810, 136, ["TCP odpovědi", "(s LF)"], color=NAVY, room=205)
    f.path([(920, 260), (700, 260)], GREEN)
    f.lines(810, 288, ["TCP příkazy", "(bez LF)"], color=GREEN, room=205)
    f.text(810, 385, "1 : N klientů", MUTED, "bold", room=205)
    f.save("fig_architecture.png")


if __name__ == "__main__":
    game_fsm()
    session_fsm()
    sequence()
    architecture()
