# -*- coding: utf-8 -*-
r"""5차 동영상 받아쓰기(2026-12-12) — 하스피 «뉴클리어 동영상 아직도 자막없는게 많고 불완전해»
  1~4차는 «자막 없는 구간»만 잘라 받아써서, 놓친 대사·앞뒤가 잘린 자막이 남음.
  → 동영상 169개 «전체»를 원음·demucs 목소리 두 가지로 처음부터 끝까지 받아씀(VAD 끔, 낱말 시각, 프롬프트).
  → work/movie/full.tsv : name src start end text logprob nospeech vrms
  C:/claude/utils/whisper-venv/Scripts/python.exe tools/movie_full.py"""
import os, sys, wave
import numpy as np
from faster_whisper import WhisperModel
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from movie_asr4 import PROMPT, wav16


def main():
    names = [l.split('\t')[0] for l in open(os.path.join(ROOT, 'work', 'movie', 'list.tsv'), encoding='utf-8').read().splitlines()[1:]]
    m = WhisperModel('large-v3', device='cuda', compute_type='float16')
    out = open(os.path.join(ROOT, 'work', 'movie', 'full.tsv'), 'w', encoding='utf-8')
    out.write('name\tsrc\tstart\tend\ttext\tlogprob\tnospeech\tvrms\n')
    for n in names:
        a = wav16(n)
        vp = os.path.join(ROOT, 'work', 'vocals', n + '.npy')
        v = np.load(vp) if os.path.exists(vp) else None
        for src, x in (('원음', a), ('목소리', v)):
            if x is None: continue
            x = (x / (float(np.abs(x).max()) or 1) * 0.9).astype(np.float32)
            seg, _ = m.transcribe(x, language='en', beam_size=5, vad_filter=False, condition_on_previous_text=False,
                                  initial_prompt=PROMPT, word_timestamps=True)
            for q in seg:
                t = q.text.strip()
                if not t: continue
                s, e = q.start, q.end
                if q.words:
                    s, e = q.words[0].start, q.words[-1].end
                vr = float(np.sqrt(np.mean(v[int(s * 16000):int(e * 16000)] ** 2))) if v is not None and e > s else 0.0
                out.write('%s\t%s\t%.2f\t%.2f\t%s\t%.3f\t%.3f\t%.4f\n' % (n, src, s, e, t, q.avg_logprob, q.no_speech_prob, vr))
            out.flush()
        print(n, flush=True)


if __name__ == '__main__':
    main()
