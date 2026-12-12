# -*- coding: utf-8 -*-
r"""동영상(FSV·WVE) 자막 (2026-12-10, docs §13) — 자료 묶음 + 훅 조각. build_poc.py 가 부름.
  재생기(정적 확인): 0x800672D0(a0 = 0x8008CAE0 = CdlFILE{MSF BCD 3 B, 크기, 이름 'SF01.FSV;1'}, 스택 인자 5개) — 부르는 곳 0x80067A88·0x80068018.
     루프 안 0x800676E4 jal 0x8006567C = 화면 넘기기(ctx = *(gp+0x414): +0x11C 프레임 준비, +0x118 디코드한 프레임 수, +0x114 버퍼,
     그리기 환경 ctx+0x34+0x5C×버퍼(+4 폭, +6 높이) = 지금 막 디코드한 버퍼). 초당 15장(FSV 320×224 · WVE 224×160).
  자료: /DATA/FORTRESS.SYM(디버그 심볼, 안 읽힘) = u32 개수 + 항목(u32 열쇠 = MSF 3 B, u16 위치, u16 크기) + 덩이(u8 그림 폭/2, u8 그림 높이/2, 그 뒤 xasub 와 같은 쪽 꼴: u8 쪽 수, 쪽마다 u16 시작·끝 프레임, u8 줄 수, 줄).
  훅: kmvopen(재생기 부르는 두 곳) = FORTRESS.SYM 통째 읽기 → 그 영상 덩이만 할당·복사·큰 덩이 풀기 → 스택 인자 5개 옮겨 원래 재생기 → 덩이 풀기
      kmvframe(0x800676E4) = 덩이·프레임 준비·한글 그림 올림 표시(kinst 가 +0x16 에 1)면 SUBV(가운데 = 그리기 환경 폭/2, 띠 폭 = 그림 폭−16, 마지막 줄 y = 그림 높이−13 — 12-10 실기: 환경 높이 240 기준이면 그림 밖 y224~ 에 찌꺼기 남음, 끝 = kmvdone) 잡고 kspage(쪽 찾기·그리기)
      kmvdone = 그린 패킷(시작 ~ 지금)만 끝 표시 붙여 DrawOTag(0x80074078) + DrawSync → 패킷 포인터·개수·끝 표시 되돌림 → SUBV 기본값 → j 0x8006567C"""
import os, sys, re, struct
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
SUBFILE = 'FORTRESS.SYM'
MVDIR = 0x801FD000                   # 12-12 목차 임시 자리(힙 밖, 받은 스테이트 18장 모두 0x801FD000~+0x600 빔, 스택 흔적은 0x801FF5F0~)
MAPYB = 222                          # 지도 화면 자막 마지막 줄 y — 12-12 세션 2: 그리기 영역을 되돌리므로 게임 중과 같음(안내 글씨 203~220 아래). 조각은 이 값을 따로 안 씀
KDIRMAX = 322                        # kgrab 목차 항목 상한(무전 320) → 0x801FD000 ~ +0xA0C(12-12 받은 스테이트 15장 0x801FD500~0x801FE000 모두 빔)
MVV = 0x8006E440                     # 죽은 함수(48 B): +0 덩이, +4 임시 포인터, +8 임시 크기·원본 위치, +0xC SUBEND, +0x10/12/14 SUBCX·BW·YB, +0x18 이름
JAL_OPEN = [0x80067A88, 0x80068018]
JAL_FLIP = 0x800676E4
JAL_DEPTH = 0x8006734C        # 재생 함수 안 jal 0x80065710(24비트: gp+0x418=1, +0x41C=3) → 0x80065728(16비트: 2, 2). 화면 isrgb24 = (0x418 == 1)
FPS = 15
PAGE_MAX = 70                  # 한 쪽 글자(공백 뺀) 상한 — 패킷 = 글자×2 + 띠, 한도 0x80086F68 = 200


