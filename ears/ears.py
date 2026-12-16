"""Listens for noground with a speech model on this computer. Reads 16 kHz mono 16-bit sound on stdin, writes JSON lines:
  {"draft": "..."}   you paused for a moment; a first guess at what you have said so far
  {"final": "..."}   you stopped talking
  {"stop": "..."}    you said stop; sent at once, without waiting for silence
Engines: parakeet (Apple silicon, parakeet-mlx; uses parakeet-cuda where MLX is missing), parakeet-cuda (NVIDIA parakeet-tdt-0.6b-v3 through transformers),
  nemotron (NVIDIA nemotron-speech-streaming-en-0.6b through transformers), whisper (faster-whisper, NVIDIA or CPU)."""
import argparse, json, re, sys, time
import numpy as np
p = argparse.ArgumentParser(); p.add_argument('--engine', default='parakeet'); p.add_argument('--model'); p.add_argument('--device', default='auto')
p.add_argument('--early', type=float, default=0.22, help='seconds of silence before a draft'); p.add_argument('--end', type=float, default=0.65, help='seconds of silence that end a sentence'); p.add_argument('--stats', action='store_true')
a = p.parse_args(); R = 16000; N = 480 # 30 ms steps
if a.engine == 'parakeet':
    try: import mlx.core
    except ImportError: a.engine = 'parakeet-cuda'
if a.engine in ('parakeet-cuda', 'nemotron'):
    import torch, transformers
    name = a.model or ('nvidia/parakeet-tdt-0.6b-v3' if a.engine == 'parakeet-cuda' else 'nvidia/nemotron-speech-streaming-en-0.6b')
    dev = a.device if a.device != 'auto' else ('cuda' if torch.cuda.is_available() else 'cpu')
    proc = transformers.AutoProcessor.from_pretrained(name)
    cls = transformers.ParakeetForTDT if a.engine == 'parakeet-cuda' else transformers.NemotronAsrStreamingForRNNT
    m = cls.from_pretrained(name, dtype=torch.float16 if dev == 'cuda' else torch.float32).to(dev).eval()
    @torch.inference_mode()
    def hear(x):
        f = proc(x, sampling_rate=R, return_tensors='pt').to(dev, m.dtype)
        return proc.batch_decode(m.generate(**f, max_new_tokens=600).sequences, skip_special_tokens=True)[0].strip()
elif a.engine == 'parakeet':
    import mlx.core as mx; from parakeet_mlx import from_pretrained; from parakeet_mlx.audio import get_logmel
    m = from_pretrained(a.model or 'mlx-community/parakeet-tdt-0.6b-v3')
    def hear(x): return m.generate(get_logmel(mx.array(x), m.preprocessor_config))[0].text.strip()
else:
    import ctypes, glob, site
    for lib in sorted(sum((glob.glob(d + '/nvidia/*/lib/*.so*') for d in site.getsitepackages()), []), key=lambda f: 'cudnn' in f):
        try: ctypes.CDLL(lib, mode=ctypes.RTLD_GLOBAL)
        except OSError: pass
    from faster_whisper import WhisperModel
    dev = a.device if a.device != 'auto' else 'cuda'
    try: m = WhisperModel(a.model or 'small.en', device=dev, compute_type='int8_float16' if dev == 'cuda' else 'int8'); list(m.transcribe(np.zeros(R, np.float32))[0])
    except Exception as e: print(f'no GPU for speech ({e}); using the processor', file=sys.stderr); m = WhisperModel(a.model or 'small.en', device='cpu', compute_type='int8', cpu_threads=4)
    def hear(x): return ' '.join(s.text.strip() for s in m.transcribe(x, language='en', beam_size=1, condition_on_previous_text=False, without_timestamps=True)[0]).strip()
hear(np.zeros(R, np.float32)) # the first call is slow
out = lambda **k: print(json.dumps(k), flush=True)
def is_stop(t): w = re.findall(r"[a-z']+", t.lower()); return 0 < len(w) <= 3 and 'stop' in w
out(ready=a.engine)
floor = 0.003; pre = []; buf = []; quiet = 0; loud = 0; pos = 0; drafted = None; looked = 0; cost = []
def now_text():
    t = time.time(); s = hear(np.concatenate(buf)); cost.append(time.time() - t); return s
while (b := sys.stdin.buffer.read(N * 2)) and len(b) == N * 2:
    x = np.frombuffer(b, np.int16).astype(np.float32) / 32768; pos += N; e = float(np.sqrt(np.mean(x * x)))
    on = e > max(0.006, floor * 2.8)
    if not on: floor = floor * 0.97 + e * 0.03 # follows the noise in the room
    elif not buf: floor = min(floor * 1.002, 0.05)
    if not buf:
        pre = (pre + [x])[-12:]; loud = loud + 1 if on else 0
        if loud >= 3: buf = list(pre); quiet = 0; drafted = None; looked = 0 # 90 ms of sound starts a sentence; keep what came just before it
        continue
    buf.append(x); quiet = 0 if on else quiet + N / R; said = len(buf) * N / R - quiet
    if quiet >= a.early and drafted is None:
        t = now_text(); drafted = t
        if is_stop(t): out(stop=t, at=pos / R); buf = []; loud = 0; continue
        if t: out(draft=t, at=pos / R)
    elif quiet == 0 and drafted is not None: drafted = None # still talking: the next pause gets a new draft
    elif said < 1.2 and quiet == 0 and said - looked > 0.3: # short words like "stop" should not wait for a pause
        looked = said; t = now_text()
        if is_stop(t): out(stop=t, at=pos / R); buf = []; loud = 0; continue
    if quiet >= a.end or said > 30:
        t = drafted if drafted is not None else now_text()
        if t: out(final=t, at=pos / R)
        buf = []; loud = 0
if buf: t = now_text(); t and out(final=t, at=pos / R)
if a.stats and cost: print(f'{len(cost)} transcriptions, median {np.median(cost)*1000:.0f} ms, worst {max(cost)*1000:.0f} ms', file=sys.stderr)
