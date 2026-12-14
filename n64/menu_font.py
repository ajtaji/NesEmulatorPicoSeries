"""A font of the library menu: menu_font.py PMFONT SOURCE.ttf OUT.pmft SIZE XHEIGHT CAPITAL RANGE STYLE...

The menu's picture is 640 pixels across and 237 lines down, so a pixel is half as wide as it is high. The compiler's
tools/pmfont.py makes the font; this gives it outlines drawn for that pixel: twice as wide, and with the heights that
the eye reads a line by on whole pixel rows - the baseline, the small letters' top (XHEIGHT rows up) and the capitals'
top (CAPITAL rows up); a tail, g's loop, gets whole rows too. A round letter's overshoot past those lines, a fraction of a row at these sizes, is taken away.
"""
import importlib.util
import sys


def load(path):
    spec = importlib.util.spec_from_file_location("pmfont", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def heights(font, size, x_rows, capital_rows):
    """The map of a height in font units: straight between the lines that are put on rows."""
    def extent(character):
        points, ends = [], []
        font.outline(font.glyph_for(ord(character)), points, ends)
        return min(point[1] for point in points), max(point[1] for point in points)

    row = font.upem / size
    below, x_round = extent("o")
    x_top, capital, capital_round = extent("x")[1], extent("H")[1], extent("O")[1]
    tall = max(extent("l")[1], capital_round + 1)
    tail = extent("g")[0]
    lines = [(2 * tail, 2 * tail), (tail, int(tail // row * row)), (below, 0), (0, 0), (x_top, int(x_rows * row)), (x_round, int(x_rows * row)),
             (capital, int(capital_rows * row)), (capital_round, int(capital_rows * row)),
             (tall, int(max(capital_rows, round(tall / row)) * row)), (2 * font.upem, 2 * font.upem)]

    def place(y):
        for (low, to_low), (high, to_high) in zip(lines, lines[1:]):
            if y <= high:
                return to_low + (y - low) * (to_high - to_low) // max(1, high - low)
        return y
    return place


def main():
    tool, source, out, size, x_rows, capital_rows, characters, *styles = sys.argv[1:]
    pmfont = load(tool)

    class MenuSource(pmfont.TrueTypeSource):
        def __init__(self, data, px):
            super().__init__(data, px)
            place, outline = heights(self.f, px, int(x_rows), int(capital_rows)), self.f.outline

            def shaped(glyph, points, ends, depth=0):
                outline(glyph, points, ends, depth)
                if depth == 0:
                    points[:] = [(2 * point[0], place(point[1]), *point[2:]) for point in points]
            self.f.outline = shaped

        def advance4(self, glyph):
            return 2 * super().advance4(glyph)

        def kerning(self, glyphs):
            return {pair: 2 * value for pair, value in super().kerning(glyphs).items()}

    pmfont.open_source = lambda path, px: MenuSource(open(path, "rb").read(), px)
    return pmfont.main([source, out, "--size", size,
                        *(part for part_range in characters.split(",") for part in ("--range", part_range)),
                        *(part for style in styles for part in ("--style", style))])


if __name__ == "__main__":
    sys.exit(main())
