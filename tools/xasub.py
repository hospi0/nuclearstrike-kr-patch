# -*- coding: utf-8 -*-
r"""무전(AXA) 자막 (2026-12-10, docs §9) — 자료 묶음 + 훅 조각. build_poc.py 가 부름.
  자료: /DATA/DMZ.SYM(디버그 심볼, 코드가 «.SYM» 을 안 엶) 자리에 그대로 씀(크기 158 KB 안).
        색인 320 × (u16 위치, u16 크기)(열쇠 = AXA 번호·32 + 채널−1) + 클립 덩이:
        u8 쪽 수, 쪽마다 u16 시작·u16 끝(경과 섹터 = 초 × 150), u8 줄 수, 줄(한글 부호, NUL 끝).
  재생 경로(정적 확인): 0x8006A42C(채널 1~32, AXA 0~9) 등 3곳 → jal 0x8006A370(a0 = 구조체: +0 'AXA_nn.XA', +0x1C 채널, +0x20 길이)
        → 0x80069D4C 시작(gp+0x828 = 재생 표시 포인터, *=1). 매 프레임 0x80069E08: GetlocP → gp+0x80E~0x810, 시작 LOC 0x80086E18.
  훅: · ksopen = jal 0x8006A370 3곳(0x8006A4AC·0x8006A4F4·0x8006A558) 대신 — 옛 덩이 풀기 → DMZ.SYM 통째 읽기(0x8004A0A8) → 그 클립 덩이만 할당(*(gp+0x12C))·복사 → 큰 덩이 풀기(*(0x8008672C)) → j 0x8006A370
      · ksframe = 프레임 그리기 끝 0x80040850 의 jal 0x80040C0C 대신 — 재생 중(*(*(gp+0x828)) == 1)이면 경과 = PosToInt(현재) + 150 − PosToInt(시작) 로 쪽 찾아
        어두운 반투명 띠(E1 + TILE 0x62) + 검은 그림자 + 흰 글자(가운데 0x80064100), 끝났으면 덩이 풀기 → j 0x80040C0C"""
import os, sys, glob, struct, re
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
SUBFILE = 'DMZ.SYM'
VARS = 0x80064640            # 덩이 포인터·임시 포인터·임시 크기·원본 위치 (kclip 자리 끝, 24 B)
NAME_AT = 0x80064650         # 'DMZ.SYM\0'
YB, LH, MAXW, MAXL = 222, 11, 290, 3
UNIT = 150


def load_tr():
    """→ {(axa, ch): [(시작, 끝, 문장)]}"""
    ko = {}
    for p in sorted(glob.glob(os.path.join(ROOT, 'work', 'tr', 'ko_xa_*.tsv'))):
        for l in open(p, encoding='utf-8').read().splitlines():
            k, _, v = l.partition('\t')
            if v.strip(): ko[k] = v
    rows = {}
    for k, v in ko.items():
        m = re.match(r'AXA_(\d\d)_(\d\d)@([\d.]+)-([\d.]+)$', k)
        rows.setdefault((int(m.group(1)), int(m.group(2))), []).append((float(m.group(3)), float(m.group(4)), v))
    for c in rows: rows[c].sort()
    return rows


def wrap(s, width):
    words = s.split(' '); lines = []; cur = ''
    for w in words:
        t = (cur + ' ' + w) if cur else w
        if width(t) <= MAXW or not cur: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines


def pages(start, end, s, width):
    L = wrap(s, width)
    if len(L) <= MAXL: return [(start, end, L)]
    groups = [L[i:i + MAXL] for i in range(0, len(L), MAXL)]
    tot = sum(len(' '.join(g)) for g in groups); out = []; t = start
    for g in groups:
        d = (end - start) * len(' '.join(g)) / tot; out.append((t, t + d, g)); t += d
    return out


def build_blob(codec, adv_of, punct_sp):
    width = lambda t: sum(10 if '가' <= ch <= '힣' or ch in ('/', '·') else adv_of(ch) for ch in t)
    rows = load_tr()
    chunks = {}
    for (axa, ch), segs in rows.items():
        P = []
        for a, b, v in segs: P += pages(a, b, punct_sp(v), width)
        out = bytearray([len(P)])
        for a, b, L in P:
            out += struct.pack('<HHB', int(round(a * UNIT)), int(round(b * UNIT)) + 15, len(L))
            for l in L: out += codec.encode(l) + b'\0'
        chunks[axa * 32 + ch - 1] = bytes(out)
    idx = bytearray(320 * 4); body = bytearray(); off = len(idx)
    for k in sorted(chunks):
        c = chunks[k]; struct.pack_into('<HH', idx, 4 * k, off + len(body), len(c)); body += c
        body += b'\0' * (-len(body) % 4)
    blob = bytes(idx + body); assert len(blob) < 0x10000, len(blob)
    return blob, len(chunks), sum(len(r) for r in rows.values())


