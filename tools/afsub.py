# -*- coding: utf-8 -*-
r"""게임 중 짧은 무전(AF) 자막 (2026-12-10, docs §12) — 자료 묶음 + 훅 조각. build_poc.py 가 부름.
  경로(정적 확인): 무전 대본(0x8004F490, 분기표 0x80010D58)
     · 명령 0x32 → 0x8004F754 jal 0x8004C63C = AF 묶음 읽기('%s.af%c', 글자 = a0 + 0x31 — ★a0 는 숫자(0x8004F754 = lhu 2(s0), 0x8004D428 = 0). 12-12 까지 lbu 0x31(a0) 로 잘못 읽어 AF 자막이 한 번도 안 맞았음, 작전 이름 = *(0x8008CA6C)+0xC 'delta' 등) → 소리 명령 8 로 올림
     · 명령 0x2A → 0x8004F6CC jal 0x8001247C(0xB, 2 = 묶음(1 = AF), 3 = 번호(0x10(sp) = AF 머리 +0xC 번호), 4 = 조각(0x18(sp)), 7 …)
  자료: /DATA/DELTA.SYM(디버그 심볼, 안 읽힘) 자리 = u32 개수 + 항목(u32 열쇠 = 이름[1] | 이름[5]<<8 | 글자<<16, u16 위치, u16 크기) + 덩이
        덩이 = u8 AF 번호, u8 조각 수, 조각마다 u8 조각, u8 길이(VBlank/4), u8 줄 수, 줄(NUL 끝).
  훅: kafload = AF 묶음 읽기 두 곳(0x8004F754·0x8004D428) — 원래 읽기 뒤 DELTA.SYM 통째 읽기 → 그 (작전, AF) 덩이만 할당·복사 → 큰 덩이 풀기(원래도 CD 읽는 자리)
          옛 덩이는 같은 작전 물체(*(0x8008CA6C))일 때만 풂(작전이 바뀌면 힙이 새로 잡혔을 수 있어 버림)
      kafplay = 0x8004F6CC jal 0x8001247C 대신 — 묶음 1·번호 = 덩이 번호면 조각 찾아 쪽 포인터·끝 VBlank 기록(CD 안 건드림, t 레지스터만) → j 0x8001247C
      kafdraw = ksframe 의 «XA 덩이 없음» 끝 — 쪽 있고 VBlank < 끝이면 xasub 의 ksdraw 로 그림"""
import os, sys, glob, re, struct
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
SUBFILE = 'DELTA.SYM'
AFV = 0x80063F8C                     # 죽은 함수 자리(68 B): 변수 8개 + 파일 이름
NAMES = {'DELTA': 'delta', 'DMZ': 'dmz', 'E3DEMO': 'e3demo', 'FORTRESS': 'fortress', 'ISLAND': 'island', 'PEACE1': 'peace1', 'PEACE2': 'peace2'}
JAL_LOAD = [0x8004F754, 0x8004D428]
JAL_PLAY = [0x8004F6CC, 0x8004F534]   # 대본 소리 명령 0xB · 12-12 실기(u1212h «이건 안 나옴»): 명령 0xC(같은 꼬리표·스택 배치 — 묶음 a2 = s1≠0, 번호 0x10, 조각 0x18)도
VPS = 60                              # NTSC VBlank/초


def key(mission, af):
    n = NAMES[mission].encode() + bytes(8)
    return n[1] | n[5] << 8 | (0x30 + af) << 16


