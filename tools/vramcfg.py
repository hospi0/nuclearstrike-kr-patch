# -*- coding: utf-8 -*-
"""작전별 VRAM 칸 설정표(0x80084134·0x80084114 [작전], 칸 설정 0x8005B680) → 칸 지도. 2026-12-10
  줄 = (u16 폭(하프워드), u16 높이, 위치 목록 포인터), 폭 0 끝. 위치 (x,y) s16, (0,0) 끝, 음수 (−n,−m) = 앞 칸부터 n×m 격자.
  python tools/vramcfg.py [x0 y0 x1 y1]  → 작전마다 그 사각형과 겹치는 칸"""
import struct, sys, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = open(os.path.join(ROOT, 'work', 'disc0', 'SLUS_005.18'), 'rb').read(); BASE = 0x80010000 - 0x800
u32 = lambda a: struct.unpack_from('<I', B, a - BASE)[0]
s16 = lambda a: struct.unpack_from('<h', B, a - BASE)[0]
u16 = lambda a: struct.unpack_from('<H', B, a - BASE)[0]
TABS = (0x80084134, 0x80084114)

def slots(tab):
    out = []
    while u16(tab):
        w, h, p = u16(tab), u16(tab + 2), u32(tab + 4); last = None
        while True:
            x, y = s16(p), s16(p + 2); p += 4
            if x == 0 and y == 0: break
            if x < 0:
                lx, ly = last
                for j in range(-y):
                    for i in range(-x):
                        if i or j: out.append((lx + i * w, ly + j * h, w, h, tab))
            else:
                out.append((x, y, w, h, tab)); last = (x, y)
        tab += 8
    return out

def mission(m):
    r = []
    for t in TABS:
        a = u32(t + 4 * m)
        if a: r += slots(a)
    return r

if __name__ == '__main__':
    R = list(map(int, sys.argv[1:5])) if len(sys.argv) > 4 else [704, 256, 960, 384]
    for m in range(7):
        ss = mission(m)
        hit = [s for s in ss if s[0] < R[2] and s[0] + s[2] > R[0] and s[1] < R[3] and s[1] + s[3] > R[1]]
        print('작전', m, '칸', len(ss), '겹침', len(hit), sorted(set((s[2], s[3]) for s in hit)), hit[:4])