def hilo(a):
    hi = (a + 0x8000) >> 16; lo = a - (hi << 16)
    return hex(hi), str(lo)


def asm_params():
    p = {}
    for i, nm in enumerate(('VCHUNK', 'VTMP', 'VSZ', 'VSRC')):
        p[nm + '_HI'], p[nm + '_LO'] = hilo(VARS + 4 * i)
    p['NAME_HI'], p['NAME_LO'] = hilo(NAME_AT)
    p.update(YB=YB, LH=LH, FRAME_ORIG=hex(FRAME_ORIG))
    p['XSLOT_HI'], p['XSLOT_LO'] = hilo(XSLOT)
    return p


# 12-10 실기 크래시 2번째(crash2): 힙 여유 1.3 KB 뿐 — 자막 덩이를 힙에 두면 위쪽 할당이라도 가운데 남아 DELTA.WLD 할당 실패
#   → 덩이는 고정 칸(힙 끝 0x801FBFF8 과 스택 사이, 스테이트 14장 모두 안 씀), 힙은 짧은 임시 읽기에만
XSLOT, ASLOT, MSLOT, WSLOT = 0x801FC000, 0x801FC200, 0x801FC400, 0x801FC800
SLOT_CAP = {'X': 0x200, 'A': 0x200, 'M': 0x400, 'W': 0x800}

