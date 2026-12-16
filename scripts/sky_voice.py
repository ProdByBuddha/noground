"""Makes the spoken lines with Kokoro, an open speech model (Apache 2.0). Run with a Python that has kokoro_onnx. scripts/sky_voice.py NAME..."""
import sys, pathlib, wave, numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).parent)); from sky_demos import DEMOS; from kokoro_onnx import Kokoro
root = pathlib.Path(__file__).parent.parent; m = pathlib.Path.home()/'.cache/hyperframes/tts'; k = Kokoro(str(m/'models/kokoro-v1.0.onnx'), str(m/'voices/voices-v1.0.bin'))
for n in sys.argv[1:] or DEMOS:
    d = root/'runs/sky-voice'/n; d.mkdir(parents=True, exist_ok=True)
    for f in d.iterdir(): f.unlink()
    for i, (_, t) in enumerate(DEMOS[n].get('say', [])):
        x, r = k.create(t, voice='am_michael', speed=1.08, lang='en-us'); on = np.where(np.abs(x) > 0.01)[0]; x = x[max(0, on[0] - 800):on[-1] + 1200]
        for rate, name in ((16000, 'mic'), (48000, 'cut')):
            y = np.interp(np.arange(int(len(x)*rate/r))*r/rate, np.arange(len(x)), x)
            with wave.open(str(d/f'{i:02}-{name}.wav'), 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes((np.clip(y*0.9, -1, 1)*32767).astype('<i2').tobytes())
        print(n, i, round(len(x)/r, 2), t)
