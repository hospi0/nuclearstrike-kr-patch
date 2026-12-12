# -*- coding: utf-8 -*-
"""무전 음성 AXA_00~09.XA(32채널 교차, 부머리 (1, 채널, 0x64, 4) = 모노 18.9 kHz) → work/voice/xa/AXA_nn_cc.wav + work/voice/xa.tsv
  채널 하나 = 클립 하나(소비에트 PS1 docs §9). 섹터를 채널별로 모아 ffmpeg psxstr 로 풂(게임 천국 tools/xa_dump.py 방식). 2026-12-10
  python tools/xa_dump.py"""
import os, sys, subprocess, tempfile, shutil, wave
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import disc
FF = r'C:\claude\utils\ps1\ffmpeg.exe'


def main():
    p = disc.bin_path(0); fs = {n: (l, s) for n, l, s in disc.files(p)}
    od = os.path.join(ROOT, 'work', 'voice', 'xa'); os.makedirs(od, exist_ok=True)
    f = open(p, 'rb'); tmp = tempfile.mkdtemp(); rows = []
    try:
        for n in sorted(k for k in fs if os.path.basename(k).startswith('AXA_')):
            l, s = fs[n]; ns = (s + 2047) // 2048
            f.seek(l * 2352); raw = f.read(ns * 2352)
            ch = {}
            for k in range(ns):
                sec = raw[k * 2352:(k + 1) * 2352]
                if sec[18] & 4: ch.setdefault(sec[17], []).append(sec)
            base = os.path.basename(n).split('.')[0]
            for c, secs in sorted(ch.items()):
                q = os.path.join(tmp, 'c.str'); open(q, 'wb').write(b''.join(secs))
                w = os.path.join(od, '%s_%02d.wav' % (base, c))
                r = subprocess.run([FF, '-v', 'error', '-y', '-f', 'psxstr', '-i', q, w], capture_output=True)
                if r.returncode: print('건너뜀', base, c, len(secs), '섹터'); continue
                with wave.open(w) as wv: rows.append((base, c, len(secs), wv.getframerate(), round(wv.getnframes() / wv.getframerate(), 2)))
    finally:
        shutil.rmtree(tmp)
    open(os.path.join(ROOT, 'work', 'voice', 'xa.tsv'), 'w', encoding='utf-8').write(
        'axa\tch\tsectors\thz\tsec\n' + ''.join('\t'.join(map(str, r)) + '\n' for r in rows))
    print(len(rows), '클립', round(sum(r[4] for r in rows) / 60, 1), '분')


if __name__ == '__main__':
    main()
