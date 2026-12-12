# -*- coding: utf-8 -*-
"""작전 음성(AF) 자막 훅 흉내 검산(2026-12-10) — sim_xa 의 기계(게임 중 스테이트 RAM + 바뀐 자리만) 재사용.
  가짜: AF 묶음 읽기 0x8004C63C · 12-12 힙 없는 읽기(모드·열기·읽기·탐색·닫기, DELTA.SYM 바이트) · 할당·풀기(쓰면 안 됨) · 소리 명령 0x8001247C · 내보내기.
  python tools/sim_af.py [이미지]"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import disc, build_poc as B, xasub, afsub, mvsub, sim_xa as X
from unicorn.mips_const import *

P = X.P


def main(img=None):
    img = img or os.path.join(ROOT, 'work', 'build', 'ns_kr_poc.bin')
    exe = bytearray(disc.read('/SLUS_005.18', img)); blob = disc.read('/DATA/' + afsub.SUBFILE, img)
    parts, syms = B.assemble_all(dict(LEAD0=B.LEAD0, TRAIL0=B.TRAIL0, KADV=B.KADV, KH=B.KH, KW=B.KW, KYO=B.KYO, MAPIDX=B.MAPIDX, RECS=B.RECS,
                                  FONTP=B.FONTP, TPAGE0='0x1b', TPAGE4='0x1f', VBASE=64, B4TP='0x1a', B4U=128, B4X=B.B4X, B4Y=B.B4Y, B4H=2 * B.KH, B4UP=B.B4UP, B4LAST=B.B4UP - 1, ROWSM1=B.ROWS - 1, KX0=B.KX0, KY0=B.KY0, ROWS=B.ROWS, NB=5,
                                  **xasub.asm_params(), **afsub.asm_params(), **mvsub.asm_params()))
    ok = True
    def chk(n, c, x=''):
        nonlocal ok; ok &= bool(c); print('%-38s %s %s' % (n, 'OK' if c else '✗', x))
    mu, call, log = X.machine(exe, blob)
    # sim_xa 기계에 AF 자리·변수 덮기 + 가짜 추가
    for a0, a1 in [(a0, a1) for a0, _, a1 in parts] + [(afsub.AFV, afsub.AFV + 68), (mvsub.MVV, mvsub.MVV + 48)]:
        o = a0 - 0x80010000 + 0x800; mu.mem_write(P(a0), bytes(exe[o:o + a1 - a0]))
    from unicorn import UC_HOOK_CODE
    def hook(uc, a, s, _):
        a |= 0x80000000; r = uc.reg_read
        if a == 0x8004C63C: log.append(('afload', r(UC_MIPS_REG_A0))); uc.reg_write(UC_MIPS_REG_V0, 0x1234); uc.reg_write(UC_MIPS_REG_PC, X.RET)
        elif a == 0x8001247C:
            sp = r(UC_MIPS_REG_SP)
            log.append(('snd', r(UC_MIPS_REG_A0), r(UC_MIPS_REG_A1), r(UC_MIPS_REG_A2), r(UC_MIPS_REG_A3)) + struct.unpack('<4I', uc.mem_read(P(sp + 0x10), 16)))
            uc.reg_write(UC_MIPS_REG_PC, X.RET)
    mu.hook_add(UC_HOOK_CODE, hook)
    u32 = lambda a: struct.unpack('<I', mu.mem_read(P(a), 4))[0]
    V = lambda i: afsub.AFV + 4 * i
    MS = 0x801E7000; OBJ = 0x801E7100
    mu.mem_write(P(MS + 0xC), b'delta\0\0\0'); mu.mem_write(P(0x8008CA6C), struct.pack('<I', MS))
    mu.mem_write(P(OBJ + 0x31), b'9'); mu.mem_write(P(afsub.AFV + 44), bytes(8))   # 12-12: 글자 = a0 + 0x31(숫자 인자) — 물체 +0x31 은 미끼(읽으면 안 됨)
    mu.mem_write(P(0x31), b'7' * 16)
    call(syms['kafload'], a0=2)
    k = afsub.key('DELTA', 3); n = struct.unpack_from('<I', blob, 0)[0]
    ent = [struct.unpack_from('<IHH', blob, 4 + 8 * i) for i in range(n)]
    off, sz = [(o, s) for kk, o, s in ent if kk == k][0]
    ch = u32(V(0))
    chk('읽기: 원래 → 힙 없이 AF 덩이 → 지도 덩이(DELTA.SYM 두 번)', [x[0] for x in log] == ['afload'] + ['mode', 'open', 'read', 'read', 'seek', 'read', 'close', 'mode'] * 2 and log[2][1] == b'DELTA.SYM' and ch == xasub.ASLOT and u32(afsub.AFV + 44) == xasub.WSLOT
        and not any(x[0] in ('alloc', 'free', 'load') for x in log), log)
    chk('  덩이 = 자료 (AF3)', ch and bytes(mu.mem_read(P(ch), sz)) == blob[off:off + sz] and blob[off] == 3)
    chk('  작전 물체 기록·반환값 보존', u32(V(1)) == MS and mu.reg_read(UC_MIPS_REG_V0) == 0x1234)
    log.clear(); call(syms['kafload'], a0=0)
    chk('같은 작전 다시 읽기(a0=0 → AF1) = AF 덩이만·지도 덩이 그대로', [x[0] for x in log] == ['afload'] + ['mode', 'open', 'read', 'read', 'seek', 'read', 'close', 'mode'] and u32(V(0)) == xasub.ASLOT and u32(afsub.AFV + 44) == xasub.WSLOT
        and bytes(mu.mem_read(P(xasub.ASLOT), 1))[0] == 1, log)
    ch1 = u32(V(0)); off1 = [(o, s) for kk, o, s in ent if kk == afsub.key('DELTA', 1)][0][0]
    # 재생: 묶음 1, 번호 1, 조각 2
    SP = 0x801F0000
    pcs = blob[off1 + 1]; p = off1 + 2; want = None
    for _ in range(pcs):
        pc, du, nl = blob[p], blob[p + 1], blob[p + 2]
        if pc == 2: want = (p - off1, du, nl)
        p += 3
        for _ in range(nl): p = blob.index(b'\0', p) + 1
    mu.mem_write(P(0x8008556C), struct.pack('<I', 1000))
    mu.mem_write(P(SP + 0x10), struct.pack('<6I', 1, 4, 2, 7, 1, 0)); log.clear()
    mu.reg_write(UC_MIPS_REG_SP, SP); mu.reg_write(UC_MIPS_REG_RA, X.END); mu.reg_write(UC_MIPS_REG_GP, X.GP)
    for r_, v in ((UC_MIPS_REG_A0, 0xB), (UC_MIPS_REG_A1, 2), (UC_MIPS_REG_A2, 1), (UC_MIPS_REG_A3, 3)): mu.reg_write(r_, v)
    mu.emu_start(syms['kafplay'], 0, count=100000)
    chk('재생 기록: 쪽·끝 VBlank', want and u32(V(2)) == ch1 + want[0] and u32(V(3)) == 1000 + want[1] * 4, (hex(u32(V(2))), u32(V(3)), want))
    chk('  소리 명령 인자 그대로', log == [('snd', 0xB, 2, 1, 3, 1, 4, 2, 7)], log)
    # 12-12: 명령 0xC(0x8004F534 — 스택 0x1c = 0) 도 같은 기록
    mu.mem_write(P(V(2)), bytes(4)); mu.mem_write(P(SP + 0x10), struct.pack('<4I', 1, 4, 2, 0)); log.clear()
    mu.reg_write(UC_MIPS_REG_SP, SP); mu.reg_write(UC_MIPS_REG_RA, X.END)
    for r_, v in ((UC_MIPS_REG_A0, 0xC), (UC_MIPS_REG_A1, 2), (UC_MIPS_REG_A2, 1), (UC_MIPS_REG_A3, 3)): mu.reg_write(r_, v)
    mu.emu_start(syms['kafplay'], 0, count=100000)
    chk('명령 0xC 재생도 쪽·끝 기록·인자 그대로', u32(V(2)) == ch1 + want[0] and log == [('snd', 0xC, 2, 1, 3, 1, 4, 2, 0)], (hex(u32(V(2))), log))
    # 프레임: XA 없음 → AF 쪽 그림
    p0 = u32(0x80086F1C); log.clear(); call(syms['ksframe'])
    pk = [bytes(mu.mem_read(P(p0 + 0x34 * i), 0x34)) for i in range((u32(0x80086F1C) - p0) // 0x34)]
    chk('프레임: 띠 + 글자 + 내보내기', pk and pk[0][0xB] == 0x62 and len(pk) > 2 and log[-1] == ('flush',), (len(pk), log[-2:]))
    y = struct.unpack_from('<h', pk[0], 0xE)[0]
    chk('  띠 y = 줄 수에 맞음', y == xasub.YB - 11 * (want[2] - 1) - 1, (y, want[2]))
    mu.mem_write(P(0x8008556C), struct.pack('<I', 1000 + want[1] * 4)); p0 = u32(0x80086F1C); call(syms['ksframe'])
    chk('끝 VBlank 지나면 안 그림·쪽 지움', u32(0x80086F1C) == p0 and u32(V(2)) == 0)
    # 묶음 0(지도 소리): 덩이 = 이 작전 WLD
    wch = u32(afsub.AFV + 44)
    wkey = afsub.key('DELTA', 0) & 0xFFFF | 0xFF << 16
    woff, wsz = [(o, z) for kk, o, z in ent if kk == wkey][0]
    chk('지도 소리 덩이 = 자료(DELTA)', wch and bytes(mu.mem_read(P(wch), wsz)) == blob[woff:woff + wsz] and u32(afsub.AFV + 48) == MS)
    p = woff + 1; sid, pc, du, nl = struct.unpack_from('<HBBB', blob, p + 0)
    for _ in range(3):                                         # 넷째 항목 고르기
        q = p + 5
        for _ in range(blob[p + 4]): q = blob.index(b'\0', q) + 1
        p = q
    sid, pc, du, nl = struct.unpack_from('<HBBB', blob, p)
    mu.mem_write(P(SP + 0x10), struct.pack('<6I', sid, 4, pc, 7, 1, 0)); log.clear()
    mu.reg_write(UC_MIPS_REG_SP, SP); mu.reg_write(UC_MIPS_REG_RA, X.END)
    for r_, v in ((UC_MIPS_REG_A0, 0xB), (UC_MIPS_REG_A1, 2), (UC_MIPS_REG_A2, 0), (UC_MIPS_REG_A3, 3)): mu.reg_write(r_, v)
    mu.emu_start(syms['kafplay'], 0, count=200000)
    chk('묶음 0 재생: 소리 번호·조각으로 쪽·끝', u32(V(2)) == wch + (p - woff) + 2 and u32(V(3)) == 1000 + 4 * du + 4 * want[1] * 0 + (u32(0x8008556C) - 1000) , (hex(u32(V(2))), hex(wch + p - woff + 2), u32(V(3)), du))
    chk('  소리 명령 인자 그대로', log == [('snd', 0xB, 2, 0, 3, sid, 4, pc, 7)], log)
    mu.mem_write(P(SP + 0x10), struct.pack('<6I', 0xFFF, 4, 0, 7, 1, 0)); mu.mem_write(P(V(2)), struct.pack('<I', 0)); log.clear()
    mu.reg_write(UC_MIPS_REG_SP, SP); mu.reg_write(UC_MIPS_REG_RA, X.END); mu.reg_write(UC_MIPS_REG_A2, 0)
    mu.emu_start(syms['kafplay'], 0, count=200000)
    chk('묶음 0 없는 번호 = 기록 없이 그대로', u32(V(2)) == 0 and log and log[0][3] == 0, log)
    # 다른 작전으로 바뀐 뒤 읽기 = 옛 덩이 안 풂
    mu.mem_write(P(0x8008CA6C), struct.pack('<I', MS + 0x100)); mu.mem_write(P(MS + 0x10C), b'island\0\0'); log.clear()
    call(syms['kafload'], a0=0)
    chk('작전 바뀜 = AF·지도 덩이 새로(island)', [x[0] for x in log] == ['afload'] + ['mode', 'open', 'read', 'read', 'seek', 'read', 'close', 'mode'] * 2 and u32(V(1)) == MS + 0x100 and u32(afsub.AFV + 48) == MS + 0x100, log)
    print('전체', 'OK' if ok else '✗'); return ok


if __name__ == '__main__':
    sys.exit(0 if main(*sys.argv[1:]) else 1)
