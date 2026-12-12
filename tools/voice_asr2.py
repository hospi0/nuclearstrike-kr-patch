# -*- coding: utf-8 -*-
r"""지도 소리(WLD)·짧은 무전(AF) 중 번역 없는 조각 다시 받아쓰기(2026-12-10)
  조각 PCM(af_dump.spu) → demucs htdemucs 목소리 분리(tools/sep.py 방식) → large-v3 · 고유명사 프롬프트(movie_asr3) · VAD 켬
  → work/voice/voice_asr2.tsv (id  kind  sec  vrms  rrms  en_old  en_new)   vrms/rrms = 목소리/원음 세기(음악 고리 가리기용)
  C:/claude/utils/whisper-venv/Scripts/python.exe tools/voice_asr2.py"""
import os, sys, glob, struct, re
import numpy as np, torch
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import af_dump
from demucs.pretrained import get_model
from demucs.apply import apply_model
from faster_whisper import WhisperModel
PROMPT = ('Nuclear Strike radio. STRIKE, General Earle, Hack, Commander, Ace, Chief, Andrea, Naja, Nick, LeMonde, Cash, mate, Hwong, Kym, '
          'Pyongyang, Indocine, Lavu Royale, Yin Bi, DMZ, KPA, Super Apache, Huey, Harrier, LZ, SMFD, armor, fuel, ammo, return to base.')
DATA = os.path.join(ROOT, 'work', 'disc0', 'DATA')


def rd(p): return open(os.path.join(ROOT, p), encoding='utf-8').read().splitlines()


def todo():
    en2ko = {l.split('\t')[0] for l in rd('work/tr/ko_wld_en.tsv') if l.partition('\t')[2].strip()}
    ko = {l.split('\t')[0] for l in rd('work/tr/ko_af.tsv') if l.partition('\t')[2].strip()}
    out = []
    for l in rd('work/voice/wld_asr.tsv')[1:]:
        k, n, sr, sec, en = l.split('\t')
        if en not in en2ko: out.append(('wld', k, en))
    for l in rd('work/voice/af_asr2.tsv')[1:]:
        k, sr, sec, en = l.split('\t')
        if k not in ko: out.append(('af', k, en))
    return out


def pcm_of(kind, k):
    if kind == 'wld':
        m = re.match(r'(\w+)@([0-9A-F]+)_(\d+)$', k); d = open(os.path.join(DATA, m.group(1) + '.WLD'), 'rb').read()
        x, pc = int(m.group(2), 16), int(m.group(3))
    else:
        m = re.match(r'(\w+)_(AF\d)_(\d+)$', k); d = open(os.path.join(DATA, m.group(1) + '.' + m.group(2)), 'rb').read()
        x, pc = 0, int(m.group(3))
    size = struct.unpack_from('<I', d, x + 4)[0] if kind == 'wld' else len(d)
    n = struct.unpack_from('<H', d, x + 10)[0]
    E = [struct.unpack_from('<HHH', d, x + 0x14 + 6 * j) for j in range(n)]
    hl = struct.unpack_from('<H', d, x + 14)[0] + 0x1C; body = d[x + hl:x + size]; st = [e[2] for e in E] + [len(body)]
    pcm = af_dump.spu(body[st[pc]:st[pc + 1]]).astype(np.float32) / 32768; sr = max(1, E[pc][0]) * 126
    return pcm, sr


def main():
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    dm = get_model('htdemucs'); dm.eval()
    wm = WhisperModel('large-v3', device='cuda', compute_type='float16')
    out = open(os.path.join(ROOT, 'work', 'voice', 'voice_asr2.tsv'), 'w', encoding='utf-8')
    out.write('id\tkind\tsec\tvrms\trrms\ten_old\ten_new\n')
    for kind, k, old in todo():
        pcm, sr = pcm_of(kind, k)
        a = np.interp(np.arange(0, len(pcm), sr / 44100), np.arange(len(pcm)), pcm).astype(np.float32)
        a = np.concatenate([np.zeros(22050, np.float32), a, np.zeros(22050, np.float32)])   # 앞뒤 0.5초 여백(짧은 외침)
        with torch.no_grad():
            src = apply_model(dm, torch.from_numpy(np.stack([a, a]))[None], device=dev, split=True, overlap=0.25)[0]
        v = src[dm.sources.index('vocals')].mean(0).cpu().numpy()
        v16 = v[np.round(np.arange(0, len(v), 44100 / 16000)).astype(int).clip(0, len(v) - 1)].astype(np.float32)
        vr, rr = float(np.sqrt((v ** 2).mean())), float(np.sqrt((a ** 2).mean()))
        pk = float(np.abs(v16).max()) or 1.0
        seg, _ = wm.transcribe((v16 / pk * 0.9).astype(np.float32), language='en', beam_size=5, condition_on_previous_text=False,
                               initial_prompt=PROMPT, vad_filter=False)
        t = ' '.join(s.text.strip() for s in seg if s.text.strip())
        out.write('%s\t%s\t%.2f\t%.4f\t%.4f\t%s\t%s\n' % (k, kind, len(pcm) / sr, vr, rr, old, t)); out.flush()
        print(k, '%.1fs' % (len(pcm) / sr), '%.3f/%.3f' % (vr, rr), t[:80], flush=True)


if __name__ == '__main__':
    main()
