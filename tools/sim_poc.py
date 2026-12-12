# -*- coding: utf-8 -*-
"""시험판 훅 흉내 검산(2026-12-10) — 게임 중 스테이트 RAM 그대로 + 빌드된 실행 파일의 «바뀐 코드 자리만» 덮어 unicorn 으로.
  원래 함수와 새 함수에 같은 영어 글을 넣어 결과(폭·높이·그림 명령 바이트)가 같은지, 한글 명령(POLY_FT4)·한글 그림 올리기가 맞는지 대표만 본다.
  GetTPage(0x80072CCC)는 진짜 코드, SetDrawMode(0x80074984)도 진짜 코드. 내보내기(0x80040C0C)·LoadImage·DrawSync·글꼴 설치만 기록용 가짜.
  python tools/sim_poc.py [이미지]"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import disc, build_poc as B
from unicorn import *; from unicorn.mips_const import *

P = lambda a: a & 0x1FFFFF
END = 0x80001000; RET = 0x80000800; GP = 0x80086604
REGIONS = [(a0, a1) for a0, a1, _ in B.LAYOUT]


def machine(exe_new=None, state='ingame'):
    ram = bytearray(open(os.path.join(ROOT, 'work', 'states', state, 'ram.bin'), 'rb').read())
    if exe_new:
        for a0, a1 in REGIONS:
            o = a0 - 0x80010000 + 0x800; ram[P(a0):P(a1)] = exe_new[o:o + a1 - a0]
    mu = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 + UC_MODE_LITTLE_ENDIAN)
    mu.mem_map(0, 0x200000); mu.mem_write(0, bytes(ram))
    mu.mem_map(0x1F800000, 0x1000)       # 스크래치패드
    mu.mem_write(P(RET), b'\x08\x00\xe0\x03' + b'\0' * 4)
    log = []
    FAKE = {0x80040C0C: 'flush', 0x80073D3C: 'load', 0x80073A78: 'sync', 0x80063A0C: 'install'}

    def hook(uc, a, s, _):
        a |= 0x80000000
        if a == END: uc.emu_stop(); return
        if a in FAKE:
            r = uc.reg_read
            if FAKE[a] == 'load':
                x, y, w, h = struct.unpack('<4h', uc.mem_read(P(r(UC_MIPS_REG_A0)), 8))
                log.append(('load', x, y, w, h, bytes(uc.mem_read(P(r(UC_MIPS_REG_A1)), w * h * 2))))
            else: log.append((FAKE[a],))
            uc.reg_write(UC_MIPS_REG_PC, RET)
    mu.hook_add(UC_HOOK_CODE, hook)

    def call(fn, sp=0x801F0000, stack_args=(), **regs):
        mu.reg_write(UC_MIPS_REG_SP, sp); mu.reg_write(UC_MIPS_REG_RA, END); mu.reg_write(UC_MIPS_REG_GP, GP)
        for i, v in enumerate(stack_args): mu.mem_write(P(sp + 0x10 + 4 * i), struct.pack('<i', v))
        for k, v in regs.items(): mu.reg_write(getattr(sys.modules[__name__], 'UC_MIPS_REG_' + k.upper()), v & 0xFFFFFFFF)
        mu.emu_start(fn, 0, timeout=30_000_000, count=3_000_000)
        return mu.reg_read(UC_MIPS_REG_V0)
    return mu, call, log


STR = 0x801E0000


def draw_packets(exe_new, s, fn, *args, stack_args=()):
    mu, call, log = machine(exe_new)
    u32 = lambda a: struct.unpack('<I', mu.mem_read(P(a), 4))[0]
    mu.mem_write(P(STR), s + b'\0')
    p0 = u32(0x80086F1C); c0 = u32(0x800870B8)
    call(fn, a0=STR, a1=args[0], a2=args[1], a3=args[2] if len(args) > 2 else 0, stack_args=stack_args)
    p1 = u32(0x80086F1C); c1 = u32(0x800870B8)
    pk = [bytes(mu.mem_read(P(p0 + 0x34 * i), 0x34)) for i in range((p1 - p0) // 0x34)]
    return pk, c1 - c0, log


def main(img=None):
    img = img or os.path.join(ROOT, 'work', 'build', 'ns_kr_poc.bin')
    exe_new = disc.read('/SLUS_005.18', img)
    hud = disc.read('/DATA/HUD.PFN', img)
    # 글자 번호
    kos = {t: B.load_ko(t) for t in B.TEXTS}
    import xasub
    xa = [B.PUNCT_SP.sub(r'\1', v).rstrip() for segs in xasub.load_tr().values() for _, _, v in segs]
    codec = B.Codec([v for ko in kos.values() for v in ko.values()] + xa + B.extra_voice_texts())   # 빌더와 같은 코덱(무전 문장 포함)
    ok = True
    def chk(name, cond, extra=''):
        nonlocal ok; ok &= bool(cond); print('%-34s %s %s' % (name, 'OK' if cond else '✗', extra))

    eng = [b'MISSION', b'LeMonde conceals his', b'Use the D-Buttons to Select Menu', b'GUNS 1178']
    for s in eng:
        r = []
        for e in (None, exe_new):
            mu, call, _ = machine(e); mu.mem_write(P(STR), s + b'\0')
            r.append((call(0x80064014, a0=STR), call(0x80064084, a0=STR)))
        chk('폭·높이 같음 %r' % s[:12], r[0] == r[1], r)
    ko = codec.encode('임무 A')
    mu, call, _ = machine(exe_new); mu.mem_write(P(STR), ko + b'\0')
    wa = call(0x80064014, a0=STR); mu.mem_write(P(STR), b' A\0'); wb = call(0x80064014, a0=STR)
    chk('한글 폭 = 전진×2 + 영어', wa == 20 + wb, (wa, wb))
    mu.mem_write(P(STR), ko + b'\0'); chk('한글 높이 = 9 이상', call(0x80064084, a0=STR) >= 9)
    # 그리기: 영어 같은지
    for s in (b'MISSION', b'Armor:\nDefenses:'):
        a = draw_packets(None, s, 0x800641C8, 40, 100)
        b = draw_packets(exe_new, s, 0x800641C8, 40, 100)
        chk('그리기 같음 %r' % s[:10], [x[:0x14] for x in a[0]] == [x[:0x14] for x in b[0]] and a[1] == b[1], (len(a[0]), len(b[0])))
    for args in ((60, 120, 5), (60, 120, -8)):
        a = draw_packets(None, b'LeMonde conceals his nefarious', 0x80064404, *args, stack_args=(80,))
        b = draw_packets(exe_new, b'LeMonde conceals his nefarious', 0x80064404, *args, stack_args=(80,))
        chk('잘라 그리기 같음 %r' % (args,), [x[:0x14] for x in a[0]] == [x[:0x14] for x in b[0]], (len(a[0]), len(b[0])))
    # 한글 명령
    k = codec.k['임']; bnd, row, col = codec.pos(k)
    pk, n, _ = draw_packets(exe_new, codec.encode('A임'), 0x800641C8, 40, 100)
    q = pk[-1]; w = struct.unpack('<7I', q[:28])
    xy = lambda v: (struct.unpack('<h', struct.pack('<H', v & 0xFFFF))[0], v >> 16)
    pre = pk[1]; mode = pk[0]
    u0, v0 = col * B.KW, 64 + row * 9
    e1_font = [x for x in struct.unpack('<12I', mode[4:52]) if x >> 24 == 0xE1]
    chk('한글 패킷 길이 6·SPRT 코드 = 원래', q[3] == 6 and q[11] == pre[7], (q[3], hex(q[11]), hex(pre[7])))
    chk('한글 E1 tpage', w[1] == 0xE1000000 | ((B.KX0 >> 6 | 0x10) + bnd), hex(w[1]))
    chk('되돌림 E1 = 그리기 모드 E1', e1_font and w[6] == e1_font[0], (hex(w[6]), [hex(x) for x in e1_font]))
    chk('한글 uv·CLUT', (w[4] & 0xFFFF) == u0 | v0 << 8 and (w[4] >> 16) == (struct.unpack('<I', pre[12:16])[0] >> 16), hex(w[4]))
    chk('한글 w·h', w[5] == B.KW | 9 << 16, hex(w[5]))
    print('   A xy', xy(struct.unpack('<I', pre[8:12])[0]), '한글 xy', xy(w[3]))
    # 한글 그림 올리기
    mu, call, log = machine(exe_new)
    FB = 0x801A0000; OBJ = 0x801D0000
    mu.mem_write(P(FB), hud); mu.mem_write(P(OBJ), struct.pack('<II', 0, FB))
    call(0x80034E14, a0=OBJ, a1=0)
    loads = [x for x in log if x[0] == 'load']
    blob, nb = B.ko_blob(B.glyphs(codec.chars))
    chk('올리기 횟수 = 띠 4개×7 + 띠4 덩이', len(loads) == (nb - 1) * 7 + B.B4UP and log[0] == ('install',), len(loads))
    good = True; seen = set()
    gl = B.glyphs(codec.chars)
    for (_, x, y, ww, hh, data) in loads:
        # 12-10: 띠 4 = (672, 320+18·덩이) 32×18 — 메뉴 헬기 그림 자리(512,448) 벗어남
        if x == B.B4X:
            chk('띠4 크기·자리', ww == 32 and hh == 18 and B.B4Y <= y and y + hh <= 384, (x, y, ww, hh))
            for yy in range(hh):
                for xx in range(128):
                    pix = (data[yy * 64 + xx // 2] >> (4 * (xx & 1))) & 15
                    Yd = y - B.B4Y + yy; r, gy = divmod(Yd, 9); c = xx // B.KW
                    kk = 4 * B.ROWS * B.PER + r * B.B4PER + c
                    want = 15 if (c < B.B4PER and kk < len(gl) and gl[kk][gy][xx % B.KW]) else 0
                    if pix != want: good = False
                    if want: seen.add(kk)
            continue
        chk('띠 0~3 자리', ww == 64 and hh == 9 and B.KX0 <= x < 960 and 320 <= y < 384, (x, y, ww, hh))
        b, r = (x - B.KX0) // 64, (y - 320) // 9
        for yy in range(hh):
            for xx in range(256):
                pix = (data[yy * 128 + xx // 2] >> (4 * (xx & 1))) & 15
                c = xx // B.KW; kk = b * B.ROWS * B.PER + r * B.PER + c
                want = 15 if (c < B.PER and kk < len(gl) and gl[kk][yy][xx % B.KW]) else 0
                if pix != want: good = False
                if want: seen.add(kk)
    chk('올린 그림 = 글자 그림', good)
    chk('모든 글자 올라감', all(k in seen for k in range(len(gl)) if any(any(r) for r in gl[k])), len(gl) - len(seen))
    # 띠 4 글자 그리기: tpage 0x1A·u = 128 + 9c·v = 64 + 9r
    ch4 = codec.chars[4 * B.ROWS * B.PER + B.B4PER + 3]; b4, r4, c4 = codec.pos(codec.k[ch4])
    pk, n, _ = draw_packets(exe_new, codec.encode(ch4), 0x800641C8, 40, 100)
    w4 = struct.unpack('<7I', pk[-1][:28])
    chk('띠4 E1·uv', w4[1] == 0xE100001A and (w4[4] & 0xFFFF) == (128 + 9 * c4) | (64 + 9 * r4) << 8, (ch4, b4, r4, c4, hex(w4[1]), hex(w4[4])))
    print('전체', 'OK' if ok else '✗')
    return ok


if __name__ == '__main__':
    sys.exit(0 if main(*sys.argv[1:]) else 1)
