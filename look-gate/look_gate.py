"""Decides when a screen or camera picture is worth a look, and where. Reads raw RGB frames on stdin, writes JSON lines:
  {"ready": true, "device": "mps"}
  {"wake": 1.8, "x": 410, "y": 96, "w": 170, "h": 48, "t": 12.4}   something worth a look happened here (pixels of the input frame, t in seconds of input)
Feed it 5 frames a second. Example, a webcam on a Mac:
  ffmpeg -f avfoundation -framerate 30 -i 0 -vf fps=5,scale=640:360 -f rawvideo -pix_fmt rgb24 - | python look_gate.py --size 640x360
It never chooses an action; it only says "look here"."""
import argparse, json, math, os, sys
import numpy as np, torch, torch.nn.functional as F
from model import Gate, pool, GW, GH, TAUS, LAG, HOR
def load(name=None, device="auto"):
    """name: a folder, or a Hugging Face repo id such as "someone/look-gate" """
    from safetensors.torch import load_file
    d = name or os.path.dirname(os.path.abspath(__file__))
    if not os.path.isdir(d): from huggingface_hub import snapshot_download; d = snapshot_download(d, allow_patterns=["*.safetensors", "config.json"])
    if device == "auto": device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    g = Gate(); g.load_state_dict(load_file(os.path.join(d, "model.safetensors"))); return g.to(device).eval(), json.load(open(os.path.join(d, "config.json"))), device
class Stream:
    """One picture in, one score out. Keeps 1.6 s of codes and four running averages; gives the same numbers as Gate.clip."""
    def __init__(s, net, device): s.net, s.dev, s.z, s.slow, s.pred = net, device, [], None, []
    @torch.inference_mode()
    def step(s, rgb):                                        # rgb: H x W x 3, 0..255
        x = torch.from_numpy(np.array(rgb)).permute(2, 0, 1)[None].float(); x = F.interpolate(x, size=(GH * 14, GW * 14), **(dict(mode="area") if rgb.shape[1] >= GW * 14 else dict(mode="bilinear", align_corners=False))).to(s.dev) / 255
        z = s.net.code(x).float(); s.z = (s.z or [z] * max(LAG)) + [z]; s.z = s.z[-max(LAG) - 1:]
        if s.slow is None: s.slow = [z for _ in TAUS]
        S = [((z - s.pred[-h][i][0]).square().mean(-1) / s.pred[-h][i][1].exp()).clamp(min=1e-4).log() if len(s.pred) >= h else torch.zeros_like(z[..., 0]) for i, h in enumerate(HOR)]
        l = s.net.wake(z, s.slow, torch.stack(S, -1)).float(); s.slow = [e + (1 - math.exp(-.2 / t)) * (z - e) for e, t in zip(s.slow, TAUS)]; s.pred = (s.pred + [s.net.predict([s.z[-1 - k] for k in LAG])])[-max(HOR):]
        return float(pool(l)[0]), l[0].reshape(GH, GW).cpu().numpy()
def box(m, w, h):                                            # the patches around the strongest one that are nearly as strong
    j, i = np.unravel_index(m.argmax(), m.shape); on = m > m.max() - 2.; seen = {(j, i)}; todo = [(j, i)]
    while todo:
        a, b = todo.pop()
        for c in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
            if 0 <= c[0] < GH and 0 <= c[1] < GW and on[c] and c not in seen: seen.add(c); todo.append(c)
    a = np.array(sorted(seen)); y0, x0 = a.min(0); y1, x1 = a.max(0) + 1; return dict(x=round(x0 * w / GW), y=round(y0 * h / GH), w=round((x1 - x0) * w / GW), h=round((y1 - y0) * h / GH))
def main():
    p = argparse.ArgumentParser(); p.add_argument("--model", help="folder or Hugging Face repo id; default: next to this file"); p.add_argument("--size", default="640x360"); p.add_argument("--fps", type=float, default=5.); p.add_argument("--kind", default="screen", choices=["screen", "camera"]); p.add_argument("--threshold", type=float); p.add_argument("--gap", type=float, default=.6, help="seconds between wakes"); p.add_argument("--all", action="store_true", help="print every score"); p.add_argument("--device", default="auto"); a = p.parse_args()
    net, cfg, d = load(a.model, a.device); w, h = map(int, a.size.split("x")); th = cfg["threshold"][a.kind] if a.threshold is None else a.threshold; s = Stream(net, d); s.step(np.zeros((h, w, 3), np.uint8)); s = Stream(net, d); print(json.dumps(dict(ready=True, device=d)), flush=True); n = 0; last = -9.
    while True:
        b = sys.stdin.buffer.read(w * h * 3)
        if len(b) < w * h * 3: break
        v, m = s.step(np.frombuffer(b, np.uint8).reshape(h, w, 3)); t = n / a.fps; n += 1
        if a.all: print(json.dumps(dict(score=round(v, 3), t=round(t, 2))), flush=True)
        if v > th and t - last >= a.gap and n > 5: last = t; print(json.dumps(dict(wake=round(v - th, 2), **box(m, w, h), t=round(t, 2))), flush=True)
if __name__ == "__main__": main()
