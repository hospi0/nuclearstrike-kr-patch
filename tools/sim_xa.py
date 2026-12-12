# -*- coding: utf-8 -*-
"""무전 자막 훅 흉내 검산(2026-12-10) — 게임 중 스테이트 RAM + 빌드 실행 파일의 바뀐 자리만 덮어 unicorn.
  가짜: 12-12 힙 없는 읽기(kgrab) = 모드 0x8005B43C · 열기 0x80048ED4 · 읽기 0x800493F8 · 탐색 0x80049100 · 닫기 0x80048BB0(디스크의 DMZ.SYM 바이트)
        · 할당·풀기(쓰면 안 됨) · 원래 재생 0x8006A370 · 내보내기 0x80040C0C. 나머지(PosToInt·글자 그리기)는 진짜.
  python tools/sim_xa.py [이미지]"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import disc, build_poc as B, xasub, afsub, mvsub
from unicorn import *; from unicorn.mips_const import *

P = lambda a: a & 0x1FFFFF
END = 0x80001000; RET = 0x80000800; GP = 0x80086604
ALLOC, FREE = 0x80057354, 0x80057374
BIG, SMALL = 0x80150000, 0x80160000
FLAG = 0x801E8000


MEMFREE = [0x100000]


def machine(exe, subfile):
    ram = bytearray(open(os.path.join(ROOT, 'work', 'states', *os.environ.get('SIM_STATE', 'ingame').split('/'), 'ram.bin'), 'rb').read())   # 12-12: SIM_STATE=u1212j/x = 지도 화면 무전 중
    import mvsub
    import afsub
    for a0, a1, _ in B.LAYOUT + [(a, b, 0) for a, b in mvsub.CAVES + afsub.FREE] + [(xasub.VARS, xasub.VARS + 0x18, 0), (mvsub.MVV, mvsub.MVV + 48, 0), (0x80063F8C, 0x80063FD0, 0)]:   # 12-10: 자동 배치 자리도
        o = a0 - 0x80010000 + 0x800; ram[P(a0):P(a1)] = exe[o:o + a1 - a0]
    for a in xasub.JAL_OPEN + [xasub.JAL_FRAME]:
        o = a - 0x80010000 + 0x800; ram[P(a):P(a) + 4] = exe[o:o + 4]
    mu = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 + UC_MODE_LITTLE_ENDIAN)
    mu.mem_map(0, 0x200000); mu.mem_write(0, bytes(ram)); mu.mem_map(0x1F800000, 0x1000)
    mu.mem_write(P(RET), b'\x08\x00\xe0\x03' + b'\0' * 4)
    log = []; nxt = [SMALL]; fpos = [0]
    def hook(uc, a, s, _):
        a |= 0x80000000; r = uc.reg_read
        if a == END: uc.emu_stop(); return
        if a == 0x8005B43C: log.append(('mode', r(UC_MIPS_REG_A0))); uc.reg_write(UC_MIPS_REG_V0, 7)
        elif a == 0x80048ED4:
            log.append(('open', bytes(uc.mem_read(P(r(UC_MIPS_REG_A0)), 14)).split(b'\0')[0], r(UC_MIPS_REG_A1))); fpos[0] = 0; uc.reg_write(UC_MIPS_REG_V0, 3)
        elif a == 0x800493F8:
            n = r(UC_MIPS_REG_A2); b = subfile[fpos[0]:fpos[0] + n]; uc.mem_write(P(r(UC_MIPS_REG_A1)), b); fpos[0] += len(b)
            log.append(('read', r(UC_MIPS_REG_A0), n, r(UC_MIPS_REG_A1))); uc.reg_write(UC_MIPS_REG_V0, len(b))
        elif a == 0x80049100: fpos[0] = r(UC_MIPS_REG_A1); log.append(('seek', r(UC_MIPS_REG_A1), r(UC_MIPS_REG_A2))); uc.reg_write(UC_MIPS_REG_V0, fpos[0])
        elif a == 0x80048BB0: log.append(('close', r(UC_MIPS_REG_A0)))
        elif a == 0x8004A0A8:
            name = bytes(uc.mem_read(P(r(UC_MIPS_REG_A0)), 12)).split(b'\0')[0]
            arg5 = struct.unpack('<i', uc.mem_read(P(r(UC_MIPS_REG_SP) + 0x10), 4))[0]
            uc.mem_write(P(BIG), subfile); uc.mem_write(P(r(UC_MIPS_REG_A2)), struct.pack('<I', BIG))
            uc.mem_write(P(r(UC_MIPS_REG_A3)), struct.pack('<I', len(subfile)))
            log.append(('load', name, r(UC_MIPS_REG_A1), arg5)); uc.reg_write(UC_MIPS_REG_V0, len(subfile))
        elif a == ALLOC:
            n = r(UC_MIPS_REG_A0); log.append(('alloc', n, r(UC_MIPS_REG_A1))); uc.reg_write(UC_MIPS_REG_V0, nxt[0]); nxt[0] += (n + 15) & ~15
        elif a == FREE: log.append(('free', r(UC_MIPS_REG_A0)))
        elif a == 0x8004A288: uc.reg_write(UC_MIPS_REG_V0, MEMFREE[0])          # 12-10: 가장 큰 빈 블록(가짜)
        elif a == 0x8006A370: log.append(('play', r(UC_MIPS_REG_A0), r(UC_MIPS_REG_A1)))
        elif a in (0x80040C0C, xasub.FRAME_ORIG): log.append(('flush',))
        elif a == 0x80061820: log.append(('map',))
        else: return
        uc.reg_write(UC_MIPS_REG_PC, RET)
    mu.hook_add(UC_HOOK_CODE, hook)
    def call(fn, **regs):
        mu.reg_write(UC_MIPS_REG_SP, 0x801F0000); mu.reg_write(UC_MIPS_REG_RA, END); mu.reg_write(UC_MIPS_REG_GP, GP)
        for k, v in regs.items(): mu.reg_write(getattr(sys.modules[__name__], 'UC_MIPS_REG_' + k.upper()), v & 0xFFFFFFFF)
        mu.emu_start(fn, 0, timeout=30_000_000, count=3_000_000)
    return mu, call, log


def main(img=None):
    img = img or os.path.join(ROOT, 'work', 'build', 'ns_kr_poc.bin')
    exe = disc.read('/SLUS_005.18', img); sub = disc.read('/DATA/' + xasub.SUBFILE, img)
    syms = {}
    _, syms = B.assemble_all(dict(LEAD0=B.LEAD0, TRAIL0=B.TRAIL0, KADV=B.KADV, KH=B.KH, KW=B.KW, KYO=B.KYO, MAPIDX=B.MAPIDX,
                                  RECS=B.RECS, FONTP=B.FONTP, TPAGE0='0x1b', TPAGE4='0x1f', VBASE=64, B4TP='0x1a', B4U=128, B4X=B.B4X, B4Y=B.B4Y, B4H=2 * B.KH, B4UP=B.B4UP, B4LAST=B.B4UP - 1, ROWSM1=B.ROWS - 1, KX0=B.KX0, KY0=B.KY0, ROWS=B.ROWS, NB=4, **xasub.asm_params(), **afsub.asm_params(), **mvsub.asm_params()))
    ok = True
    def chk(n, c, x=''):
        nonlocal ok; ok &= bool(c); print('%-36s %s %s' % (n, 'OK' if c else '✗', x))
    u32 = lambda mu, a: struct.unpack('<I', mu.mem_read(P(a), 4))[0]
    for axa, ch in ((0, 2), (3, 19), (9, 7)):
        mu, call, log = machine(exe, sub)
        ST = 0x801E9000
        mu.mem_write(P(ST), b'AXA_%02d.XA\0' % axa); mu.mem_write(P(ST + 0x1C), struct.pack('<II', ch, 100))
        call(syms['ksopen'], a0=ST, a1=FLAG)
        key = axa * 32 + ch - 1; n = struct.unpack_from('<I', sub, 0)[0]
        off, sz = [(o, z) for k, o, z in (struct.unpack_from('<IHH', sub, 4 + 8 * i) for i in range(n)) if k == key][0]
        ch_ptr = u32(mu, xasub.VARS)
        kinds = [x[0] for x in log]
        chk('열기 %d/%d: 힙 없이 목차·덩이만(모드·열기·읽기 2·탐색·읽기·닫기·모드)·재생' % (axa, ch),
            kinds == ['mode', 'open', 'read', 'read', 'seek', 'read', 'close', 'mode', 'play'] and log[1][1] == b'DMZ.SYM' and ch_ptr == xasub.XSLOT and log[-1][1:] == (ST, FLAG), log)
        rd = [x for x in log if x[0] == 'read']
        chk('  목차는 0x801FD000·덩이는 XSLOT·탐색 = 덩이 위치·모드 되돌림', rd[0][3] == mvsub.MVDIR and rd[2][3] == xasub.XSLOT and rd[2][2] == sz
            and ('seek', off, 0) in log and log[0] == ('mode', 2) and log[7] == ('mode', 7) and not any(x[0] in ('alloc', 'free', 'load') for x in log), rd)
        chk('  덩이 = 자료 그대로', bytes(mu.mem_read(P(ch_ptr), sz)) == sub[off:off + sz])
        if axa == 0:                                    # 자막 없는 클립 = 덩이 없이 원래 재생만
            keys = {k for k, o, z in (struct.unpack_from('<IHH', sub, 4 + 8 * i) for i in range(n))}
            miss = next(k for k in range(320) if k not in keys)
            mu.mem_write(P(ST), b'AXA_%02d.XA\0' % (miss // 32)); mu.mem_write(P(ST + 0x1C), struct.pack('<I', miss % 32 + 1))
            log.clear(); mu.mem_write(P(xasub.VARS), bytes(4)); call(syms['ksopen'], a0=ST, a1=FLAG)
            chk('  자막 없는 클립 = 덩이 0·닫고 재생', u32(mu, xasub.VARS) == 0 and [x[0] for x in log][-3:] == ['close', 'mode', 'play'] and 'seek' not in [x[0] for x in log], log)
            mu.mem_write(P(ST), b'AXA_%02d.XA\0' % axa); mu.mem_write(P(ST + 0x1C), struct.pack('<I', ch))
            log.clear(); call(syms['ksopen'], a0=ST, a1=FLAG)   # 되돌림: 정상 열기
        # 프레임: 재생 중, 첫 쪽 가운데 시각
        npg = sub[off]; s0, e0, nl = struct.unpack_from('<HHB', sub, off + 1)
        mid = (s0 + e0) // 2
        mu.mem_write(P(FLAG), struct.pack('<I', 1)); mu.mem_write(P(GP + 0x828), struct.pack('<I', FLAG))
        mu.mem_write(P(0x80086E18), bytes([0x00, 0x20, 0x00, 0]))       # 시작 00:20:00 (BCD)
        start = 20 * 75; cur = start + mid - 150
        mm, ss, ff = cur // 4500, (cur // 75) % 60, cur % 75
        bcd = lambda v: (v // 10) << 4 | v % 10
        mu.mem_write(P(GP + 0x80E), bytes([bcd(mm), bcd(ss), bcd(ff)]))
        col0 = u32(mu, GP + 0x3D0); p0 = u32(mu, 0x80086F1C); log.clear()
        call(syms['ksframe'])
        p1 = u32(mu, 0x80086F1C); pk = [bytes(mu.mem_read(P(p0 + 0x34 * i), 0x34)) for i in range((p1 - p0) // 0x34)]
        tile = pk[0]
        y = struct.unpack_from('<h', tile, 0xE)[0]
        chk('  띠: E1 + TILE 반투명', tile[3] == 4 and struct.unpack_from('<I', tile, 4)[0] == 0xE1000000 and tile[0xB] == 0x62, tile[:20].hex())
        chk('  띠 y = 마지막 줄 %d − 11×(줄−1) − 1' % xasub.YB, y == xasub.YB - 11 * (nl - 1) - 1, (y, nl))
        texts = [q for q in pk[1:] if q[3] in (4, 6)]
        cols = sorted({struct.unpack_from('<I', q, 4)[0] if q[3] == 4 else struct.unpack_from('<I', q, 8)[0] for q in texts})
        chk('  글자 = 검은 그림자 + 흰색', cols == sorted({col0 & 0xFF000000, (col0 & 0xFF000000) | 0x808080}), [hex(c) for c in cols])
        chk('  색 낱말 되돌림·내보내기', u32(mu, GP + 0x3D0) == col0 and log and log[-1] == ('flush',), log[-3:])
        chk('  덩이 그대로(재생 중)', u32(mu, xasub.VARS) == ch_ptr)
        # 12-12 지도 화면: kmapf = 지도 그리기 → 자막 → HUD 안 부르고 돌아옴 · 끝 주소 되돌림
        mu.mem_write(P(0x80087130), struct.pack('<I', 1))
        p0 = u32(mu, 0x80086F1C); log.clear(); call(syms['kmapf'])
        chk('  지도 화면: 지도 → 자막 패킷 → 돌아옴(HUD·내보내기 안 부름)', log == [('map',)] and u32(mu, 0x80086F1C) > p0 and mu.reg_read(UC_MIPS_REG_PC) & 0x1FFFFF == END & 0x1FFFFF
            and u32(mu, afsub.AFV + 16) == xasub.FRAME_ORIG, (log, hex(u32(mu, afsub.AFV + 16))))
        ar = bytes(mu.mem_read(P(p0), 0x34))   # 12-12 세션 2: 지도 그리기가 남긴 좁은 그리기 영역 → 화면 전체(버퍼 1 = y 256~495)
        chk('  지도 화면: 영역 패킷 E3 (0,256) · E4 (319,495)', ar[3] == 2 and struct.unpack_from('<II', ar, 4) == (0xE3000000 | 256 << 10, 0xE4000000 | 495 << 10 | 319), ar[:12].hex())
        tl = bytes(mu.mem_read(P(p0 + 0x34), 0x34)); ty = struct.unpack_from('<h', tl, 0xE)[0]
        chk('  지도 화면 띠 y = %d − 11×(줄−1) − 1 · 마지막 줄 변수 222 그대로' % mvsub.MAPYB, ty == mvsub.MAPYB - 11 * (nl - 1) - 1 and struct.unpack('<h', mu.mem_read(P(mvsub.MVV + 0x14), 2))[0] == 222, ty)
        mu.mem_write(P(0x80086F1C), struct.pack('<I', p0))
        # 시각이 모든 쪽 밖 → 그리기 없음
        cur = start + 60000 - 150; mu.mem_write(P(GP + 0x80E), bytes([bcd(cur // 4500), bcd((cur // 75) % 60), bcd(cur % 75)]))
        p0 = u32(mu, 0x80086F1C); call(syms['ksframe'])
        chk('  시각 밖 = 안 그림', u32(mu, 0x80086F1C) == p0)
        # 끝남 → 풀기
        mu.mem_write(P(FLAG), struct.pack('<I', 0)); log.clear(); call(syms['ksframe'])
        chk('  재생 끝 = 해제 없음(고정 칸)·변수 0·내보내기', not any(x[0] == 'free' for x in log) and u32(mu, xasub.VARS) == 0 and log[-1] == ('flush',), log)
    # 덩이 없을 때 = 그냥 내보내기
    mu, call, log = machine(exe, sub); call(syms['ksframe'])
    chk('덩이 없음 = 내보내기만', log == [('flush',)], log)
    print('전체', 'OK' if ok else '✗'); return ok


if __name__ == '__main__':
    sys.exit(0 if main(*sys.argv[1:]) else 1)
