"""Draw the three-lobed print at build time. No client-side graphics code."""
from math import cos, sin, tau


def point(t, u):
    radius = 100 + 22 * sin(3 * u + t)
    return (radius * cos(u) + 42 * cos(t + u) + 20 * sin(u - t),
            radius * sin(u) + 42 * sin(t + u) + 23 * cos(u - t))


def illustration():
    lines = [[point(tau * a / 75, tau * b / 180) for b in range(180)]
             for a in range(75)]
    xs, ys = zip(*(p for line in lines for p in line))
    x0, y0 = min(xs), min(ys)
    dx, dy = 398 / (max(xs) - x0), 372 / (max(ys) - y0)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 398" '
           'fill="none" stroke="#183fbb" stroke-width="0.98">']
    for line in lines:
        coords = " ".join(f"{11+(x-x0)*dx:.1f},{13+(y-y0)*dy:.1f}" for x, y in line)
        svg.append(f'  <path d="M{coords}Z"/>')
    return "\n".join(svg + ["</svg>", ""])
