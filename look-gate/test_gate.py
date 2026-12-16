"""python test_gate.py : the streaming scores equal the offline ones, and speed on this machine."""
import time, numpy as np, torch; from look_gate import load, Stream; from model import pool, GW, GH
net, cfg, d = load(); r = np.random.default_rng(0); f = np.repeat(r.integers(0, 255, (1, 196, 336, 3), np.uint8), 40, 0); f[20:, 50:90, 100:200] = 230; s = Stream(net, d); a = [s.step(x)[0] for x in f]
with torch.inference_mode(): b = pool(net.clip(torch.from_numpy(f).to(d).permute(0, 3, 1, 2)[None].float() / 255)[0][0]).float().cpu().numpy()
print("largest difference between streaming and offline", float(np.abs(np.array(a) - b).max())); assert np.abs(np.array(a) - b).max() < .05
g = r.integers(0, 255, (360, 640, 3), np.uint8); [s.step(g) for _ in range(10)]; T = []
for _ in range(60): t = time.perf_counter(); s.step(g); T.append((time.perf_counter() - t) * 1000)
print(f"{d}: median {np.median(T):.1f} ms a frame, slowest of 60 {max(T):.1f} ms")
