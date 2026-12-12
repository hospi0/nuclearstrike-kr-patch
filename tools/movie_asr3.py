# -*- coding: utf-8 -*-
"""3차 동영상 받아쓰기(2026-12-10) — demucs 목소리(work/vocals/<이름>.npy, tools/sep.py)로 large-v3 · 고유명사 프롬프트 · VAD 켬
  12-10 하스피 «명확한 대사들인데 너무 많이 안 나와» — 2판(음악 섞인 원음)에서 번역 못 붙인 185구간 다시.
  C:/claude/utils/whisper-venv/Scripts/python.exe tools/movie_asr3.py [이름…] → work/movie/asr3.tsv (name start end en)"""
import os, sys, glob
import numpy as np
from faster_whisper import WhisperModel
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROMPT = ('Nuclear Strike. STRIKE, STRIKE.net, General Earle, Hack, Commander, Ace, Chief, Andrea Grey, Naja Hana, Nick Arnold, '
          'Colonel LeMonde, Cold Harding Cash, Napoleon Hwong, Kym, Pyongyang, Indocine, Lavu Royale, Yin Bi, Octad, DMZ, KPA, ROK, '
          'Super Apache, Sea Apache, Comanche, Huey, Harrier, Havoc, Hokum, Sea Shadow, LZ, SMFD, Smart Armor, Shiva\'s Dagger, Tiger Mountain.')
m = WhisperModel('large-v3', device='cuda', compute_type='float16')
names = sys.argv[1:] or sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(ROOT, 'work', 'vocals', '*.npy')))
out = open(os.path.join(ROOT, 'work', 'movie', 'asr3.tsv'), 'w', encoding='utf-8'); out.write('name\tstart\tend\ten\n')
for nm in names:
    a = np.load(os.path.join(ROOT, 'work', 'vocals', nm + '.npy'))
    pk = float(np.abs(a).max()) or 1.0
    a = (a / pk * 0.9).astype(np.float32)                      # 목소리만 남아 작아진 소리 키움
    seg, _ = m.transcribe(a, language='en', beam_size=5, condition_on_previous_text=False, initial_prompt=PROMPT,
                          vad_filter=True, vad_parameters=dict(min_silence_duration_ms=400, speech_pad_ms=200))
    k = 0
    for s in seg:
        t = s.text.strip()
        if t: out.write('%s\t%.2f\t%.2f\t%s\n' % (nm, s.start, s.end, t)); k += 1
    out.flush(); print(nm, k, flush=True)
