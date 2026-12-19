"""Draw my mark, an egret standing on one wheel, and write it as silkscreen footprints and as an SVG.
Plain Python with shapely and matplotlib; the lettering is Century Gothic Bold. Only run this to change the mark."""
from pathlib import Path

import numpy as np
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath
from shapely.affinity import rotate, scale, translate
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parents[1]
THIN = 0.17            # nothing on the board is drawn narrower than this, mm


def curve(points, n=40):
    """A chain of cubic curves: the start, then two handles and an end for each piece."""
    out, a = [], np.array(points[0], float)
    for i in range(1, len(points), 3):
        b, c, d = (np.array(p, float) for p in points[i:i + 3])
        t = np.linspace(0, 1, n)[:, None]
        out += list((1 - t)**3 * a + 3 * (1 - t)**2 * t * b + 3 * (1 - t) * t**2 * c + t**3 * d)
        a = d
    return out


def brush(points, widths):
    """A stroke that swells and tapers."""
    p = np.array(curve(points))
    p = p[np.r_[True, np.hypot(*np.diff(p, axis=0).T) > 1e-6]]
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    w = np.interp(s / s[-1], np.linspace(0, 1, len(widths)), widths)
    dots = [Point(q).buffer(r / 2) for q, r in zip(p, w)]
    return unary_union([unary_union(pair).convex_hull for pair in zip(dots, dots[1:])])


def line(*points, width):
    return LineString(points).buffer(width / 2)


def word(text, height, gap):
    font = FontProperties(family="Century Gothic", weight="bold")
    size = height / TextPath((0, 0), "H", size=400, prop=font).get_extents().height
    out, x = [], 0
    for letter in text:
        g = Polygon()
        for q in TextPath((0, 0), letter, size=400, prop=font).to_polygons(closed_only=True):
            g = g.symmetric_difference(Polygon(q).buffer(0))
        g = scale(g, size, size, origin=(0, 0))
        out.append(translate(g, x - g.bounds[0]))
        x += g.bounds[2] - g.bounds[0] + gap
    return unary_union(out)


def egret(width):
    """The mark at a given width in mm, centred on the origin, y up. Small sizes get heavier thin lines."""
    f = width / 19.7
    least = THIN / f

    def w(v):
        return max(v, least)

    body = Polygon(curve([(4.75, 6.35), (5.15, 5.0), (3.9, 3.75), (2.45, 3.85), (1.6, 3.85), (.8, 3.45), (.1, 2.9),
                          (.55, 4.1), (1.35, 5.5), (2.75, 6.25), (3.5, 6.65), (4.35, 6.85), (4.75, 6.35)])).buffer(0)
    neck = brush([(4.1, 5.7), (5.1, 6.9), (5.55, 7.5), (5.0, 8.35), (4.45, 9.2), (4.2, 9.9), (5.25, 10.45)], [1.5, .72, .5, .5, .62])
    head = rotate(scale(Point(5.45, 10.45).buffer(.5), 1.25, .85), -8)
    beak = brush([(5.7, 10.42), (6.6, 10.3), (7.6, 10.12), (8.5, 9.95)], [.62, .4, w(.1)])
    crest = brush([(5.1, 10.75), (4.5, 11.0), (4.0, 10.9), (3.35, 10.45)], [w(.34), w(.22), w(.16)])
    legs = [line((3.1, 4.2), (3.1, 1.95), width=w(.26)), line((2.7, 4.2), (3.95, 3.15), (2.95, 2.72), width=w(.24))]
    wheel = [Point(3.1, .95).buffer(1.02, 64).difference(Point(3.1, .95).buffer(1.02 - w(.28), 64)), Point(3.1, .95).buffer(max(.2, .75 * least))]
    ground = line((.2, -.2), (6.6, -.2), width=w(.2))
    wing = brush([(4.2, 5.15), (3.4, 4.5), (2.3, 4.4), (1.15, 4.0)], [w(.2), w(.24), w(.18)])
    eye = Point(5.66, 10.5).buffer(max(.1, .5 * least))
    bird = unary_union([body, neck, head, beak, crest, ground] + legs + wheel).difference(unary_union([wing, eye]))

    first = word("SIYUN", 2.5, .62)
    wide = first.bounds[2] - first.bounds[0]
    plain = word("CHEN", 2.5, 0)
    last = word("CHEN", 2.5, (wide - plain.bounds[2] + plain.bounds[0]) / 3)
    name = [translate(g, 9.6 - g.bounds[0], y - g.bounds[1]) for g, y in ((first, 4.75), (last, 1.2))]
    rule = line((9.7, 4.23), (9.5 + wide, 4.23), width=w(.2))
    mark = scale(unary_union([bird, rule] + name), f, f, origin=(0, 0))
    a = mark.bounds
    return translate(mark, -(a[0] + a[2]) / 2, -(a[1] + a[3]) / 2)


