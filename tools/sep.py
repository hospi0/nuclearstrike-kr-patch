# -*- coding: utf-8 -*-
r"""동영상 소리에서 목소리만 분리(demucs htdemucs) → work/vocals/<이름>.npy (16 kHz 모노 float32)
  (백물어·게임 천국 tools/sep.py 에서 가져옴 2026-12-10 — 원본 = work/movie/wav/<이름>.wav, GPU 있으면 GPU)
  12-10 하스피 «명확한 대사들인데 너무 많이 안 나와» — 음악·효과음 때문에 받아쓰기가 엉망이던 185구간 다시.
  C:\claude\utils\whisper-venv\Scripts\python.exe tools/sep.py [이름…]   (없으면 전부, 이미 있으면 건너뜀)"""
import glob, os, sys, wave
import numpy as np
import torch
from demucs.pretrained import get_model
from demucs.apply import apply_model
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'work', 'vocals')


def source(k):
    w = wave.open(os.path.join(ROOT, 'work', 'movie', 'wav', k + '.wav')); sr = w.getframerate(); ch = w.getnchannels()
    x = np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(np.float32).reshape(-1, ch) / 32768
    x = np.stack([np.interp(np.arange(0, len(x), sr / 44100), np.arange(len(x)), x[:, c % ch]) for c in (0, 1)]).astype(np.float32)
    return x


def main():
    os.makedirs(OUT, exist_ok=True)
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    m = get_model('htdemucs'); m.eval()
    names = sys.argv[1:] or sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(ROOT, 'work', 'movie', 'wav', '*.wav')))
    for k in names:
        if os.path.exists(os.path.join(OUT, k + '.npy')): continue
        a = source(k)
        with torch.no_grad():
            src = apply_model(m, torch.from_numpy(np.ascontiguousarray(a))[None], device=dev, split=True, overlap=0.25)[0]
        v = src[m.sources.index('vocals')].mean(0).cpu().numpy()
        v16 = v[np.round(np.arange(0, len(v), 44100 / 16000)).astype(int).clip(0, len(v) - 1)]
        np.save(os.path.join(OUT, k + '.npy'), v16.astype(np.float32))
        print('%s %.1fs vocals rms %.4f / 원래 %.4f' % (k, len(v) / 44100, np.sqrt((v ** 2).mean()), np.sqrt((a.mean(0) ** 2).mean())), flush=True)


if __name__ == '__main__':
    main()
