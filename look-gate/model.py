"""GateJEPA: per-patch video features, a predictor that also says how wrong it expects to be, and a wake head."""
import math, torch, torch.utils.checkpoint, torch.nn as nn, torch.nn.functional as F
GW, GH, TAUS, LAG, HOR = 24, 14, (.3, 1., 4., 15.), (0, 1, 2, 4, 8), (1, 5)
class Block(nn.Module):
    def __init__(s, d=192, h=3, m=768): super().__init__(); s.heads = h; s.n1 = nn.LayerNorm(d); s.qkv = nn.Linear(d, 3 * d); s.proj = nn.Linear(d, d); s.n2 = nn.LayerNorm(d); s.fc1 = nn.Linear(d, m); s.fc2 = nn.Linear(m, d)
    def forward(s, x):
        B, N, C = x.shape; q, k, v = s.qkv(s.n1(x)).reshape(B, N, 3, s.heads, C // s.heads).permute(2, 0, 3, 1, 4); x = x + s.proj(F.scaled_dot_product_attention(q, k, v).transpose(1, 2).reshape(B, N, C)); return x + s.fc2(F.gelu(s.fc1(s.n2(x))))
class Encoder(nn.Module):                                   # same layout and names as the ViT-Tiny/14 in Trevor's 18M JEPA, so its weights load directly
    def __init__(s): super().__init__(); s.embed = nn.Conv2d(3, 192, 14, 14); s.cls = nn.Parameter(torch.zeros(1, 1, 192)); s.pos = nn.Parameter(torch.zeros(1, 257, 192)); s.blocks = nn.ModuleList([Block() for _ in range(12)]); s.norm = nn.LayerNorm(192)
    def forward(s, x):                                      # [N,3,196,336] in 0..1 -> patch tokens [N,336,192]
        x = (x - x.new_tensor([.485, .456, .406]).view(1, 3, 1, 1)) / x.new_tensor([.229, .224, .225]).view(1, 3, 1, 1); x = s.embed(x).flatten(2).transpose(1, 2)
        p = s.pos[:, 1:].reshape(1, 16, 16, 192).permute(0, 3, 1, 2); p = F.interpolate(p.float(), size=(GH, GW), mode="bilinear", align_corners=False).flatten(2).transpose(1, 2); x = torch.cat([(s.cls + s.pos[:, :1]).expand(len(x), -1, -1), x + p.to(x.dtype)], 1)
        for b in s.blocks: x = torch.utils.checkpoint.checkpoint(b, x, use_reentrant=False) if s.training and torch.is_grad_enabled() else b(x)   # trades time for memory while training
        return s.norm(x)[:, 1:]
def near(d, o): return nn.Sequential(nn.Conv2d(d, o, 1), nn.GELU(), nn.Conv2d(o, o, 3, padding=1, groups=o), nn.Conv2d(o, o, 1), nn.GELU())
class Gate(nn.Module):
    def __init__(s, q=96, w=128):
        super().__init__(); s.q = q; s.encoder = Encoder(); s.proj = nn.Linear(192, q); s.pred = near(q * len(LAG), 192); s.pout = nn.Conv2d(192, (q + 1) * len(HOR), 1); n = len(TAUS); s.inp = near(q * (n + 1) + n + len(HOR), w); s.mix = near(w * 2, w); s.out = nn.Conv2d(w, 1, 1)
    def code(s, x): return s.proj(s.encoder(x))              # [N,336,q]
    def predict(s, hist):                                    # hist: list of [N,336,q] at the lags -> per horizon (mean, log variance)
        g = lambda t: t.transpose(1, 2).reshape(len(t), -1, GH, GW); o = s.pout(s.pred(torch.cat([g(hist[0])] + [g(hist[0] - h) for h in hist[1:]], 1))).flatten(2).transpose(1, 2); return [(hist[0] + o[..., i * (s.q + 1):i * (s.q + 1) + s.q], o[..., i * (s.q + 1) + s.q].clamp(-6, 6)) for i in range(len(HOR))]
    def wake(s, z, slow, sur):                               # z [N,336,q], slow: EMAs at each time scale, sur: log surprise [N,336,2] -> logits per patch
        d = [z - e for e in slow]; x = torch.cat([z * .5] + d + [t.norm(dim=-1, keepdim=True) / s.q ** .5 for t in d] + [sur * .3], -1).transpose(1, 2).reshape(len(z), -1, GH, GW); h = s.inp(x); return s.out(s.mix(torch.cat([h, h.mean((2, 3), keepdim=True).expand_as(h)], 1))).flatten(1)
    def clip(s, x):                                          # training and offline scoring: x [B,T,3,H,W]
        B, T = x.shape[:2]; z = s.code(x.flatten(0, 1)).float().reshape(B, T, -1, s.q); m = max(LAG); p = torch.cat([z[:, :1].expand(-1, m, -1, -1), z], 1); P = s.predict([p[:, m - l:m - l + T].flatten(0, 1) for l in LAG]); P = [(a.float().reshape(z.shape), b.float().reshape(B, T, -1)) for a, b in P]; S = []
        for (a, v), h in zip(P, HOR): e = (z[:, h:] - a[:, :-h]).square().mean(-1); S.append(F.pad((e / v[:, :-h].exp()).clamp(min=1e-4).log(), (0, 0, h, 0)))
        slow = []
        for tau in TAUS:
            a = 1 - math.exp(-.2 / tau); e = z[:, 0]; o = []
            for t in range(T): o.append(e); e = e + a * (z[:, t] - e)
            slow.append(torch.stack(o, 1).flatten(0, 1))
        l = s.wake(z.flatten(0, 1), slow, torch.stack(S, -1).flatten(0, 1)).float().reshape(B, T, -1); return l, z, P
def pool(l): return torch.logsumexp(l, -1) - math.log(GW * GH) / 2