def pieces(shape):
    """KiCad polygons have no holes: cut through every hole, with a hair of overlap so that no seam shows."""
    for p in getattr(shape, "geoms", [shape]):
        if not p.interiors:
            yield p
            continue
        x, a = p.interiors[0].centroid.x, p.bounds
        for part in (box(a[0] - 1, a[1] - 1, x + .004, a[3] + 1), box(x - .004, a[1] - 1, a[2] + 1, a[3] + 1)):
            yield from pieces(p.intersection(part))


def footprint(name, width, side):
    mark = egret(width).simplify(.004)
    a = mark.bounds
    flip = -1 if side == "B" else 1          # the back is seen from behind
    data = [f'(footprint "{name}" (version 20260206) (generator "logo") (layer "{side}.Cu")',
            '(attr board_only exclude_from_pos_files exclude_from_bom allow_missing_courtyard)',
            f'(property "Reference" "LOGO" (at 0 {a[3] + 1.5:.2f}) (layer "{side}.Fab") (hide yes) (effects (font (size 1 1) (thickness 0.15))))',
            f'(property "Value" "{name}" (at 0 {a[3] + 3:.2f}) (layer "{side}.Fab") (hide yes) (effects (font (size 1 1) (thickness 0.15))))']
    for p in pieces(mark):
        if p.area > 1e-6:
            xy = " ".join(f"(xy {flip * x:.4f} {-y:.4f})" for x, y in p.exterior.coords[:-1])
            data.append(f'(fp_poly (pts {xy}) (stroke (width 0) (type solid)) (fill yes) (layer "{side}.SilkS"))')
    (HERE / "mainboard.pretty" / (name + ".kicad_mod")).write_text("\n".join(data + [")\n"]), encoding="utf8")
    lost = mark.difference(mark.buffer(-.075 * .97).buffer(.075 * .97).buffer(.02)).area
    gaps = mark.buffer(.07).buffer(-.07).difference(mark.buffer(.02)).area
    print("%s: %.1f x %.1f mm, lost below 0.15 mm: %.3f mm2, gaps that could close: %.3f mm2" % (name, a[2] - a[0], a[3] - a[1], lost, gaps))


def svg(path, width=200):
    mark = egret(19.7)
    a = mark.bounds
    d = "".join("M" + "L".join(f"{x - a[0]:.3f},{a[3] - y:.3f}" for x, y in r.coords[:-1]) + "Z" for p in getattr(mark, "geoms", [mark]) for r in [p.exterior, *p.interiors])
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}mm" viewBox="0 0 {a[2] - a[0]:.3f} {a[3] - a[1]:.3f}"><path fill="currentColor" fill-rule="evenodd" d="{d}"/></svg>\n', encoding="utf8")


if __name__ == "__main__":
    footprint("Logo_Egret_12mm_Front", 12.0, "F")
    footprint("Logo_Egret_14mm_Front", 14.2, "F")
    footprint("Logo_Egret_20mm_Back", 20.0, "B")
    svg(HERE / "images" / "egret.svg") if (HERE / "images").is_dir() else svg(HERE / "egret.svg")
