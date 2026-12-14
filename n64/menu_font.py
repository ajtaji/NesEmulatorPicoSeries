"""A font of the library menu: menu_font.py PMFONT SOURCE.ttf OUT.pmft SIZE ACROSS XHEIGHT CAPITAL UPRIGHT RANGES STYLE...

The menu's picture is 640 pixels across and 237 lines down, so a pixel is half as wide as it is high. The compiler's
tools/pmfont.py makes the font; this gives it outlines drawn for that pixel: ACROSS times as wide (2: the letter's own
shape, less: narrower), and FITTED to it. At these
sizes a stroke is two pixels across or one row, and one that lies between pixels is two or three grey ones. So:
  - the baseline, the small letters' top (XHEIGHT rows up), the capitals' top (CAPITAL rows up) and the tails are on
    whole rows; a round letter's overshoot past those lines is taken away;
  - every upright is UPRIGHT pixels thick, every level stroke a whole number of rows, and both start on a pixel; the gaps between a
    letter's uprights are whole too, each rounded from its own width, so m's two stay alike;
  - the rest of the outline (curves, diagonals) follows in between, and keeps its shading.
"""
import importlib.util
import sys


def load(path):
    spec = importlib.util.spec_from_file_location("pmfont", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def through(knots, value):
    """value on the line through the (from, to) pairs; beyond the first and the last it keeps its distance."""
    if value <= knots[0][0]:
        return knots[0][1] + value - knots[0][0]
    for (low, to_low), (high, to_high) in zip(knots, knots[1:]):
        if value <= high:
            return to_low + (value - low) * (to_high - to_low) / max(1, high - low)
    return knots[-1][1] + value - knots[-1][0]


def rising(knots):
    """The pairs in order, none twice and none that would fold the outline back."""
    kept = []
    for pair in sorted(knots):
        if not kept or (pair[0] > kept[-1][0] and pair[1] >= kept[-1][1]):
            kept.append(pair)
    return kept


def edges(points, ends, axis, upem):
    """The outline's straight runs across axis (0: upright ones, 1: level ones): (place, from, to, direction)."""
    found, first = [], 0
    for last in ends:
        ring = points[first:last + 1]
        first = last + 1
        for here, after in zip(ring, ring[1:] + ring[:1]):
            run = after[1 - axis] - here[1 - axis]
            if abs(after[axis] - here[axis]) <= upem // 100 and abs(run) >= upem // 40:
                place = (here[axis] + after[axis]) / 2
                low, high = sorted((here[1 - axis], after[1 - axis]))
                way = 1 if run > 0 else -1
                for index, (other, start, stop, direction) in enumerate(found):     # a run in pieces, or the same edge
                    if direction == way and abs(other - place) <= upem // 100:
                        found[index] = (other, min(start, low), max(stop, high), way)
                        break
                else:
                    found.append((place, low, high, way))
    return found


def strokes(points, ends, axis, upem, widest):
    """The strokes across axis as (near edge, far edge), in order, none over another. A TrueType outline keeps its
    ink on the right: an upright's left edge runs up and its right one down, a level's top runs right, its bottom left."""
    runs, pairs = edges(points, ends, axis, upem), []
    opens = 1 if axis == 0 else -1
    for near, low, high, way in runs:
        if way == opens:
            far = [other for other, start, stop, direction in runs
                   if direction == -opens and near < other <= near + widest and min(high, stop) > max(low, start)]
            if far:
                pairs.append((near, min(far)))
    kept = []
    for pair in sorted(pairs, key=lambda item: item[1] - item[0]):
        if all(pair[1] <= other[0] or pair[0] >= other[1] for other in kept):
            kept.append(pair)
    return sorted(kept)


class Fit:
    def __init__(self, font, size, across, x_rows, capital_rows, upright):
        self.upem, self.pixel, self.outline = font.upem, font.upem / size, font.outline

        def shape(character):
            points, ends = [], []
            self.outline(font.glyph_for(ord(character)), points, ends)
            return points, ends

        def extent(character):
            heights = [point[1] for point in shape(character)[0]]
            return min(heights), max(heights)

        below, x_round = extent("o")
        x_top, capital, capital_round = extent("x")[1], extent("H")[1], extent("O")[1]
        tall, tail = max(extent("l")[1], capital_round + 1), extent("g")[0]
        self.lines = [(tail, tail // self.pixel), (below, 0), (0, 0), (x_top, x_rows), (x_round, x_rows),
                      (capital, capital_rows), (capital_round, capital_rows),
                      (tall, max(capital_rows, round(tall / self.pixel)))]
        self.lines = [(line, row * self.pixel) for line, row in self.lines]
        left, right = strokes(*shape("l"), 0, self.upem, self.upem)[0]
        self.widest, self.upright, self.across = 1.5 * (right - left), upright, across

    def row(self, height):
        """A whole row for a height, and whether the height is one of the lines."""
        for low, high in zip(self.lines, self.lines[1:]):
            if low[1] == high[1] and low[0] - self.upem // 200 <= height <= high[0] + self.upem // 200:
                return low[1]
        return None

    def levels(self, points, ends):
        knots = []
        for low, high in strokes(points, ends, 1, self.upem, self.widest):
            thick = max(1, round((high - low) / self.pixel)) * self.pixel
            top, bottom = self.row(high), self.row(low)
            if bottom is None and top is None:
                middle = through(self.lines, (low + high) / 2)
                bottom = round((middle - thick / 2) / self.pixel) * self.pixel
            elif bottom is None:
                bottom = top - thick
            knots += [(low, bottom), (high, bottom + thick)]
        fitted = list(knots)
        heights = [point[1] for point in points]
        for height in [min(heights), max(heights), *(edge[0] for edge in edges(points, ends, 1, self.upem))]:
            if all(abs(height - known) > self.upem // 50 for known, _ in fitted):
                knots.append((height, through(self.lines, height)))
        return rising(knots)

    def uprights(self, points, ends):
        knots, last = [], None
        for left, right in strokes(points, ends, 0, self.upem, self.across * self.widest):
            start = round(left / self.pixel) if last is None else last[1] + max(1, round((left - last[0]) / self.pixel))
            last = right, start + self.upright
            knots += [(left, start * self.pixel), (right, last[1] * self.pixel)]
        return rising(knots)

    def glyph(self, number):
        """(points, ends, how far the fitted outline's right side moved)."""
        points, ends = [], []
        self.outline(number, points, ends)
        if not points:
            return points, ends, 0
        wide = [(self.across * point[0], *point[1:]) for point in points]
        across, up = self.uprights(wide, ends), self.levels(points, ends)
        moved = across[-1][1] - across[-1][0] if across else 0
        return [(round(through(across, x) if across else x), round(through(up, y)), *rest)
                for x, y, *rest in wide], ends, moved


def main():
    tool, source, out, size, across, x_rows, capital_rows, upright, characters, *styles = sys.argv[1:]
    pmfont = load(tool)

    class MenuSource(pmfont.TrueTypeSource):
        def __init__(self, data, px):
            super().__init__(data, px)
            self.fit = fit = Fit(self.f, px, float(across), int(x_rows), int(capital_rows), int(upright))

            def fitted(glyph, points, ends, depth=0):
                if depth:                       # a part of a glyph made of others: the whole is fitted
                    return fit.outline(glyph, points, ends, depth)
                shaped, stops, _ = fit.glyph(glyph)
                points += shaped
                ends += stops
            self.f.outline = fitted

        def advance4(self, glyph):             # whole pixels, the side after the last upright as wide as it was
            return 4 * round((float(across) * self.f.hmetric(glyph) + self.fit.glyph(glyph)[2]) / self.fit.pixel)

        def kerning(self, glyphs):
            return {pair: round(float(across) * value) for pair, value in super().kerning(glyphs).items()}

    pmfont.open_source = lambda path, px: MenuSource(open(path, "rb").read(), px)
    return pmfont.main([source, out, "--size", size,
                        *(part for characters_range in characters.split(",") for part in ("--range", characters_range)),
                        *(part for style in styles for part in ("--style", style))])


if __name__ == "__main__":
    sys.exit(main())
