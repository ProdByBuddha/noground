"""Builds the noground logo files: vector mark, wordmark outlines, PNGs and the app icon."""
import sys, subprocess, pathlib
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
font, out = sys.argv[1], pathlib.Path(sys.argv[2])
O, W, K = '#FF4D00', '#F4F1EA', '#0B0B0E'
MARK = 'M0 0H42V14C52 3 66 -4 84 -4C120 -4 144 21 144 59V124H101L86 91L120 89L42 28V124H0Z'
f = TTFont(font); gs = f.getGlyphSet(); cm = f.getBestCmap(); upm = f['head'].unitsPerEm
def word(x, base, size):
    s = size/upm; pen = SVGPathPen(gs)
    for c in 'noground':
        g = cm[ord(c)]; gs[g].draw(TransformPen(pen, (s, 0, 0, -s, x, base))); x += gs[g].width*s - size*.018
    return pen.getCommands(), x
def save(name, w, h, body): (out/name).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {h:.0f}" width="{w:.0f}" height="{h:.0f}">{body}</svg>\n')
for tag, ink in (('', W), ('-dark', K)):
    d, end = word(206, 138, 150)
    save(f'noground-logo{tag}.svg', end+20, 200, f'<path transform="translate(26 40)" fill="{O}" d="{MARK}"/><path fill="{ink}" d="{d}"/>')
save('noground-mark.svg', 184, 184, f'<path transform="translate(20 32)" fill="{O}" d="{MARK}"/>')
save('noground-icon.svg', 1024, 1024, f'<rect x="100" y="100" width="824" height="824" rx="186" fill="{K}"/><path transform="translate(274 310) scale(3.3)" fill="{O}" d="{MARK}"/>')