def build_blob(codec, width, punct_sp, disc_files):
    """→ (자료, 영상 수, 구간 수). disc_files = {이름: (LBA, 크기)}"""
    import xasub, glob
    ko = {}
    for p in sorted(glob.glob(os.path.join(ROOT, 'work', 'tr', 'ko_mv_*.tsv'))):
        for l in open(p, encoding='utf-8').read().splitlines():
            k, _, v = l.partition('\t')
            if v.strip(): ko[k] = punct_sp(v)
    rows = {}
    for k, v in ko.items():
        m = re.match(r'(\w+)@([\d.]+)-([\d.]+)$', k)
        rows.setdefault(m.group(1), []).append((float(m.group(2)), float(m.group(3)), v))
    dirs = []; body = bytearray()
    for nm, segs in sorted(rows.items()):
        fn = [f for f in disc_files if f.split('.')[0] == nm][0]
        lba = disc_files[fn][0] + 150
        bcd = lambda v: (v // 10) << 4 | v % 10
        key = bcd(lba // 4500) | bcd((lba // 75) % 60) << 8 | bcd(lba % 75) << 16
        w, h = (224, 160) if fn.endswith('.WVE') else (320, 224)     # MDEC 머리(+8 폭, +0xA 높이) 대조: WVE 00e0·00a0, FSV 0140·00e0
        maxw = w - 24
        segs.sort(); P = []
        for a, b, v in segs:
            L = []; cur = ''
            for wd in v.split(' '):
                t = (cur + ' ' + wd) if cur else wd
                if width(t) <= maxw or not cur: cur = t
                else: L.append(cur); cur = wd
            if cur: L.append(cur)
            groups = []                              # 12-12 실기(SF02 «재생 오류», work/states/u1212c): 쪽 글자 ×2(그림자+글자) 패킷이 한도 200(게임이 이미 ~11 씀)을
            for l in L:                              # 넘으면 kcount 가 게임 화면 마무리(0x80040C0C)를 불러 영상 중 패킷이 엉킴 → 쪽마다 3줄·글자 PAGE_MAX 이하
                n = len(l.replace(' ', ''))
                if groups and len(groups[-1]) < 3 and sum(len(x.replace(' ', '')) for x in groups[-1]) + n <= PAGE_MAX: groups[-1].append(l)
                else: groups.append([l])
            assert all(sum(len(x.replace(' ', '')) for x in g) <= PAGE_MAX for g in groups), (nm, a, v)
            tot = sum(len(' '.join(g)) for g in groups); t0 = a
            for g in groups:
                d = (b - a) * len(' '.join(g)) / tot; P.append((t0, t0 + d, g)); t0 += d
        c = bytearray([w // 2, h // 2, len(P)])
        for a, b, L in P:
            c += struct.pack('<HHB', int(a * FPS), int(b * FPS) + 8, len(L))
            for l in L: c += codec.encode(l) + b'\0'
        dirs.append((key, len(body), len(c))); body += c; body += b'\0' * (-len(body) % 4)
    head = struct.pack('<I', len(dirs)); base = 4 + 8 * len(dirs)
    for k, o, n in dirs: head += struct.pack('<IHH', k, base + o, n)
    blob = head + bytes(body); assert len(blob) < 0x10000
    assert len(dirs) < KDIRMAX, ('동영상 목차 상한(MVDIRMAX) 넘음 — 넘으면 모든 영상 자막이 안 나옴', len(dirs), KDIRMAX)
    return blob, len(dirs), len(ko)


def hilo(a):
    hi = (a + 0x8000) >> 16; lo = a - (hi << 16)
    return hex(hi), str(lo)


def asm_params():
    p = {}
    p['MV_HI'] = hilo(MVV)[0]
    for nm, o in (('MVCH', 0), ('MVTMP', 4), ('MVSRC', 8), ('SUBEND', 0xC), ('SUBCX', 0x10), ('SUBBW', 0x12), ('SUBYB', 0x14), ('KFLAG', 0x16), ('MVNAME', 0x18)):
        p[nm + '_LO'] = hilo(MVV + o)[1]
    p['SUBV_HI'] = p['MV_HI']; p['MVNAME_HI'] = p['MV_HI']
    for k, v in NEED.items(): p[k + '_HI'], p[k + '_LO'] = hex(v >> 16), hex(v & 0xFFFF)
    import xasub
    p['MSLOT_HI'], p['MSLOT_LO'] = hilo(xasub.MSLOT)
    p['MVDIR_HI'], p['MVDIR_LO'] = hilo(MVDIR); p['MVDIRMAX'] = hex(KDIRMAX)   # 12-12 밤: 자막 영상 161개 > 160(0x500) 이면 모든 영상 자막 건너뜀 → kgrab 과 같은 상한(0x801FD000~+0xA0C, 스테이트 15장 빔)
    p['KDIR_HI'], p['KDIR_LO'] = hilo(MVDIR); p['KDIRMAX'] = hex(KDIRMAX); p['MAPYB'] = MAPYB
    return p


def init_bytes(ksfend):
    b = bytearray(48)
    struct.pack_into('<I', b, 0xC, ksfend); struct.pack_into('<hhh', b, 0x10, 160, 304, 222)
    b[0x18:0x18 + len(SUBFILE) + 1] = SUBFILE.encode() + b'\0'
    return bytes(b)


NEED = {'XNEED': 0x6200, 'ANEED': 0x3E00, 'MNEED': 0x6000}   # DMZ.SYM·DELTA.SYM·FORTRESS.SYM + 1 KB 이하여야 함(build_poc 단언)  · 12-10 밤 ANEED 0x3C00→0x3E00(DELTA.SYM 14,676 B)
PIECES = {}
# --- 열기(재생기 감싸기). 프레임 0x50: 0x10~0x20 = 부를 때 스택 인자, 0x24 = 반환값, 0x28 = 덩이 크기, 0x2c = ra, 0x30~0x37 = CdlFILE 0x8008CAE0 위치·크기 8 B 저장본(재생기가 쓰는 것),
#     부른 쪽 0x50~0x5c = a0~a3 집, 0x60~0x70 = 원래 스택 인자 5개. ★우리 파일 열기가 0x8008CAE0 을 덮을 수 있어 저장했다가 원래 재생기 직전에 되돌림
PIECES['kmvopen'] = r'''
  addiu $sp, $sp, -0x50
  sw    $ra, 0x2c($sp)
  sw    $a0, 0x50($sp)
  sw    $a1, 0x54($sp)
  sw    $a2, 0x58($sp)
  sw    $a3, 0x5c($sp)
  lui   $t0, 0x8009
  lw    $t1, -0x3520($t0)
  lw    $t2, -0x351c($t0)
  sw    $t1, 0x30($sp)
  j     {kmvld}
  sw    $t2, 0x34($sp)
'''
# 12-12 하스피 «동영상 자막이 없어서»(작전 정보 화면 WVE, 스테이트 u1212): 힙 빈 블록 2,940 B < 통째 읽기 24 KB → kmemok 이 건너뜀.
#   → 힙을 안 씀: 열기(0x80048ED4 / 음수 모드면 0x80048CEC) → 목차(u32 개수 + 8 B×개수)만 힙 밖 고정 자리 MVDIR(0x801FD000, ≤0x500)에
#     읽기(0x800493F8) → 그 영상 항목 위치로 lseek(0x80049100, 기준 0) → 덩이만 MSLOT 에 읽기 → 닫기(0x80048BB0).
#     게임 통째 읽기 함수(0x8004A0A8)처럼 앞뒤로 0x8005B43C(2)/(되돌림). 프레임 0x38 모드·0x3c 파일 번호·0x40 덩이 위치·0x44 덩이 크기.
PIECES['kmvld'] = r'''
  jal   0x8005b43c
  addiu $a0, $zero, 2
  sw    $v0, 0x38($sp)
  lui   $a0, {MVNAME_HI}
  addiu $a0, $a0, {MVNAME_LO}
  lui   $a1, 0x8008
  lw    $a1, 0x6738($a1)
  jal   0x80048ed4
  nop
  j     {kmv2}
  sw    $v0, 0x3c($sp)
'''
PIECES['kmv2'] = r'''
  lw    $a0, 0x3c($sp)
  nop
  bltz  $a0, m2_done
  lui   $a1, {MVDIR_HI}
  addiu $a1, $a1, {MVDIR_LO}
  addiu $a2, $zero, 4
  jal   0x800493f8
  move  $a3, $zero
  lui   $t9, {MVDIR_HI}
  lw    $t0, {MVDIR_LO}($t9)
  nop
  beqz  $t0, m2_close
  sltiu $t1, $t0, {MVDIRMAX}
  beqz  $t1, m2_close
  lw    $a0, 0x3c($sp)
  addiu $a1, $t9, {MVDIR_LO}
  addiu $a1, $a1, 4
  sll   $a2, $t0, 3
  jal   0x800493f8
  move  $a3, $zero
  j     {kmv3}
  nop
m2_close:
  j     {kmvclose}
  nop
m2_done:
  j     {kmvdone2}
  nop
'''
PIECES['kmv3'] = r'''
  lui   $t9, {MVDIR_HI}
  addiu $t9, $t9, {MVDIR_LO}
  lw    $t0, 0($t9)
  lw    $t7, 0x30($sp)
  addiu $t1, $t9, 4
  sll   $t7, $t7, 8
  srl   $t7, $t7, 8
m3_lp:
  beqz  $t0, m3_close
  nop
  lw    $t2, 0($t1)
  addiu $t0, $t0, -1
  bne   $t2, $t7, m3_lp
  addiu $t1, $t1, 8
  j     {kmvsk}
  nop
m3_close:
  j     {kmvclose}
  nop
'''
PIECES['kmvsk'] = r'''
  lhu   $t3, -4($t1)
  lhu   $t4, -2($t1)
  sw    $t3, 0x40($sp)
  beqz  $t4, ms_close
  sltiu $t5, $t4, 0x401
  beqz  $t5, ms_close
  sw    $t4, 0x44($sp)
  lw    $a0, 0x3c($sp)
  move  $a1, $t3
  jal   0x80049100
  move  $a2, $zero
  j     {kmvrd}
  nop
ms_close:
  j     {kmvclose}
  nop
'''
PIECES['kmvrd'] = r'''
  lw    $a0, 0x3c($sp)
  lui   $a1, {MSLOT_HI}
  addiu $a1, $a1, {MSLOT_LO}
  lw    $a2, 0x44($sp)
  jal   0x800493f8
  move  $a3, $zero
  lw    $t0, 0x44($sp)
  nop
  bne   $v0, $t0, mr_close
  lui   $t9, {MV_HI}
  lui   $t1, {MSLOT_HI}
  addiu $t1, $t1, {MSLOT_LO}
  sw    $t1, {MVCH_LO}($t9)
mr_close:
  j     {kmvclose}
  nop
'''
PIECES['kmvclose'] = r'''
  lw    $a0, 0x3c($sp)
  nop
  jal   0x80048bb0
  nop
  j     {kmvdone2}
  nop
'''
PIECES['kmvdone2'] = r'''
  lw    $a0, 0x38($sp)
  nop
  jal   0x8005b43c
  nop
  j     {kmvcall}
  nop
'''
# 12-12 공용 «힙 없이 읽기» kgrab(a0 파일 이름, a1 열쇠, a2 칸, a3 최대 크기) → v0 = 읽은 크기(0 = 없음·실패).
#   파일 = u32 개수 + (u32 열쇠, u16 위치, u16 크기)×개수. 0x8005B43C(2) → 열기 0x80048ED4 → 목차를 KDIR(0x801FD000, ≤KDIRMAX 항목)에 읽기
#   → 열쇠 찾기 → lseek 0x80049100 → 덩이를 칸에 읽기 → 닫기 0x80048BB0 → 0x8005B43C(되돌림). 무전(XA)·짧은 무전(AF)·지도 소리(WLD)가 씀.
#   프레임 0x38: 0x10 크기, 0x14 결과, 0x18 이름, 0x1c 모드, s0 열쇠, s1 칸, s2 최대, s3 파일 번호, 0x34 ra. ★jal 지연 슬롯에 로드 안 둠(R3000).
PIECES['kgrab'] = r'''
  addiu $sp, $sp, -0x38
  sw    $ra, 0x34($sp)
  sw    $s0, 0x20($sp)
  sw    $s1, 0x24($sp)
  sw    $s2, 0x28($sp)
  sw    $s3, 0x2c($sp)
  move  $s0, $a1
  move  $s1, $a2
  move  $s2, $a3
  sw    $a0, 0x18($sp)
  sw    $zero, 0x14($sp)
  jal   0x8005b43c
  addiu $a0, $zero, 2
  j     {kg2}
  sw    $v0, 0x1c($sp)
'''
PIECES['kg2'] = r'''
  lw    $a0, 0x18($sp)
  lui   $a1, 0x8008
  lw    $a1, 0x6738($a1)
  nop
  jal   0x80048ed4
  nop
  bltz  $v0, g2_mode
  move  $s3, $v0
  move  $a0, $s3
  lui   $a1, {KDIR_HI}
  addiu $a1, $a1, {KDIR_LO}
  addiu $a2, $zero, 4
  jal   0x800493f8
  move  $a3, $zero
  j     {kg3}
  nop
g2_mode:
  j     {kg5}
  nop
'''
PIECES['kg3'] = r'''
  lui   $t9, {KDIR_HI}
  lw    $t0, {KDIR_LO}($t9)
  nop
  beqz  $t0, g3_close
  sltiu $t1, $t0, {KDIRMAX}
  beqz  $t1, g3_close
  move  $a0, $s3
  addiu $a1, $t9, {KDIR_LO}
  addiu $a1, $a1, 4
  sll   $a2, $t0, 3
  jal   0x800493f8
  move  $a3, $zero
  j     {kg3b}
  nop
g3_close:
  j     {kgclose}
  nop
'''
PIECES['kg3b'] = r'''
  lui   $t9, {KDIR_HI}
  addiu $t9, $t9, {KDIR_LO}
  lw    $t0, 0($t9)
  addiu $t1, $t9, 4
g3_lp:
  beqz  $t0, g3b_close
  nop
  lw    $t2, 0($t1)
  addiu $t0, $t0, -1
  bne   $t2, $s0, g3_lp
  addiu $t1, $t1, 8
  j     {kg4}
  nop
g3b_close:
  j     {kgclose}
  nop
'''
PIECES['kg4'] = r'''
  lhu   $t3, -4($t1)
  lhu   $t4, -2($t1)
  nop
  beqz  $t4, g4_close
  sltu  $t5, $s2, $t4
  bnez  $t5, g4_close
  sw    $t4, 0x10($sp)
  move  $a0, $s3
  move  $a1, $t3
  jal   0x80049100
  move  $a2, $zero
  j     {kg4b}
  nop
g4_close:
  j     {kgclose}
  nop
'''
PIECES['kg4b'] = r'''
  lw    $a2, 0x10($sp)
  move  $a0, $s3
  move  $a1, $s1
  jal   0x800493f8
  move  $a3, $zero
  lw    $t0, 0x10($sp)
  nop
  bne   $v0, $t0, g4b_close
  nop
  sw    $t0, 0x14($sp)
g4b_close:
  j     {kgclose}
  nop
'''
PIECES['kgclose'] = r'''
  jal   0x80048bb0
  move  $a0, $s3
  j     {kg5}
  nop
'''
PIECES['kg5'] = r'''
  lw    $a0, 0x1c($sp)
  nop
  jal   0x8005b43c
  nop
  lw    $v0, 0x14($sp)
  lw    $ra, 0x34($sp)
  lw    $s0, 0x20($sp)
  lw    $s1, 0x24($sp)
  lw    $s2, 0x28($sp)
  lw    $s3, 0x2c($sp)
  jr    $ra
  addiu $sp, $sp, 0x38
'''
PIECES['kmvcall'] = r'''
  lw    $t1, 0x30($sp)
  lw    $t2, 0x34($sp)
  lui   $t0, 0x8009
  sw    $t1, -0x3520($t0)
  j     {kmvcall2}
  sw    $t2, -0x351c($t0)
'''
PIECES['kmvcall2'] = r'''
  lw    $t0, 0x60($sp)
  lw    $t1, 0x64($sp)
  lw    $t2, 0x68($sp)
  lw    $t3, 0x6c($sp)
  lw    $t4, 0x70($sp)
  sw    $t0, 0x10($sp)
  sw    $t1, 0x14($sp)
  sw    $t2, 0x18($sp)
  sw    $t3, 0x1c($sp)
  sw    $t4, 0x20($sp)
  lw    $a0, 0x50($sp)
  lw    $a1, 0x54($sp)
  lw    $a2, 0x58($sp)
  jal   0x800672d0
  lw    $a3, 0x5c($sp)
  j     {kmvend}
  sw    $v0, 0x24($sp)
'''
PIECES['kmvend'] = r'''
  lui   $t9, {MV_HI}
  lw    $a0, {MVCH_LO}($t9)
  nop
  beqz  $a0, me_r
  sw    $zero, {MVCH_LO}($t9)
me_r:
  lw    $ra, 0x2c($sp)
  lw    $v0, 0x24($sp)
  jr    $ra
  addiu $sp, $sp, 0x50
'''
# --- 화면 넘기기 앞. 프레임 0x40 = ksframe 과 같은 꼴(ra 0x3c, s0~s4 0x20~0x30) + 0x10 시작 패킷·0x14 개수·0x18 끝 낱말·0x1c 끝 패킷
PIECES['kmvframe'] = r'''
  lui   $t9, {MV_HI}
  lw    $t8, {MVCH_LO}($t9)
  lw    $t0, 0x414($gp)
  beqz  $t8, mv_go
  nop
  beqz  $t0, mv_go
  nop
  lw    $t1, 0x11c($t0)
  lh    $t2, {KFLAG_LO}($t9)
  beqz  $t1, mv_go
  nop
  bnez  $t2, mv_in
  nop
mv_go:
  j     0x8006567c
  nop
mv_in:
  j     {kmvf2}
  nop
'''
PIECES['kmvf2'] = r'''
  addiu $sp, $sp, -0x40
  sw    $ra, 0x3c($sp)
  sw    $s0, 0x20($sp)
  sw    $s1, 0x24($sp)
  sw    $s2, 0x28($sp)
  sw    $s3, 0x2c($sp)
  sw    $s4, 0x30($sp)
  lui   $t1, 0x8008
  lw    $t2, 0x6f1c($t1)
  lw    $t3, 0x70b8($t1)
  sw    $t2, 0x10($sp)
  sw    $t3, 0x14($sp)
  lw    $s1, 0x118($t0)
  lw    $t2, 0x114($t0)
  j     {kmvf3}
  nop
'''
PIECES['kmvf3'] = r'''
  subu  $t3, $zero, $t2
  andi  $t3, $t3, 92
  addu  $t3, $t3, $t0
  lh    $t4, 0x38($t3)
  lbu   $t5, 1($t8)
  lbu   $t7, 0($t8)
  srl   $t6, $t4, 1
  sh    $t6, {SUBCX_LO}($t9)
  sll   $t7, $t7, 1
  addiu $t7, $t7, -16
  sh    $t7, {SUBBW_LO}($t9)
  sll   $t5, $t5, 1
  addiu $t5, $t5, -13
  j     {kmvf4}
  sh    $t5, {SUBYB_LO}($t9)
'''
PIECES['kmvf4'] = r'''
  lui   $t1, {kmvdone_HI}
  addiu $t1, $t1, {kmvdone_LO}
  sw    $t1, {SUBEND_LO}($t9)
  lbu   $s2, 2($t8)
  j     {kspage}
  addiu $s0, $t8, 3
'''
# 12-12 오프닝(work/states/u1212d/opening.sav, CB00 부팅 때): 한글 띠·KFLAG 는 있으나 그때 글꼴 객체 CLUT = 0 → 글자 SPRT 가 VRAM (0,0)
#   영상 화소를 색표로 써서 안 보임(띠만 보임). → 내보내기 전 이번에 그린 패킷 중 SPRT(0x64~0x67) CLUT 가 0 인 것만 HUD 색표(1008,100) = 0x193F 로
PIECES['kmvdone'] = r'''
  lui   $t9, 0x8008
  lw    $t0, 0x10($sp)
  lw    $t1, 0x6f1c($t9)
  j     {kmvclp}
  lui   $t6, 0x193f
'''
PIECES['kmvclp'] = r'''
  beq   $t0, $t1, cl_end
  nop
  lbu   $t2, 3($t0)
  j     {kmvcw}
  addiu $t3, $t0, 4
cl_end:
  j     {kmvdn}
  nop
'''
PIECES['kmvcw'] = r'''
c_w:
  beqz  $t2, c_nx
  nop
  lbu   $t4, 3($t3)
  addiu $t2, $t2, -1
  andi  $t5, $t4, 0xfc
  xori  $t5, $t5, 0x64
  bnez  $t5, c_wn
  nop
  lw    $t5, 8($t3)
  nop
  srl   $t7, $t5, 16
  bnez  $t7, c_sk
  or    $t5, $t5, $t6
  sw    $t5, 8($t3)
c_sk:
  addiu $t3, $t3, 12
  addiu $t2, $t2, -3
c_wn:
  b     c_w
  addiu $t3, $t3, 4
c_nx:
  j     {kmvclp}
  addiu $t0, $t0, 0x34
'''
PIECES['kmvdn'] = r'''
  lui   $t9, 0x8008
  lw    $a0, 0x10($sp)
  lw    $t1, 0x6f1c($t9)
  nop
  beq   $a0, $t1, md_nf
  addiu $t2, $t1, -0x34
  lw    $t3, 0($t2)
  lui   $at, 0xff
  ori   $at, $at, 0xffff
  or    $t4, $t3, $at
  sw    $t4, 0($t2)
  sw    $t3, 0x18($sp)
  j     {kmvd2}
  sw    $t2, 0x1c($sp)
md_nf:
  j     {kmvd3}
  nop
'''
PIECES['kmvd2'] = r'''
  jal   0x80074078
  nop
  jal   0x80073a78
  move  $a0, $zero
  lw    $t2, 0x1c($sp)
  lw    $t3, 0x18($sp)
  lw    $a0, 0x10($sp)
  lw    $t5, 0x14($sp)
  lui   $t9, 0x8008
  sw    $t3, 0($t2)
  sw    $a0, 0x6f1c($t9)
  j     {kmvd3}
  sw    $t5, 0x70b8($t9)
'''
PIECES['kmvd3'] = r'''
  lui   $t9, {MV_HI}
  addiu $t0, $zero, 160
  sh    $t0, {SUBCX_LO}($t9)
  addiu $t0, $zero, 304
  sh    $t0, {SUBBW_LO}($t9)
  addiu $t0, $zero, 222
  sh    $t0, {SUBYB_LO}($t9)
  j     {kmvd4}
  nop
'''
PIECES['kmvd4'] = r'''
  lui   $t1, {ksfend_HI}
  addiu $t1, $t1, {ksfend_LO}
  sw    $t1, {SUBEND_LO}($t9)
  lw    $ra, 0x3c($sp)
  lw    $s0, 0x20($sp)
  lw    $s1, 0x24($sp)
  lw    $s2, 0x28($sp)
  lw    $s3, 0x2c($sp)
  lw    $s4, 0x30($sp)
  j     0x8006567c
  addiu $sp, $sp, 0x40
'''
# 12-12 세션 2(u1212m): 지도 그리기가 안내 글씨 줄용 그리기 영역 E3/E4 (72,203)~(301,220) 을 체인 가운데 넣고 안 되돌림 → 뒤에 붙는 자막 전부 잘림.
#   지도 그리기 뒤 DR_AREA 패킷(E3 0,base · E4 319,base+239, base = 256 × *(0x80087130) 버퍼 번호)으로 화면 전체를 되돌린 뒤 자막
PIECES['kmarea'] = r'''
  lui   $t9, 0x8008
  lw    $v0, 0x6f1c($t9)
  lw    $t1, 0x7130($t9)
  addiu $v1, $v0, 0x34
  sw    $v1, 0x6f1c($t9)
  addiu $at, $zero, 2
  sb    $at, 3($v0)
  sll   $t1, $t1, 18
  lui   $at, 0xe300
  or    $t2, $t1, $at
  sw    $t2, 4($v0)
  lui   $at, 0xe403
  ori   $at, $at, 0xbd3f
  or    $t2, $t1, $at
  j     {kcount}
  sw    $t2, 8($v0)
'''
# 12-12 지도 화면 자막(u1212l: 글자 y 224 = 지도 화면 그리기 영역 밖에서 잘림 → 마지막 줄 y MAPYB 로, 아래 안내 글씨 위): 지도 그리기 뒤 ksframe(무전·짧은 무전 자막)을 «끝 주소 = jr ra»로 불러 돌아옴, 끝 주소 되돌림
PIECES['kmapf'] = r'''
  addiu $sp, $sp, -0x18
  sw    $ra, 0x14($sp)
  jal   0x80061820
  nop
  jal   {kmarea}
  nop
  lui   $t9, {AFCH_HI}
  lui   $t0, 0x8006
  ori   $t0, $t0, 0x5734
  jal   {ksframe}
  sw    $t0, {AFTMP_LO}($t9)
  lw    $ra, 0x14($sp)
  lui   $t9, {AFCH_HI}
  lui   $t0, 0x8005
  ori   $t0, $t0, 0x4eb4
  sw    $t0, {AFTMP_LO}($t9)
  jr    $ra
  addiu $sp, $sp, 0x18
'''
# 남은 죽은 함수 자리(스테이트 4장 RAM 참조 0) — 빌더가 크기 맞춰 차례로 넣음
CAVES = [(0x8004BB28, 0x8004BB78), (0x8001A1E8, 0x8001A228), (0x80037E3C, 0x80037E7C), (0x80074854, 0x80074890), (0x80074824, 0x80074854),
         (0x800767C8, 0x80076914),      # 죽은 함수 여섯 이어짐 332 B
         (0x80073154, 0x800731D4),      # 넷 이어짐 128 B
         (0x80072EC4, 0x80072EFC), (0x80072F74, 0x80072FB0), (0x8005C434, 0x8005C460), (0x800692FC, 0x80069324),
         (0x8004B2EC, 0x8004B34C)]     # 12-12 오프닝 CLUT 고침 조각용 — 정리 함수(실행 파일·OVL·BIN 참조 0, 스테이트 12장 RAM 참조 0)
# + 빌더가 고정 자리 꼬리를 더함. 전부 deadcode(실행 파일·덧붙이·작전 BIN 참조 0) + 스테이트 5장 RAM 참조 0(12-10)
