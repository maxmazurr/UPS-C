# Optional piece images

Place `x.png` and `o.png` in this directory to use custom board pieces. Use transparent PNGs, centered in a square image around 64 × 64 pixels. The client loads them with Tk's built-in `PhotoImage`; if a file is missing or unsupported, it draws the X and O with Canvas shapes. No image library is needed at runtime.