PIECES = {}
PIECES['kfree'] = r'''
  lui   $t9, {VCHUNK_HI}
  lw    $a0, {VCHUNK_LO}($t9)
  nop
  beqz  $a0, kf_r
  sw    $zero, {VCHUNK_LO}($t9)
  nop
  nop
  nop
  jr    $ra
  nop
kf_r:
  jr    $ra
  nop
'''
PIECES['ksopen'] = r'''
  addiu $sp, $sp, -0x30
  sw    $ra, 0x2c($sp)
  sw    $s0, 0x20($sp)
  sw    $s1, 0x24($sp)
  sw    $s2, 0x28($sp)
  move  $s0, $a0
  jal   {kfree}
  move  $s1, $a1
  lbu   $t0, 4($s0)
  lbu   $t1, 5($s0)
  addiu $t0, $t0, -0x30
  sll   $t2, $t0, 3
  sll   $t0, $t0, 1
  addu  $t0, $t0, $t2
  addiu $t1, $t1, -0x30
  addu  $t0, $t0, $t1
  lw    $t1, 0x1c($s0)
  sll   $t0, $t0, 5
  addu  $s2, $t0, $t1
  addiu $s2, $s2, -1
  lui   $a0, {XNEED_HI}
  jal   {kmemok}
  ori   $a0, $a0, {XNEED_LO}
  beqz  $v0, ko_go
  nop
  sltiu $at, $s2, 320
  beqz  $at, ko_go
  lui   $a0, {NAME_HI}
  addiu $a0, $a0, {NAME_LO}
  lui   $a1, 0x8008
  lw    $a1, 0x6738($a1)
  lui   $a2, {VTMP_HI}
  addiu $a2, $a2, {VTMP_LO}
  addiu $a3, $a2, 4
  sw    $zero, 0($a2)
  jal   0x8004a0a8
  sw    $zero, 0x10($sp)
  j     {ksopen2}
  nop
ko_go:
  move  $a0, $s0
  move  $a1, $s1
  lw    $ra, 0x2c($sp)
  lw    $s0, 0x20($sp)
  lw    $s1, 0x24($sp)
  lw    $s2, 0x28($sp)
  j     0x8006a370
  addiu $sp, $sp, 0x30
'''
# ksopen 뒷부분(ksopen 프레임 그대로): v0 = 읽기 결과
PIECES['ksopen2'] = r'''
  lui   $t9, {VTMP_HI}
  lw    $t8, {VTMP_LO}($t9)
  bltz  $v0, k2_fb
  sll   $t0, $s2, 2
  beqz  $t8, k2_go
  addu  $t0, $t0, $t8
  lhu   $t1, 0($t0)
  lhu   $a0, 2($t0)
  addu  $t1, $t1, $t8
  sw    $t1, {VSRC_LO}($t9)
  beqz  $a0, k2_fb
  sw    $a0, {VSZ_LO}($t9)
  lui   $v0, {XSLOT_HI}
  addiu $v0, $v0, {XSLOT_LO}
  nop
  nop
  beqz  $v0, k2_fb
  lui   $t9, {VTMP_HI}
  sw    $v0, {VCHUNK_LO}($t9)
  lw    $t1, {VSRC_LO}($t9)
  lw    $t2, {VSZ_LO}($t9)
  move  $t3, $v0
k2_cp:
  lbu   $t4, 0($t1)
  addiu $t1, $t1, 1
  addiu $t2, $t2, -1
  sb    $t4, 0($t3)
  bnez  $t2, k2_cp
  addiu $t3, $t3, 1
k2_fb:
  lui   $t9, {VTMP_HI}
  lw    $a0, {VTMP_LO}($t9)
  nop
  beqz  $a0, k2_go
  lui   $v0, 0x8008
  lw    $v0, 0x672c($v0)
  nop
  jalr  $v0
  nop
k2_go:
  move  $a0, $s0
  move  $a1, $s1
  lw    $ra, 0x2c($sp)
  lw    $s0, 0x20($sp)
  lw    $s1, 0x24($sp)
  lw    $s2, 0x28($sp)
  j     0x8006a370
  addiu $sp, $sp, 0x30
'''
# ksframe: 프레임 끝. s0 = 덩이 커서, s1 = 경과, s2 = 남은 쪽, s3 = 줄 수, s4 = 옛 색 낱말
PIECES['ksframe'] = r'''
  addiu $sp, $sp, -0x40
  sw    $ra, 0x3c($sp)
  sw    $s0, 0x20($sp)
  sw    $s1, 0x24($sp)
  sw    $s2, 0x28($sp)
  sw    $s3, 0x2c($sp)
  sw    $s4, 0x30($sp)
  lui   $t9, {VCHUNK_HI}
  lw    $s0, {VCHUNK_LO}($t9)
  lw    $t0, 0x828($gp)
  beqz  $s0, kx_end
  nop
  beqz  $t0, kx_stop
  nop
  lw    $t1, 0($t0)
  addiu $at, $zero, 1
  bne   $t1, $at, kx_stop
  lbu   $t1, 0x80e($gp)
  lbu   $t2, 0x80f($gp)
  lbu   $t3, 0x810($gp)
  sb    $t1, 0x10($sp)
  sb    $t2, 0x11($sp)
  sb    $t3, 0x12($sp)
  sb    $zero, 0x13($sp)
  jal   0x8007a14c
  addiu $a0, $sp, 0x10
  move  $s1, $v0
  lui   $a0, 0x8008
  jal   0x8007a14c
  addiu $a0, $a0, 0x6e18
  subu  $s1, $s1, $v0
  addiu $s1, $s1, 150
  lbu   $s2, 0($s0)
  j     {kspage}
  addiu $s0, $s0, 1
kx_stop:
  jal   {kfree}
  nop
kx_end:
  j     {kafdraw}
  nop
'''
PIECES['ksfend'] = r'''
  lw    $ra, 0x3c($sp)
  lw    $s0, 0x20($sp)
  lw    $s1, 0x24($sp)
  lw    $s2, 0x28($sp)
  lw    $s3, 0x2c($sp)
  lw    $s4, 0x30($sp)
  j     {FRAME_ORIG}
  addiu $sp, $sp, 0x40
'''
# kspage: ksframe 프레임 그대로 — 쪽 찾기·그리기 → kx_end 로(ksframe 끝 주소 = {ksfend})
PIECES['kspage'] = r'''
kp_lp:
  beqz  $s2, kp_out
  lbu   $t0, 0($s0)
  lbu   $t1, 1($s0)
  lbu   $t2, 2($s0)
  lbu   $t3, 3($s0)
  lbu   $s3, 4($s0)
  sll   $t1, $t1, 8
  or    $t0, $t0, $t1
  sll   $t3, $t3, 8
  or    $t2, $t2, $t3
  addiu $s0, $s0, 5
  slt   $at, $s1, $t0
  bnez  $at, kp_skip
  slt   $at, $s1, $t2
  bnez  $at, kp_draw
  nop
kp_skip:
  beqz  $s3, kp_next
  nop
kp_sk1:
  lbu   $t0, 0($s0)
  addiu $s0, $s0, 1
  bnez  $t0, kp_sk1
  nop
  addiu $s3, $s3, -1
  bnez  $s3, kp_sk1
  nop
kp_next:
  b     kp_lp
  addiu $s2, $s2, -1
kp_draw:
  j     {ksdraw}
  nop
kp_out:
  lui   $t8, {SUBV_HI}
  lw    $t8, {SUBEND_LO}($t8)
  nop
  jr    $t8
  nop
'''
# ksdraw: 띠 + 줄들(그림자·흰 글자) → ksframe 끝
# ksdraw/ksline: 가운데 x·띠 폭·마지막 줄 y·끝난 뒤 갈 곳 = 변수 SUBV(+0x10 h, +0x12 h, +0x14 h, +0xC 주소) — 게임 프레임(160·304·222·ksfend) / 영상(mvsub 가 바꿈)
PIECES['ksdraw'] = r'''
  lw    $s4, 0x3d0($gp)
  lui   $t9, 0x8008
  lw    $v0, 0x6f1c($t9)
  addiu $t0, $s3, -1
  sll   $t1, $t0, 3
  addu  $t1, $t1, $t0
  addu  $t1, $t1, $t0
  addu  $t1, $t1, $t0
  lui   $t8, {SUBV_HI}
  lh    $t2, {SUBYB_LO}($t8)
  addiu $v1, $v0, 0x34
  subu  $s1, $t2, $t1
  sw    $v1, 0x6f1c($t9)
  addiu $at, $zero, 4
  sb    $at, 3($v0)
  lui   $at, 0xe100
  sw    $at, 4($v0)
  lui   $at, 0x6200
  sw    $at, 8($v0)
  lh    $t4, {SUBCX_LO}($t8)
  lh    $t5, {SUBBW_LO}($t8)
  addiu $t2, $s1, -1
  srl   $t6, $t5, 1
  subu  $t6, $t4, $t6
  andi  $t6, $t6, 0xffff
  sll   $t2, $t2, 16
  or    $t2, $t2, $t6
  sw    $t2, 0xc($v0)
  sll   $t3, $s3, 3
  addu  $t3, $t3, $s3
  addu  $t3, $t3, $s3
  addu  $t3, $t3, $s3
  addiu $t3, $t3, 1
  sll   $t3, $t3, 16
  or    $t3, $t3, $t5
  jal   {kcount}
  sw    $t3, 0x10($v0)
  j     {ksline}
  nop
'''
PIECES['ksline'] = r'''
kd_ln:
  lui   $at, 0xff00
  and   $t0, $s4, $at
  sw    $t0, 0x3d0($gp)
  lui   $t8, {SUBV_HI}
  lh    $a1, {SUBCX_LO}($t8)
  move  $a0, $s0
  addiu $a1, $a1, 1
  jal   0x80064100
  addiu $a2, $s1, 1
  lui   $at, 0xff00
  and   $t0, $s4, $at
  lui   $at, 0x80
  ori   $at, $at, 0x8080
  or    $t0, $t0, $at
  sw    $t0, 0x3d0($gp)
  lui   $t8, {SUBV_HI}
  lh    $a1, {SUBCX_LO}($t8)
  move  $a0, $s0
  jal   0x80064100
  move  $a2, $s1
kd_nul:
  lbu   $t0, 0($s0)
  addiu $s0, $s0, 1
  bnez  $t0, kd_nul
  nop
  addiu $s3, $s3, -1
  bnez  $s3, kd_ln
  addiu $s1, $s1, {LH}
  sw    $s4, 0x3d0($gp)
  lui   $t8, {SUBV_HI}
  lw    $t8, {SUBEND_LO}($t8)
  nop
  jr    $t8
  nop
'''
JAL_OPEN = [0x8006A4AC, 0x8006A4F4, 0x8006A558]
JAL_FRAME = 0x80040830          # 12-10 밤: 0x80040850(마지막 글자 내보내기) 몫은 게임 중 실기에서 화면에 안 남음 → HUD 그리기(0x80054EB4) 직전에 끼워 HUD 와 같은 묶음으로
FRAME_ORIG = 0x80054EB4

LAYOUT = [(0x80044CA8, 0x80044E6C, ['ksframe', 'kspage', 'kfree', 'ksfend']),
          (0x80072AC8, 0x80072B98, ['ksopen']),
          (0x80077124, 0x800771E0, ['ksopen2']),
          (0x8007350C, 0x800735B8, ['ksdraw']),
          (0x80073CA0, 0x80073D3C, ['ksline'])]
