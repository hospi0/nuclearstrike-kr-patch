# -*- coding: utf-8 -*-
"""동영상 자막 훅 흉내 검산(2026-12-10) — 동영상 중 스테이트(sfmovie) RAM + 바뀐 자리만 덮어 unicorn.
  가짜: 파일 통째 읽기(FORTRESS.SYM, 일부러 0x8008CAE0 을 덮어씀) · 할당·풀기 · 원래 재생기 0x800672D0 · DrawOTag · DrawSync · 화면 넘기기 0x8006567C.
  python tools/sim_mv.py [이미지]"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import disc, build_poc as B, xasub, afsub, mvsub
from unicorn import *; from unicorn.mips_const import *

P = lambda a: a & 0x1FFFFF
END = 0x80001000; RET = 0x80000800; GP = 0x80086604
BIG, SMALL = 0x80150000, 0x80160000
ALLOC, FREE = 0x80057354, 0x80057374


def main(img=None):
    img = img or os.path.join(ROOT, 'work', 'build', 'ns_kr_poc.bin')
    exe = disc.read('/SLUS_005.18', img); sub = disc.read('/DATA/' + mvsub.SUBFILE, img)
    files = {n.split('/')[-1]: (l, s) for n, l, s in disc.files(img)}
    params = dict(LEAD0=B.LEAD0, TRAIL0=B.TRAIL0, KADV=B.KADV, KH=B.KH, KW=B.KW, KYO=B.KYO, MAPIDX=B.MAPIDX, RECS=B.RECS, FONTP=B.FONTP,
                  TPAGE0='0x1b', TPAGE4='0x1f', VBASE=64, B4TP='0x1a', B4U=128, B4X=B.B4X, B4Y=B.B4Y, B4H=2 * B.KH, B4UP=B.B4UP, B4LAST=B.B4UP - 1, ROWSM1=B.ROWS - 1, KX0=B.KX0, KY0=B.KY0, ROWS=B.ROWS, NB=5, **xasub.asm_params(), **afsub.asm_params(), **mvsub.asm_params())
    parts, syms = B.assemble_all(params)
    ram = bytearray(open(os.path.join(ROOT, 'work', 'states', *os.environ.get('SIM_STATE', 'sfmovie').split('/'), 'ram.bin'), 'rb').read())   # 12-12: SIM_STATE=u1212d/x = 오프닝(글꼴 CLUT 0)
    for a0, code, a1 in parts:
        o = a0 - 0x80010000 + 0x800; ram[P(a0):P(a1)] = exe[o:o + a1 - a0]
    for a, n in ((xasub.VARS, 24), (afsub.AFV, 44), (mvsub.MVV, 48)):
        o = a - 0x80010000 + 0x800; ram[P(a):P(a) + n] = exe[o:o + n]
    mu = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 + UC_MODE_LITTLE_ENDIAN)
    mu.mem_map(0, 0x200000); mu.mem_write(0, bytes(ram)); mu.mem_map(0x1F800000, 0x1000)
    mu.mem_write(P(RET), b'\x08\x00\xe0\x03' + b'\0' * 4)
    log = []; nxt = [SMALL]; seen = {}; fpos = [0]
    u32 = lambda a: struct.unpack('<I', mu.mem_read(P(a), 4))[0]
    def hook(uc, a, s, _):
        a |= 0x80000000; r = uc.reg_read
        if a == END: uc.emu_stop(); return
        if a == 0x8004A0A8:
            uc.mem_write(P(0x8008CAE0), b'\x99' * 24)                       # 열기가 파일 정보를 덮는 경우
            uc.mem_write(P(BIG), sub); uc.mem_write(P(r(UC_MIPS_REG_A2)), struct.pack('<I', BIG))
            log.append(('load', bytes(uc.mem_read(P(r(UC_MIPS_REG_A0)), 14)).split(b'\0')[0])); uc.reg_write(UC_MIPS_REG_V0, len(sub))
        elif a == 0x8005B43C:
            log.append(('mode', r(UC_MIPS_REG_A0))); uc.reg_write(UC_MIPS_REG_V0, 7)
        elif a in (0x80048ED4, 0x80048CEC):
            uc.mem_write(P(0x8008CAE0), b'\x99' * 24)                       # 열기가 파일 정보를 덮는 경우
            log.append(('open', bytes(uc.mem_read(P(r(UC_MIPS_REG_A0)), 14)).split(b'\0')[0])); fpos[0] = 0; uc.reg_write(UC_MIPS_REG_V0, 3)
        elif a == 0x800493F8:
            n = r(UC_MIPS_REG_A2); b = sub[fpos[0]:fpos[0] + n]; uc.mem_write(P(r(UC_MIPS_REG_A1)), b); fpos[0] += len(b)
            log.append(('read', r(UC_MIPS_REG_A0), n, r(UC_MIPS_REG_A1))); uc.reg_write(UC_MIPS_REG_V0, len(b))
        elif a == 0x80049100:
            fpos[0] = r(UC_MIPS_REG_A1); log.append(('seek', r(UC_MIPS_REG_A1), r(UC_MIPS_REG_A2))); uc.reg_write(UC_MIPS_REG_V0, fpos[0])
        elif a == 0x80048BB0:
            log.append(('close', r(UC_MIPS_REG_A0)))
        elif a == ALLOC:
            n = r(UC_MIPS_REG_A0); log.append(('alloc', n, r(UC_MIPS_REG_A1))); uc.reg_write(UC_MIPS_REG_V0, nxt[0]); nxt[0] += (n + 15) & ~15
        elif a == FREE: log.append(('free', r(UC_MIPS_REG_A0)))
        elif a == 0x800672D0:
            sp = r(UC_MIPS_REG_SP)
            seen['play'] = (r(UC_MIPS_REG_A0), r(UC_MIPS_REG_A1), r(UC_MIPS_REG_A2), r(UC_MIPS_REG_A3), struct.unpack('<5I', uc.mem_read(P(sp + 0x10), 20)),
                            bytes(uc.mem_read(P(0x8008CAE0), 24)), u32(mvsub.MVV))
            log.append(('play',)); uc.reg_write(UC_MIPS_REG_V0, 0x77)
        elif a == 0x80074078:
            p = r(UC_MIPS_REG_A0); pk = []
            for _ in range(400):
                t = u32(p); pk.append(bytes(uc.mem_read(P(p), 4 + 4 * (t >> 24))))
                if t & 0xFFFFFF == 0xFFFFFF: break
                p = 0x80000000 | (t & 0xFFFFFF)
            log.append(('otag', len(pk))); seen['pk'] = pk
        elif a == 0x80073A78: log.append(('sync',))
        elif a == 0x8006567C: log.append(('flip', r(UC_MIPS_REG_RA)))
        elif a == 0x80040C0C: log.append(('flush',))
        else: return
        uc.reg_write(UC_MIPS_REG_PC, RET)
    mu.hook_add(UC_HOOK_CODE, hook)
    def call(fn, sp=0x801F0000, stack=(), **regs):
        mu.reg_write(UC_MIPS_REG_SP, sp); mu.reg_write(UC_MIPS_REG_RA, END); mu.reg_write(UC_MIPS_REG_GP, GP)
        for i, v in enumerate(stack): mu.mem_write(P(sp + 0x10 + 4 * i), struct.pack('<I', v))
        for k, v in regs.items(): mu.reg_write(getattr(sys.modules[__name__], 'UC_MIPS_REG_' + k.upper()), v & 0xFFFFFFFF)
        mu.emu_start(fn, 0, count=2_000_000)
    ok = True
    def chk(n, c, x=''):
        nonlocal ok; ok &= bool(c); print('%-40s %s %s' % (n, 'OK' if c else '✗', x))
    for nm, w, h in (('WVM0102B.WVE', 224, 160), ('CB01.FSV', 320, 224)):
        l, s = files[nm]; a = l + 150; bcd = lambda v: (v // 10) << 4 | v % 10
        fi = bytes([bcd(a // 4500), bcd((a // 75) % 60), bcd(a % 75), 0]) + struct.pack('<I', s) + (nm + ';1').encode().ljust(16, b'\0')
        mu.mem_write(P(0x8008CAE0), fi); log.clear(); seen.clear(); nxt[0] = SMALL
        call(syms['kmvopen'], stack=(11, 22, 33, 44, 55), a0=0x8008CAE0, a1=1, a2=0x800, a3=5)
        key = fi[0] | fi[1] << 8 | fi[2] << 16; n = struct.unpack_from('<I', sub, 0)[0]
        ent = [struct.unpack_from('<IHH', sub, 4 + 8 * i) for i in range(n)]
        off, sz = [(o, z) for k, o, z in ent if k == key][0]
        pl = seen.get('play')
        chk('%s 열기: 힙 없이 목차·덩이만 읽기(모드·열기·읽기 2·탐색·읽기·닫기·모드)·재생' % nm,
            [x[0] for x in log] == ['mode', 'open', 'read', 'read', 'seek', 'read', 'close', 'mode', 'play'], [x[0] for x in log])
        rd = [x for x in log if x[0] == 'read']
        chk('  목차는 MVDIR·덩이는 MSLOT 에 읽음, 같은 파일 번호', rd and rd[0][3] == mvsub.MVDIR and rd[2][3] == xasub.MSLOT and all(x[1] == 3 for x in rd), rd)
        chk('  모드 되돌림·닫기', log[0] == ('mode', 2) and ('close', 3) in log and log[7] == ('mode', 7), log)
        chk('  재생기 인자·스택 인자 그대로', pl and pl[:4] == (0x8008CAE0, 1, 0x800, 5) and pl[4] == (11, 22, 33, 44, 55), pl and pl[:5])
        chk('  파일 정보(위치·크기) 되돌린 뒤 재생', pl and pl[5][:8] == fi[:8])
        chk('  재생 중 덩이 = 자료(고정 칸)', pl and pl[6] == xasub.MSLOT and bytes(mu.mem_read(P(xasub.MSLOT), sz)) == sub[off:off + sz])
        chk('  끝나면 덩이 0·반환값', u32(mvsub.MVV) == 0 and mu.reg_read(UC_MIPS_REG_V0) == 0x77)
        # 프레임
        mu.mem_write(P(SMALL), sub[off:off + sz]); mu.mem_write(P(mvsub.MVV), struct.pack('<I', SMALL))
        ctx = u32(GP + 0x414); mu.mem_write(P(ctx + 0x11C), struct.pack('<I', 1)); mu.mem_write(P(ctx + 0x114), struct.pack('<I', 1))
        mu.mem_write(P(ctx + 0x34 + 92), struct.pack('<hhhh', 0, 256, 320, 240))
        s0, e0, nl = struct.unpack_from('<HHB', sub, off + 3)
        mu.mem_write(P(mvsub.MVV + 0x16), struct.pack('<h', 1))
        mu.mem_write(P(ctx + 0x118), struct.pack('<I', (s0 + e0) // 2))
        p0 = u32(0x80086F1C); c0 = u32(0x800870B8); last0 = None
        log.clear(); seen.clear(); call(syms['kmvframe'])
        pk = seen.get('pk', [])
        chk('  프레임: DrawOTag·DrawSync·넘기기', [x[0] for x in log] == ['otag', 'sync', 'flip'] and log[-1][1] == END, log)
        tile = [q for q in pk if len(q) > 8 and q[11] == 0x62]
        x, y = struct.unpack_from('<hh', tile[0], 12) if tile else (None, None)
        bw = struct.unpack_from('<H', tile[0], 16)[0] if tile else None
        chk('  띠 = 그림 크기 맞춤(가운데·폭·아래)', tile and x == 160 - (w - 16) // 2 and bw == w - 16 and y == (h - 13) - 11 * (nl - 1) - 1, (x, y, bw, nl))
        chk('  글자 패킷 있음', sum(1 for q in pk if len(q) >= 20 and q[7] in (0x64, 0x65, 0x66, 0x67)) >= 2 or sum(1 for q in pk if len(q) == 28) >= 1, len(pk))
        sp_ = [q for q in pk if len(q) >= 20 and any(q[4 * j + 3] in (0x64, 0x65, 0x66, 0x67) for j in range(1, len(q) // 4))]
        cl = []
        for q in sp_:
            j = next(j for j in range(1, len(q) // 4) if q[4 * j + 3] in (0x64, 0x65, 0x66, 0x67)); cl.append(struct.unpack_from('<H', q, 4 * j + 10)[0])
        chk('  글자 SPRT CLUT 0 없음(오프닝 = HUD 0x193F)', cl and all(cl), sorted(set(map(hex, cl))))
        chk('  패킷 포인터·개수·끝 낱말 되돌림', u32(0x80086F1C) == p0 and u32(0x800870B8) == c0)
        cx, bw2, yb = struct.unpack('<hhh', mu.mem_read(P(mvsub.MVV + 0x10), 6))
        chk('  SUBV 기본값 되돌림', (cx, bw2, yb) == (160, 304, 222) and u32(mvsub.MVV + 0xC) == syms['ksfend'])
        mu.mem_write(P(ctx + 0x118), struct.pack('<I', 60000)); log.clear(); call(syms['kmvframe'])
        chk('  쪽 밖 = 넘기기만', [x[0] for x in log] == ['flip'] and u32(0x80086F1C) == p0, log)
    mu.mem_write(P(mvsub.MVV), struct.pack('<I', SMALL)); mu.mem_write(P(mvsub.MVV + 0x16), struct.pack('<h', 0)); log.clear(); call(syms['kmvframe'])
    chk('한글 그림 아직 없음(오프닝) = 넘기기만', [x[0] for x in log] == ['flip'], log)
    mu.mem_write(P(mvsub.MVV), struct.pack('<I', 0)); log.clear(); call(syms['kmvframe'])
    chk('덩이 없음 = 넘기기만', [x[0] for x in log] == ['flip'], log)
    print('전체', 'OK' if ok else '✗'); return ok


if __name__ == '__main__':
    sys.exit(0 if main(*sys.argv[1:]) else 1)