def build_blob(codec, width, wrap, punct_sp):
    asr = {}
    for l in open(os.path.join(ROOT, 'work', 'voice', 'af_asr2.tsv'), encoding='utf-8').read().splitlines()[1:]:
        p = l.split('\t'); asr[p[0]] = float(p[2])
    ko = {}
    for l in open(os.path.join(ROOT, 'work', 'tr', 'ko_af.tsv'), encoding='utf-8').read().splitlines():
        k, _, v = l.partition('\t')
        if v.strip(): ko[k] = punct_sp(v)
    groups = {}
    for k, v in ko.items():
        m = re.match(r'(\w+?)_AF(\d)_(\d+)$', k)
        groups.setdefault((m.group(1), int(m.group(2))), []).append((int(m.group(3)), asr[k], v))
    dirs = []; body = bytearray()
    for (ms, af), L in sorted(groups.items()):
        c = bytearray([af, len(L)])
        for pc, sec, v in sorted(L):
            lines = wrap(v, width)[:3]
            c += bytes([pc, min(255, int((sec + 0.8) * VPS / 4) + 1), len(lines)])
            for ln in lines: c += codec.encode(ln) + b'\0'
        dirs.append((key(ms, af), len(body), len(c))); body += c; body += b'\0' * (-len(body) % 4)
    nw = 0
    for ms, L in sorted(wld_rows().items()):                 # 지도 소리(묶음 0): 열쇠 글자 자리 0xFF
        c = bytearray([len(L)])
        for sid, pc, sec, v in L:
            v = punct_sp(v); lines = wrap(v, width)[:3]
            c += struct.pack('<HBBB', sid, pc, min(255, int((sec + 0.8) * VPS / 4) + 1), len(lines))
            for ln in lines: c += codec.encode(ln) + b'\0'
        n = NAMES[ms].encode() + bytes(8)
        dirs.append((n[1] | n[5] << 8 | 0xFF << 16, len(body), len(c))); body += c; body += b'\0' * (-len(body) % 4); nw += len(L)
    head = struct.pack('<I', len(dirs)); base = 4 + 8 * len(dirs)
    for k, o, n in dirs: head += struct.pack('<IHH', k, base + o, n)
    blob = head + bytes(body); assert len(blob) < 0x10000
    return blob, len(dirs), len(ko) + nw


def wld_rows():
    """→ {작전: [(소리 번호(FAPG +0xC), 조각, 초, 번역)]} — work/voice/wld_asr.tsv(작전@FAPG위치_조각) + work/tr/ko_wld_en.tsv(영어 → 한글)"""
    en2ko = {}
    for l in open(os.path.join(ROOT, 'work', 'tr', 'ko_wld_en.tsv'), encoding='utf-8').read().splitlines():
        k, _, v = l.partition('\t')
        if v.strip(): en2ko[k] = v
    id2ko = {}                                                  # 12-10 demucs 다시 받아쓰기(voice_asr2) 조각 = 조각 id → 한글
    pid = os.path.join(ROOT, 'work', 'tr', 'ko_wld_id.tsv')
    if os.path.exists(pid):
        for l in open(pid, encoding='utf-8').read().splitlines():
            k, _, v = l.partition('\t')
            if v.strip(): id2ko[k] = v
    out = {}; wld = {}
    for l in open(os.path.join(ROOT, 'work', 'voice', 'wld_asr.tsv'), encoding='utf-8').read().splitlines()[1:]:
        k, n, sr, sec, en = l.split('\t')
        ko = id2ko.get(k) or en2ko.get(en)
        if not ko: continue
        m = re.match(r'(\w+)@([0-9A-F]+)_(\d+)$', k); ms, off, pc = m.group(1), int(m.group(2), 16), int(m.group(3))
        if ms not in wld: wld[ms] = open(os.path.join(ROOT, 'work', 'disc0', 'DATA', ms + '.WLD'), 'rb').read()
        assert wld[ms][off:off + 4] == b'FAPG'
        out.setdefault(ms, []).append((struct.unpack_from('<H', wld[ms], off + 0xC)[0], pc, float(sec), ko))
    return out


def hilo(a):
    hi = (a + 0x8000) >> 16; lo = a - (hi << 16)
    return hex(hi), str(lo)


