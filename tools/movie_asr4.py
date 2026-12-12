# -*- coding: utf-8 -*-
r"""4차 동영상 받아쓰기(2026-12-10 밤) — 하스피 «동영상 보면 꽤 또렷한 것도 없던데»
  3차(demucs 목소리)가 저음질 원음에서 오히려 뭉갠 경우(CP01A «Nick's dead…» → «Next day…»)가 있어,
  자막 없는 구간(work/movie/gap_voice.tsv = 목소리 세기로 찾은 것 + asr3 미번역 구간)을
  원음(work/movie/wav)·목소리(work/vocals) 두 가지로, 앞뒤 0.6초 여유 두고 VAD 끄고 받아씀.
  → work/movie/asr4.tsv (name start end src en)   C:/claude/utils/whisper-venv/Scripts/python.exe tools/movie_asr4.py"""
import os, sys, glob, re, wave, collections
import numpy as np
from faster_whisper import WhisperModel
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROMPT = ('Nuclear Strike. STRIKE, General Earle, Hack, Commander, Ace, Chief, Andrea Grey, Naja Hana, Nick Arnold, '
          'Colonel LeMonde, Cash, Hwong, Kym, Pyongyang, Indocine, DMZ, Super Apache, Comanche, Harrier, Sea Shadow, LZ.')


def wav16(n):
    w = wave.open(os.path.join(ROOT, 'work', 'movie', 'wav', n + '.wav')); sr = w.getframerate()
    a = np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(np.float32) / 32768
    return np.interp(np.arange(0, len(a), sr / 16000), np.arange(len(a)), a).astype(np.float32)


def segs():
    ko = collections.defaultdict(list)
    for p in sorted(glob.glob(os.path.join(ROOT, 'work', 'tr', 'ko_mv_*.tsv'))):
        for l in open(p, encoding='utf-8').read().splitlines():
            k, _, v = l.partition('\t'); m = re.match(r'(\w+)@([\d.]+)-([\d.]+)$', k)
            if m and v.strip(): ko[m.group(1)].append((float(m.group(2)), float(m.group(3))))
    S = [tuple([l.split('\t')[0]] + [float(x) for x in l.split('\t')[1:3]]) for l in open(os.path.join(ROOT, 'work', 'movie', 'gap_voice.tsv'), encoding='utf-8').read().splitlines()[1:]]
    for l in open(os.path.join(ROOT, 'work', 'movie', 'asr3.tsv'), encoding='utf-8').read().splitlines()[1:]:
        n, s, e, t = l.split('\t'); s, e = float(s), float(e)
        if not any(a < e - 0.1 and b > s + 0.1 for a, b in ko[n]) and not any(x[0] == n and x[1] < e and x[2] > s for x in S): S.append((n, s, e))
    return sorted(S)


def main():
    m = WhisperModel('large-v3', device='cuda', compute_type='float16')
    out = open(os.path.join(ROOT, 'work', 'movie', 'asr4.tsv'), 'w', encoding='utf-8'); out.write('name\tstart\tend\tsrc\ten\n')
    cache = {}
    for n, s, e in segs():
        if n not in cache:
            vp = os.path.join(ROOT, 'work', 'vocals', n + '.npy')
            cache[n] = (wav16(n), np.load(vp) if os.path.exists(vp) else None)
        for src, a in zip(('원음', '목소리'), cache[n]):
            if a is None: continue
            x = a[max(0, int((s - 0.6) * 16000)):int((e + 0.6) * 16000)]
            if len(x) < 4000: continue
            x = (x / (float(np.abs(x).max()) or 1) * 0.9).astype(np.float32)
            for pr in (None, PROMPT):
                seg, _ = m.transcribe(x, language='en', beam_size=5, vad_filter=False, condition_on_previous_text=False, initial_prompt=pr)
                t = ' '.join(q.text.strip() for q in seg if q.text.strip())
                out.write('%s\t%.2f\t%.2f\t%s%s\t%s\n' % (n, s, e, src, '+프롬프트' if pr else '', t)); out.flush()
        print(n, s, e, flush=True)


if __name__ == '__main__':
    main()
