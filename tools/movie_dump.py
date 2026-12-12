# -*- coding: utf-8 -*-
"""FSV·WVE 전부 소리 → work/movie/wav/<이름>.wav(왼·오른 섞은 모노 22,050 Hz, fsv_audio mode 0 = 채널 반씩) + work/movie/list.tsv. 2026-12-10"""
import os, sys, wave
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import disc, fsv_audio
import numpy as np
p = disc.bin_path(0); od = os.path.join(ROOT, 'work', 'movie', 'wav'); os.makedirs(od, exist_ok=True)
rows = []
f = open(p, 'rb')
for n, l, s in disc.files(p):
    if not n.endswith(('.FSV', '.WVE')): continue
    d = disc.sec(f, l, (s + 2047) // 2048)[:s]
    L, R = fsv_audio.decode(d, 0)
    nm = n.split('/')[-1].split('.')[0]
    w = wave.open(os.path.join(od, nm + '.wav'), 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050); w.writeframes(((L.astype(np.int32) + R.astype(np.int32)) // 2).astype(np.int16).tobytes()); w.close()
    rows.append((nm, round(len(L) / 22050, 2), round(float(np.abs(L.astype(np.float64)).mean()), 1)))
    print(*rows[-1], flush=True)
open(os.path.join(ROOT, 'work', 'movie', 'list.tsv'), 'w', encoding='utf-8').write('name\tsec\tlevel\n' + ''.join('%s\t%s\t%s\n' % r for r in rows))
print(len(rows), '개', round(sum(r[1] for r in rows) / 60, 1), '분')