def asm_params():
    p = {}
    for i, nm in enumerate(('AFCH', 'AFMS', 'AFPG', 'AFEND', 'AFTMP', 'AFSZ0', 'AFSRC', 'AFSZ')):
        p[nm + '_HI'], p[nm + '_LO'] = hilo(AFV + 4 * i)
    p['AFNAME_HI'], p['AFNAME_LO'] = hilo(AFV + 32)
    p['WCH_LO'] = hilo(AFV + 44)[1]; p['WMS_LO'] = hilo(AFV + 48)[1]     # 지도 소리 덩이·그 작전 물체
    import xasub
    p['ASLOT_HI'], p['ASLOT_LO'] = hilo(xasub.ASLOT); p['WSLOT_HI'], p['WSLOT_LO'] = hilo(xasub.WSLOT)
    return p


PIECES = {}
PIECES['kafload'] = r'''
  addiu $sp, $sp, -0x30
  sw    $ra, 0x2c($sp)
  sw    $s0, 0x20($sp)
  sw    $s1, 0x24($sp)
  jal   0x8004c63c
  move  $s0, $a0
  sw    $v0, 0x1c($sp)
  lui   $t9, {AFCH_HI}
  lw    $a0, {AFCH_LO}($t9)
  lw    $t0, {AFMS_LO}($t9)
  lui   $t1, 0x8009
  lw    $t1, -0x3594($t1)
  sw    $zero, {AFCH_LO}($t9)
  sw    $zero, {AFPG_LO}($t9)
  beqz  $a0, ka_ld
  sw    $t1, {AFMS_LO}($t9)
  bne   $t0, $t1, ka_ld
  lui   $v0, 0x8008
  nop
  nop
  nop
  nop
ka_ld:
  j     {kafload1}
  nop
'''
# 12-12 실기(u1212e·f·g, 델타 작전 중 «음성은 나오는데 자막 없음»): 작전 중 힙 가장 큰 빈 블록 2,940 B < DELTA.SYM 통째 읽기(ANEED 15.9 KB)
#   → kmemok 이 매번 건너뜀. 힙 없이 mvsub.kgrab(이름, 열쇠, 칸, 최대)로 목차·덩이만 읽음. AF 열쇠 글자 = a0 + 0x31(숫자 인자).
PIECES['kafload1'] = r'''
  lui   $t1, 0x8009
  lw    $t1, -0x3594($t1)
  nop
  beqz  $t1, ka1_end
  lbu   $s1, 0xd($t1)
  lbu   $t2, 0x11($t1)
  addiu $t3, $s0, 0x31
  sll   $t2, $t2, 8
  or    $s1, $s1, $t2
  andi  $t3, $t3, 0xff
  sll   $t3, $t3, 16
  or    $s1, $s1, $t3
  lui   $a0, {AFNAME_HI}
  addiu $a0, $a0, {AFNAME_LO}
  move  $a1, $s1
  lui   $a2, {ASLOT_HI}
  addiu $a2, $a2, {ASLOT_LO}
  jal   {kgrab}
  addiu $a3, $zero, 0x200
  beqz  $v0, ka1_w
  lui   $t9, {AFCH_HI}
  lui   $t0, {ASLOT_HI}
  addiu $t0, $t0, {ASLOT_LO}
  sw    $t0, {AFCH_LO}($t9)
ka1_w:
  j     {kafload2}
  nop
ka1_end:
  j     {kafend}
  nop
'''
# 지도 소리(WLD) 덩이: 없거나 작전 물체가 바뀌었으면 (이름[1], 이름[5], 0xFF) 열쇠로 WSLOT 에
PIECES['kafload2'] = r'''
  lui   $t9, {AFCH_HI}
  lw    $t0, {WCH_LO}($t9)
  lui   $t1, 0x8009
  lw    $t1, -0x3594($t1)
  lw    $t2, {WMS_LO}($t9)
  beqz  $t0, k2_ld
  nop
  beq   $t1, $t2, k2_end
  nop
k2_ld:
  sw    $zero, {WCH_LO}($t9)
  sw    $t1, {WMS_LO}($t9)
  andi  $a1, $s1, 0xffff
  lui   $at, 0xff
  j     {kafwl}
  or    $a1, $a1, $at
k2_end:
  j     {kafend}
  nop
'''
PIECES['kafwl'] = r'''
  lui   $a0, {AFNAME_HI}
  addiu $a0, $a0, {AFNAME_LO}
  lui   $a2, {WSLOT_HI}
  addiu $a2, $a2, {WSLOT_LO}
  jal   {kgrab}
  addiu $a3, $zero, 0x800
  beqz  $v0, kw_e
  lui   $t9, {AFCH_HI}
  lui   $t0, {WSLOT_HI}
  addiu $t0, $t0, {WSLOT_LO}
  sw    $t0, {WCH_LO}($t9)
kw_e:
  j     {kafend}
  nop
'''
PIECES['kafend'] = r'''
  lw    $v0, 0x1c($sp)
  lw    $ra, 0x2c($sp)
  lw    $s0, 0x20($sp)
  lw    $s1, 0x24($sp)
  jr    $ra
  addiu $sp, $sp, 0x30
'''
# kafplay: a0~a3·스택 인자 그대로 두고 t 레지스터만
PIECES['kafplay'] = r'''
  addiu $at, $zero, 1
  bne   $a2, $at, kq_n
  nop
  j     {kafplay_af}
  nop
kq_n:
  beqz  $a2, kq_w
  nop
  j     0x8001247c
  nop
kq_w:
  j     {kwplay}
  nop
'''
PIECES['kafplay_af'] = r'''
  lui   $t9, {AFCH_HI}
  lw    $t0, {AFCH_LO}($t9)
  lw    $t1, 0x10($sp)
  beqz  $t0, ka_go
  lw    $t3, 0x18($sp)
  lbu   $t2, 0($t0)
  lbu   $t4, 1($t0)
  addiu $t0, $t0, 2
  bne   $t1, $t2, ka_go
  nop
  j     {kafplay2}
  nop
ka_go:
  j     0x8001247c
  nop
'''
# kwplay: 묶음 0(지도 소리) — 덩이 = u8 개수, 항목(u16 소리 번호, u8 조각, u8 길이, u8 줄 수, 줄). t 레지스터만
PIECES['kwplay'] = r'''
  lui   $t9, {AFCH_HI}
  lw    $t0, {WCH_LO}($t9)
  lw    $t1, 0x10($sp)
  beqz  $t0, kp0_go
  lw    $t3, 0x18($sp)
  lbu   $t4, 0($t0)
  addiu $t0, $t0, 1
  j     {kwplay_l}
  nop
kp0_go:
  j     0x8001247c
  nop
'''
PIECES['kwplay_l'] = r'''
  beqz  $t4, kw_go
  lbu   $t5, 0($t0)
  lbu   $t6, 1($t0)
  lbu   $t7, 2($t0)
  sll   $t6, $t6, 8
  or    $t5, $t5, $t6
  bne   $t5, $t1, kw_sk
  nop
  beq   $t7, $t3, kw_hit
  nop
kw_sk:
  j     {kwskip}
  nop
kw_hit:
  j     {kwhit}
  addiu $t0, $t0, 2
kw_go:
  j     0x8001247c
  nop
'''
PIECES['kwskip'] = r'''
  lbu   $t7, 4($t0)
  addiu $t0, $t0, 5
ks_s:
  beqz  $t7, ks_nx
  nop
ks_c:
  lbu   $t5, 0($t0)
  addiu $t0, $t0, 1
  bnez  $t5, ks_c
  nop
  b     ks_s
  addiu $t7, $t7, -1
ks_nx:
  addiu $t4, $t4, -1
  j     {kwplay_l}
  nop
'''
PIECES['kwhit'] = r'''
  lbu   $t6, 1($t0)
  sw    $t0, {AFPG_LO}($t9)
  lui   $t5, 0x8008
  lw    $t5, 0x556c($t5)
  sll   $t6, $t6, 2
  addu  $t5, $t5, $t6
  sw    $t5, {AFEND_LO}($t9)
  j     0x8001247c
  nop
'''
PIECES['kafplay2'] = r'''
kq_lp:
  beqz  $t4, kq2_go
  lbu   $t5, 0($t0)
  lbu   $t6, 1($t0)
  lbu   $t7, 2($t0)
  beq   $t5, $t3, kq_hit
  addiu $t0, $t0, 3
  beqz  $t7, kq_nx
  nop
kq_s1:
  lbu   $t5, 0($t0)
  addiu $t0, $t0, 1
  bnez  $t5, kq_s1
  nop
  addiu $t7, $t7, -1
  bnez  $t7, kq_s1
  nop
kq_nx:
  b     kq_lp
  addiu $t4, $t4, -1
kq_hit:
  addiu $t0, $t0, -3
  sw    $t0, {AFPG_LO}($t9)
  lui   $t5, 0x8008
  lw    $t5, 0x556c($t5)
  sll   $t6, $t6, 2
  addu  $t5, $t5, $t6
  sw    $t5, {AFEND_LO}($t9)
kq2_go:
  j     0x8001247c
  nop
'''
# kafdraw: ksframe 프레임 그대로(XA 덩이 없을 때) — 쪽(조각·길이·줄 수·줄) → s0 = 첫 줄, s3 = 줄 수 → ksdraw
PIECES['kafdraw'] = r'''
  lui   $t9, {AFCH_HI}
  lw    $s0, {AFPG_LO}($t9)
  lw    $t0, {AFEND_LO}($t9)
  beqz  $s0, kd_no
  lui   $t1, 0x8008
  lw    $t1, 0x556c($t1)
  nop
  slt   $at, $t1, $t0
  bnez  $at, kd_go
  nop
  sw    $zero, {AFPG_LO}($t9)
kd_no:
  j     {ksfend}
  nop
kd_go:
  lbu   $s3, 2($s0)
  j     {ksdraw}
  addiu $s0, $s0, 3
'''
LAYOUT = [(0x80071F70, 0x80072000, ['kafload']),             # 죽은 함수 셋 이어짐(스테이트 참조 0)
          (0x80049D6C, 0x80049DDC, ['kafplay2']),
          (0x8004A874, 0x8004A8CC, ['kafload2']),
          (0x8007BC94, 0x8007BCE4, ['kafend']),
          (0x80072E84, 0x80072EC4, ['kafdraw'])]

AUTO = ['kafplay', 'kafplay_af', 'kwplay', 'kwplay_l', 'kwskip', 'kwhit', 'kafwl']
FREE = [(0x80074914, 0x80074958), (0x80049E5C, 0x80049EA0), (0x80044C28, 0x80044C4C), (0x8005B3B0, 0x8005B3D4), (0x8004A6AC, 0x8004A6CC),
        (0x8007A028, 0x8007A048), (0x8006B35C, 0x8006B37C), (0x8005C7D8, 0x8005C7F8), (0x8001623C, 0x8001625C), (0x8004AA40, 0x8004AA5C),
        (0x80064154, 0x80064178), (0x80072CA4, 0x80072CBC), (0x80072010, 0x80072028), (0x80064978, 0x80064990), (0x8004A5DC, 0x8004A5F4), (0x80079B2C, 0x80079B44), (0x800769C4, 0x800769DC),
        (0x80042E08, 0x80042E5C), (0x80076914, 0x8007696C), (0x80077124, 0x800771E0)]   # 12-12 힙 없는 읽기로 빈 옛 복사 조각(kafcopy·kafcp2)·무전 ksopen2 자리
# ↑ 12-10 deadcode(24 B 이상) + 스테이트 5장 RAM 참조 0
