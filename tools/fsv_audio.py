# -*- coding: utf-8 -*-
"""FSV·WVE(EA 'VLC0'·'MDEC'·'au00' 덩이, 큰 끝 u32 크기) 소리 → wav (2026-12-10)
  au 덩이: 머리 8 B(+2 u16 BE 샘플 위치, +4 08 00 02 00) + 자료. 채널마다 28샘플 = 머리 1 B(계수 번호<<4 | 시프트) + 14 B.
  python tools/fsv_audio.py <이름.FSV> [--mode N] → work/movie/<이름>.wav"""
import os, sys, struct, wave
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import disc
import numpy as np
C = [(0, 0), (240, 0), (460, -208), (392, -220)]


def chunks(d):
    o = 0
    while o + 8 <= len(d):
        t = d[o:o + 4]; n = struct.unpack('>I', d[o + 4:o + 8])[0]
        if n < 8: break
        yield t, d[o + 8:o + n]; o += n


def dec_block(b, st, hi_first=True):
    """15 B → 28 샘플"""
    c1, c2 = C[(b[0] >> 4) & 3]; sh = (b[0] & 0xF) + 8
    p1, p2 = st; out = []
    for x in b[1:15]:
        for nib in ((x >> 4, x & 0xF) if hi_first else (x & 0xF, x >> 4)):
            n4 = (nib ^ 8) - 8
            s = (n4 * (1 << (28 - sh)) + p1 * c1 + p2 * c2) >> 8         # ffmpeg adpcm_ea_r1 과 같은 식(shift = 20 − 낮은 니블)
            s = max(-32768, min(32767, s)); p2, p1 = p1, s; out.append(s)
    st[0], st[1] = p1, p2
    return out


EAT = [0, 240, 460, 392, 0, 0, -208, -220, 0, 1, 3, 4, 7, 8, 10, 11, 0, -1, -3, -4]


def decode_ea(d):
    """EA 고전 ADPCM(ffmpeg adpcm_ea 와 같은 방식): 30 B = 계수 1 B(왼 hi/오른 lo) + 시프트 1 B + 28 B(왼 hi·오른 lo 니블)"""
    L = []; R = []; cl = pl = cr = pr = 0
    for t, b in chunks(d):
        if not t.startswith(b'au'): continue
        pay = b[8:]
        for i in range(len(pay) // 30):
            blk = pay[i * 30:i * 30 + 30]
            c1l, c2l = EAT[blk[0] >> 4], EAT[(blk[0] >> 4) + 4]; c1r, c2r = EAT[blk[0] & 15], EAT[(blk[0] & 15) + 4]
            shl, shr = 20 - (blk[1] >> 4), 20 - (blk[1] & 15)
            for x in blk[2:30]:
                nl = ((x >> 4) ^ 8) - 8; nr = ((x & 15) ^ 8) - 8
                sl = (nl * (1 << shl) + cl * c1l + pl * c2l + 0x80) >> 8
                sr = (nr * (1 << shr) + cr * c1r + pr * c2r + 0x80) >> 8
                sl = max(-32768, min(32767, sl)); sr = max(-32768, min(32767, sr))
                pl, cl = cl, sl; pr, cr = cr, sr; L.append(sl); R.append(sr)
    return np.array(L, np.int16), np.array(R, np.int16)


def decode(d, mode=0):
    if mode == 2: return decode_ea(d)
    L = []; R = []; sl = [0, 0]; sr = [0, 0]
    for t, b in chunks(d):
        if not t.startswith(b'au'): continue
        pay = b[8:]; nb = len(pay) // 30; pay = pay[len(pay) - nb * 30:]      # 첫 덩이는 앞에 32 B 더 붙음 → 끝 맞춤
        if mode == 0:        # 채널 반씩
            h = nb * 15
            for i in range(nb): L += dec_block(pay[i * 15:i * 15 + 15], sl); R += dec_block(pay[h + i * 15:h + i * 15 + 15], sr)
        else:                # 블록마다 번갈아
            for i in range(nb): L += dec_block(pay[i * 30:i * 30 + 15], sl); R += dec_block(pay[i * 30 + 15:i * 30 + 30], sr)
    return np.array(L, np.int16), np.array(R, np.int16)


def read(nm):
    p = disc.bin_path(0)
    for n, l, s in disc.files(p):
        if n.endswith('/' + nm): return disc.sec(open(p, 'rb'), l, (s + 2047) // 2048)[:s]


def save(nm, L, R):
    od = os.path.join(ROOT, 'work', 'movie'); os.makedirs(od, exist_ok=True)
    w = wave.open(os.path.join(od, nm.split('.')[0] + '.wav'), 'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(22050)
    w.writeframes(np.stack([L, R], 1).tobytes()); w.close()


if __name__ == '__main__':
    nm = sys.argv[1]; mode = int(sys.argv[3]) if '--mode' in sys.argv else 0
    L, R = decode(read(nm), mode)
    hf = lambda a: float(np.mean(np.abs(np.diff(a.astype(np.float64))))) / (float(np.mean(np.abs(a.astype(np.float64)))) + 1)
    print(nm, len(L) / 22050, '초', '고주파 비', round(hf(L), 3), round(hf(R), 3))
    save(nm, L, R)
