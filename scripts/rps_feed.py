"""A made-up camera feed for testing rock, paper, scissors without people: two drawn hands, with fists between rounds. Never publish it as a person.
scripts/rps_feed.py OUT.mp4   Prints who wins each round."""
import subprocess, sys, numpy as np
from PIL import Image, ImageDraw, ImageFont
R = [('✊', '✌'), ('✋', '✊'), ('✋', '✌'), ('✌', '✌'), ('✊', '✋'), ('✌', '✋')]; N = {'✊': 'rock', '✋': 'paper', '✌': 'scissors'}; BEATS = {'✊': '✌', '✋': '✊', '✌': '✋'}
f = ImageFont.truetype('/System/Library/Fonts/Apple Color Emoji.ttc', 160); rng = np.random.default_rng(4)
def hand(c):
    h = Image.new('RGBA', (200, 200)); ImageDraw.Draw(h).text((10, 10), c + ('️' if c == '✌' else ''), font=f, embedded_color=True); return h
bg = Image.fromarray(np.stack([np.linspace(150 - k*18, 95 - k*12, 360)[:, None].repeat(640, 1) for k in range(3)], 2).astype(np.uint8)); ImageDraw.Draw(bg).rectangle([0, 290, 640, 360], fill=(92, 66, 48))
e = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '640x360', '-r', '24', '-i', '-', '-c:v', 'libx264', '-crf', '16', '-pix_fmt', 'yuv420p', sys.argv[1]], stdin=subprocess.PIPE)
t = 0.0
def show(a, b, secs, shake):
    global t
    for i in range(int(secs*24)):
        im = bg.copy(); y = 80 + (int(26*abs(np.sin(i/24*np.pi*1.6))) if shake else 0); im.paste(hand(a), (70, y), hand(a)); im.paste(hand(b).transpose(Image.FLIP_LEFT_RIGHT), (370, y), hand(b).transpose(Image.FLIP_LEFT_RIGHT))
        e.stdin.write(np.clip(np.asarray(im).astype(int) + rng.normal(0, 3, (360, 640, 1)), 0, 255).astype(np.uint8).tobytes()); t += 1/24
show('✊', '✊', 4, False)
for a, b in R:
    show('✊', '✊', 2.5, True); w = 'draw' if a == b else 'left' if BEATS[a] == b else 'right'; print(f'{t:5.1f}s left {N[a]}, right {N[b]}: {w}'); show(a, b, 2.5, False)
show('✊', '✊', 2, False); e.stdin.close(); e.wait()
