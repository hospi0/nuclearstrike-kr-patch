# -*- coding: utf-8 -*-
"""work/movie/wav/*.wav 받아쓰기(위스퍼 large-v3, VAD 끔) → work/movie/asr.tsv (name start end en). 2026-12-10
  C:/claude/utils/whisper-venv/Scripts/python.exe tools/movie_asr.py"""
import os, glob, wave
import numpy as np
from faster_whisper import WhisperModel
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROMPT = ('Nuclear Strike. STRIKE, STRIKE.net, General Earle, Hack, Commander, Ace, Chief, Andrea Grey, Naja Hana, Nick Arnold, '
          'Colonel LeMonde, Cold Harding Cash, Napoleon Hwong, Kym, Pyongyang, Indocine, Lavu Royale, Yin Bi, Octad, DMZ, KPA, ROK, '
          'Super Apache, Sea Apache, Comanche, Huey, Harrier, Havoc, Hokum, Sea Shadow, LZ, SMFD, Smart Armor, Shiva\'s Dagger, Tiger Mountain.')
m = WhisperModel('large-v3', device='cuda', compute_type='float16')
out = open(os.path.join(ROOT, 'work', 'movie', 'asr2.tsv'), 'w', encoding='utf-8'); out.write('name\tstart\tend\ten\n')
for p in sorted(glob.glob(os.path.join(ROOT, 'work', 'movie', 'wav', '*.wav'))):
    w = wave.open(p); r = w.getframerate()
    a = np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(np.float32) / 32768
    n = int(len(a) * 16000 / r); a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)
    seg, _ = m.transcribe(a, language='en', beam_size=5, condition_on_previous_text=False, vad_filter=False, initial_prompt=PROMPT)
    nm = os.path.basename(p)[:-4]; k = 0
    for s in seg: out.write('%s\t%.2f\t%.2f\t%s\n' % (nm, s.start, s.end, s.text.strip())); k += 1
    out.flush(); print(nm, k, flush=True)
