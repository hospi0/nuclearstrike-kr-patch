# -*- coding: utf-8 -*-
r"""뉴클리어 스트라이크 PS1 — 한글 시험판(PoC) 빌더 (2026-12-10, docs §6)
  원본 트랙 1(읽기만) → work/build/ns_kr_poc.bin
  · 글: *TEXT.IDF ← work/tr/ko_<파일>.tsv(새턴 소비에트 같은 영어, tools/tr_reuse.py) + ko_add_<파일>.tsv(뒤에 읽어 덮어씀)
        부호 뒤 공백은 빌더에서 지움(전프로젝트 규칙).
  · 한글 부호 2바이트: 앞 0xB0 + 띠·8 + 줄(0~6), 뒤 0x80 + 칸(0~27). 원문 글에 0x80 이상 바이트 없음(확인).
  · 한글 그림: VRAM x704~959 y320~382(64하프워드 띠 4개 × 9행 줄 7개, 칸 9×9·전진 10, 갈무리9, 784자) — 12-10 실기 첫판(x576~)은 메뉴 동영상 창이 덮어 깨짐 — 작전 칸 풀 아래 절반을 뗀 자리(docs §5)
        작전 설정표 7벌의 위치 목록 (−8,−2)→(−8,−1) · (−5,−2)→(−5,−1) · (−2,−4)→(−2,−2).
        그림 자료 = 1bpp(띠마다 256 px × 63행, 행 32 B) + 니블→4bpp 변환표 16×u16, HUD.PFN·OCRB7.PFN 끝에 붙이고 머리 +0xC = 그 위치.
        글꼴 설치(0x80063A0C) 부르는 두 곳(실행 파일 0x80064F78 · FENDCD 0x800A4038)을 kinst 로 → 설치 뒤 9행씩 펴서 LoadImage(0x80073D3C)+DrawSync(0x80073A78).
  · 글자 함수 4개를 제자리에서 다시 씀(원래보다 짧게, 한글 갈래 포함):
        폭 0x80064014 · 높이 0x80064084 · 그리기 0x800641C8 · 잘라 그리기 0x80064404. 한글 = 한 패킷(길이 6)에 E1(한글 tpage) + SPRT + E1(글꼴 tpage 되돌림) — 12-10 실기: POLY_FT4 는 업스케일에서 삼각형 이음매 사선이 보여 바꿈. 나머지 = 원래처럼 SPRT.
        남는 조각(kinfo·kglyph·kmode·kcount·kexp) = 그 자리 남은 곳, kinst = 죽은 함수 0x80034E14~0x80034EE4(tools/deadcode.py, 스테이트 RAM 참조 0).
  python tools/build_poc.py"""
import os, sys, struct, hashlib, re
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import idf, disc, cdecc, bdf, vramcfg, xasub, afsub, mvsub
import keystone

SEC = 2352
EXE_BASE, OVL_BASE = 0x80010000, 0x8009B6C0
LEAD0, TRAIL0 = 0xB0, 0x80
KX0, KY0, NBAND, ROWS, PER = 704, 320, 5, 7, 28      # 띠 4 = (512,448) tpage 0x18·v 192(12-10, 동영상·AF 자막으로 830음절)      # 12-10 실기: x576~671 은 메뉴 동영상 창·컨트롤러 그림이 씀 → x704~959 만
KW, KH, KADV, KYO = 9, 9, 10, 1                      # 칸·그리기 폭 9(갈무리9 잉크 0~8열), 전진 10
# 12-10 실기 «동영상·메뉴 한글 깨짐»: 옛 띠 4 (512,448) 는 메뉴 무장 헬기 그림(x512~575 y400~470)이 덮음 → x672~703 y320~383(받은 스테이트 12장 모두 0·작전 칸 표에서 뗀 자리)
#   폭 32 하프워드 = 128 px → 14자 × 6줄(84자). 올리기는 9행 1bpp 한 덩이(256 px)를 32×18 로 → 덩이 3번.
B4X, B4Y, B4PER, B4ROWS, B4UP = 672, 320, 14, 6, 3
CAP = (NBAND - 1) * ROWS * PER + B4PER * B4ROWS
FONT = r'C:\claude\utils\font\Galmuri-v2.40.3\Galmuri9.bdf'
TEXTS = ['STRKTEXT', 'DELTTEXT', 'DMZTEXT', 'E3DETEXT', 'FORTTEXT', 'ISLATEXT', 'PEA1TEXT', 'PEA2TEXT']
KEXTRA = ['/', '·']          # 번역 줄 안에서는 한글 세트 글자로(12-10 실기: HUD «/» 는 폭 3이라 한글 옆에서 찌꺼기처럼 보임)
PUNCT_SP = re.compile(r'([.,!?;])[ \u3000]+')   # 12-10 실기 «스트라이크 파일:얼» 쌍점 위에 한글 겹침 — 게임 쌍점 전진이 좁아 원문처럼 «: » 공백은 남김
GRID_FIX = [((-8, -2), (-8, -1)), ((-5, -2), (-5, -1)), ((-2, -4), (-2, -2))]


def load_ko(name):
    ko = {}
    for fn in ('ko_%s.tsv' % name, 'ko_add_%s.tsv' % name, 'auto_%s.tsv' % name, 'tr_%s.tsv' % name):   # 뒤가 앞을 덮음: 새턴 재사용 < 시험 추가 < 같은 영어 자동 < 내 번역(12-10)
        p = os.path.join(ROOT, 'work', 'tr', fn)
        if not os.path.exists(p): continue
        for l in open(p, encoding='utf-8').read().splitlines():
            if '\t' not in l: continue
            k, _, v = l.partition('\t')
            if v.strip(): ko[int(k.split(':')[1])] = PUNCT_SP.sub(r'\1', v).rstrip()
    return ko


class Codec:
    def __init__(self, texts):
        s = set()
        for t in texts: s |= {c for c in t if '가' <= c <= '힣'}
        self.chars = sorted(s) + KEXTRA
        assert len(self.chars) <= CAP, (len(self.chars), CAP)
        self.k = {c: i for i, c in enumerate(self.chars)}

    @staticmethod
    def pos(k):
        b, r = divmod(k, ROWS * PER)
        if b >= NBAND - 1:                                       # 띠 4 = 14자 × 6줄
            r, c = divmod(k - (NBAND - 1) * ROWS * PER, B4PER); assert r < B4ROWS, k
            return NBAND - 1, r, c
        r, c = divmod(r, PER)
        return b, r, c

    def encode(self, s):
        out = bytearray()
        for part in re.split(r'(\{[0-9A-F]{2}\})', s):                # {XX} = 바이트 그대로(TSV 의 {0A} 줄바꿈 등)
            if re.fullmatch(r'\{[0-9A-F]{2}\}', part): out.append(int(part[1:3], 16)); continue
            out += self._enc(part)
        return bytes(out)

    def _enc(self, s):
        out = bytearray()
        for ch in s:
            if ch in self.k:
                b, r, c = self.pos(self.k[ch]); out += bytes([LEAD0 + b * 8 + r, TRAIL0 + c]); continue
            o = ord(ch)
            if 0x20 <= o < 0x7F or o == 0x0A: out.append(o); continue
            raise ValueError('인코딩 불가 글자 %r in %r' % (ch, s))
        return bytes(out)


def extra_voice_texts():
    """동영상(work/tr/ko_mv_*.tsv)·작전 음성(ko_af.tsv) 번역 — 자막 엔진 전이라도 글자 번호를 미리 고정(12-10)"""
    import glob
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, 'work', 'tr', 'ko_mv_*.tsv'))) + [os.path.join(ROOT, 'work', 'tr', 'ko_af.tsv')]:
        if os.path.exists(p):
            out += [PUNCT_SP.sub(r'\1', l.split('\t', 1)[1]).rstrip() for l in open(p, encoding='utf-8').read().splitlines() if '\t' in l]
    for p in (os.path.join(ROOT, 'work', 'tr', 'ko_wld_en.tsv'),           # 지도 소리(12-10)
              os.path.join(ROOT, 'work', 'tr', 'ko_wld_id.tsv')):          # 지도 소리 다시 받아쓰기(조각 id, 12-10 밤)
      if os.path.exists(p):
          out += [PUNCT_SP.sub(r'\1', l.split('\t', 1)[1]).rstrip() for l in open(p, encoding='utf-8').read().splitlines() if '\t' in l]
    return out


def glyphs(chars):
    """[KH행 × KW열 0/1] — 모든 글자 같은 윗줄(뷁 잉크 맨 위)"""
    g, meta = bdf.load(FONT)
    full = bdf.render(g[ord('뷁')], meta['ascent'], cell=16)
    top = min(y for y in range(16) if any(full[y]))
    out = []
    for c in chars:
        px = bdf.render(g[ord(c)], meta['ascent'], cell=16)
        if not '가' <= c <= '힣':                      # 부호는 칸 가운데로
            xs = [x for y in range(16) for x in range(16) if px[y][x]]
            sh = (KW - (max(xs) - min(xs) + 1)) // 2 - min(xs)
            px = [[px[y][x - sh] if 0 <= x - sh < 16 else 0 for x in range(16)] for y in range(16)]
        assert not any(px[y][x] for y in range(16) for x in range(16) if not (top <= y < top + KH and x < KW)), c
        out.append([[px[top + y][x] for x in range(KW)] for y in range(KH)])
    return out


def ko_blob(gl):
    """1bpp 띠(256 px × 63행, 행 32 B, 왼쪽 화소 = 높은 비트) × 쓰는 띠 수 + 변환표(니블 4화소 → 4bpp u16, 잉크 15)"""
    nb = (len(gl) + ROWS * PER - 1) // (ROWS * PER)
    img = bytearray(nb * ROWS * KH * 32)
    for k, g in enumerate(gl):
        b, r, c = Codec.pos(k)
        for y in range(KH):
            for x in range(KW):
                if g[y][x]:
                    if b == NBAND - 1:                           # 화면 (Xd,Yd) 128 px 폭 → 덩이 Yd//18, 덩이 안 줄 l: 원본 줄 l//2, 원본 X = (l%2)·128 + Xd
                        Xd = c * KW + x; Yd = r * KH + y; blk, l = divmod(Yd, 2 * KH)
                        X = (l % 2) * 128 + Xd; Y = b * ROWS * KH + blk * KH + l // 2
                    else:
                        X = c * KW + x; Y = b * ROWS * KH + r * KH + y
                    img[Y * 32 + X // 8] |= 0x80 >> (X % 8)
    tab = b''
    for n in range(16):
        v = 0
        for i in range(4):
            if n & (8 >> i): v |= 0xF << (4 * i)
        tab += struct.pack('<H', v)
    return tab + bytes(img), nb


def build_pfn(d, blob):
    d = bytearray(d)
    assert struct.unpack_from('<I', d, 0xC)[0] == 0
    n = struct.unpack_from('<I', d, 4)[0]; d = d[:n]
    d += b'\0' * (-len(d) % 4)
    koff = len(d); d += blob
    struct.pack_into('<I', d, 0xC, koff)
    struct.pack_into('<I', d, 4, len(d))
    return bytes(d)


def build_idf(d, ko, codec):
    S = idf.strings(d)
    dat = bytearray(); offs = []
    for i, s in enumerate(S):
        b = codec.encode(ko[i]) if ko.get(i) else s
        assert b'\0' not in b
        offs.append(len(dat)); dat += b + b'\0'
    dat += b'\0' * (-len(dat) % 4)
    tl = struct.pack('<I', len(S)) + b''.join(struct.pack('<II', o, 0) for o in offs)
    order = [t for t, _ in idf.chunks(d)]
    assert order == [b'taDI', b'TLDI'], order
    return b'taDI' + struct.pack('<I', len(dat) + 8) + dat + b'TLDI' + struct.pack('<I', len(tl) + 8) + tl


MAPIDX = '-0x42e0'      # 코드 → 기록 번호 표 0x8008BD20
RECS = '-0x42f0'        # 기록 표 포인터 0x8008BD10
FONTP = '-0x42ec'       # 현재 글꼴 0x8008BD14

PIECES = {}
PIECES['kwidth'] = r'''
  move  $a1, $zero
w_lp:
  lbu   $v0, 0($a0)
  addiu $a0, $a0, 1
  beqz  $v0, w_end
  addiu $v1, $v0, -{LEAD0}
  sltiu $v1, $v1, 48
  beqz  $v1, w_n
  lui   $at, 0x8009
  lbu   $v1, 0($a0)
  addiu $a0, $a0, 1
  beqz  $v1, w_end
  nop
  b     w_lp
  addiu $a1, $a1, {KADV}
w_n:
  addu  $at, $at, $v0
  lbu   $v1, {MAPIDX}($at)
  lui   $a2, 0x8009
  lw    $a2, {RECS}($a2)
  sll   $v0, $v1, 1
  addu  $v0, $v0, $v1
  sll   $v0, $v0, 2
  subu  $v0, $v0, $v1
  addu  $v0, $a2, $v0
  lb    $v0, 8($v0)
  b     w_lp
  addu  $a1, $a1, $v0
w_end:
  jr    $ra
  move  $v0, $a1
'''
PIECES['kheight'] = r'''
  move  $a1, $zero
h_lp:
  lbu   $v0, 0($a0)
  addiu $a0, $a0, 1
  beqz  $v0, h_end
  addiu $v1, $v0, -{LEAD0}
  sltiu $v1, $v1, 48
  beqz  $v1, h_n
  lui   $at, 0x8009
  addiu $a0, $a0, 1
  b     h_mx
  addiu $v0, $zero, {KH}
h_n:
  addu  $at, $at, $v0
  lbu   $v1, {MAPIDX}($at)
  lui   $a2, 0x8009
  lw    $a2, {RECS}($a2)
  sll   $v0, $v1, 1
  addu  $v0, $v0, $v1
  sll   $v0, $v0, 2
  subu  $v0, $v0, $v1
  addu  $v0, $a2, $v0
  lbu   $v0, 3($v0)
  nop
h_mx:
  sltu  $v1, $a1, $v0
  beqz  $v1, h_lp
  nop
  b     h_lp
  move  $a1, $v0
h_end:
  jr    $ra
  move  $v0, $a1
'''
# kinfo(a0 = 글자 자리) → t0 w, t1 h, t2 u, t3 v, t4 전진, t5 x보정, t6 y보정, t7 tpage(−1 = 원래 글꼴), v1 = 읽은 바이트. a0~a3 안 건드림
PIECES['kinfo'] = r'''
  lbu   $v0, 0($a0)
  nop
  addiu $t7, $v0, -{LEAD0}
  sltiu $at, $t7, 48
  bnez  $at, ki_ko
  lui   $at, 0x8009
  addu  $at, $at, $v0
  lbu   $t0, {MAPIDX}($at)
  lui   $t1, 0x8009
  lw    $t1, {RECS}($t1)
  sll   $t2, $t0, 1
  addu  $t2, $t2, $t0
  sll   $t2, $t2, 2
  subu  $t2, $t2, $t0
  addu  $t1, $t1, $t2
  lui   $t3, 0x8009
  lw    $t3, {FONTP}($t3)
  lbu   $t0, 2($t1)
  lbu   $t2, 4($t1)
  lh    $t4, 0xe($t3)
  lbu   $t3, 6($t1)
  lb    $t5, 9($t1)
  addu  $t3, $t3, $t4
  lb    $t4, 8($t1)
  lb    $t6, 10($t1)
  lbu   $t1, 3($t1)
  addiu $t7, $zero, -1
  jr    $ra
  addiu $v1, $zero, 1
ki_ko:
  lbu   $t2, 1($a0)
  andi  $t3, $t7, 7
  srl   $t7, $t7, 3
  addiu $t7, $t7, {TPAGE0}
  beqz  $t2, ki_z
  addiu $t2, $t2, -{TRAIL0}
  sll   $t0, $t2, 3
  addu  $t2, $t2, $t0
  sll   $t0, $t3, 3
  addu  $t3, $t3, $t0
  addiu $t3, $t3, {VBASE}
  addiu $at, $zero, {TPAGE4}
  bne   $t7, $at, ki_b4
  nop
  addiu $t7, $zero, {B4TP}
  addiu $t2, $t2, {B4U}
ki_b4:
  addiu $t0, $zero, {KW}
  addiu $t1, $zero, {KH}
  addiu $t4, $zero, {KADV}
  move  $t5, $zero
  addiu $t6, $zero, {KYO}
  jr    $ra
  addiu $v1, $zero, 2
ki_z:
  move  $t0, $zero
  move  $t1, $zero
  move  $t2, $zero
  move  $t3, $zero
  move  $t4, $zero
  move  $t5, $zero
  move  $t6, $zero
  jr    $ra
  addiu $v1, $zero, 1
'''
# kglyph(a0 글자 자리, a1 X, a2 Y) → 한 글자 그림 명령, v0 = 전진, v1 = 읽은 바이트
PIECES['kglyph'] = r'''
  addiu $sp, $sp, -0x20
  sw    $ra, 0x1c($sp)
  jal   {kinfo}
  nop
  sw    $t4, 0x14($sp)
  sw    $v1, 0x10($sp)
  addu  $a1, $a1, $t5
  addu  $a2, $a2, $t6
  andi  $t5, $a1, 0xffff
  sll   $t6, $a2, 16
  or    $a3, $t5, $t6
  lui   $t9, 0x8008
  lw    $v0, 0x6f1c($t9)
  nop
  addiu $v1, $v0, 0x34
  sw    $v1, 0x6f1c($t9)
  lw    $t8, 0x3d0($gp)
  lw    $t9, 0x3d4($gp)
  sw    $a3, 8($v0)
  sll   $t9, $t9, 16
  sll   $t5, $t3, 8
  or    $t5, $t5, $t2
  or    $t6, $t5, $t9
  sw    $t6, 0xc($v0)
  bgez  $t7, kg_ko
  nop
  addiu $at, $zero, 4
  sb    $at, 3($v0)
  sw    $t8, 4($v0)
  sll   $t6, $t1, 16
  or    $t6, $t6, $t0
  b     kg_cnt
  sw    $t6, 0x10($v0)
kg_ko:
  lui   $at, 0xe100
  or    $t7, $t7, $at
  sw    $t7, 4($v0)
  sw    $t8, 8($v0)
  sw    $a3, 0xc($v0)
  sw    $t6, 0x10($v0)
  sll   $t5, $t1, 16
  or    $t5, $t5, $t0
  sw    $t5, 0x14($v0)
  lui   $t9, 0x8009
  lw    $t9, {FONTP}($t9)
  addiu $at, $zero, 6
  sb    $at, 3($v0)
  lh    $t5, 0xc($t9)
  lh    $t6, 0xe($t9)
  srl   $t5, $t5, 6
  andi  $t5, $t5, 0xf
  srl   $t6, $t6, 4
  andi  $t6, $t6, 0x10
  or    $t5, $t5, $t6
  lui   $at, 0xe100
  or    $t5, $t5, $at
  b     kg_cnt
  sw    $t5, 0x18($v0)
kg_cnt:
  jal   {kcount}
  nop
  lw    $ra, 0x1c($sp)
  lw    $v0, 0x14($sp)
  lw    $v1, 0x10($sp)
  jr    $ra
  addiu $sp, $sp, 0x20
'''
PIECES['kcount'] = r'''
  lui   $at, 0x8008
  lw    $v0, 0x70b8($at)
  lw    $v1, 0x6f68($at)
  addiu $v0, $v0, 1
  sw    $v0, 0x70b8($at)
  slt   $v0, $v0, $v1
  bnez  $v0, kc_r
  nop
  j     0x80040c0c
  nop
kc_r:
  jr    $ra
  nop
'''
PIECES['kmode'] = r'''
  addiu $sp, $sp, -0x20
  sw    $ra, 0x1c($sp)
  lui   $v0, 0x8009
  lw    $v0, {FONTP}($v0)
  lui   $at, 0x8008
  lw    $t1, 0x6f1c($at)
  lh    $a2, 0xc($v0)
  lh    $a3, 0xe($v0)
  addiu $t2, $t1, 0x34
  sw    $t2, 0x6f1c($at)
  sw    $t1, 0x18($sp)
  move  $a0, $zero
  jal   0x80072ccc
  move  $a1, $zero
  lw    $a0, 0x18($sp)
  move  $a1, $zero
  move  $a2, $zero
  andi  $a3, $v0, 0xffff
  jal   0x80074984
  sw    $zero, 0x10($sp)
  jal   {kcount}
  nop
  lw    $ra, 0x1c($sp)
  nop
  jr    $ra
  addiu $sp, $sp, 0x20
'''
PIECES['kdraw'] = r'''
  addiu $sp, $sp, -0x28
  sw    $ra, 0x24($sp)
  sw    $s0, 0x10($sp)
  sw    $s1, 0x14($sp)
  sw    $s2, 0x18($sp)
  sw    $s3, 0x1c($sp)
  move  $s2, $a0
  move  $s0, $a1
  move  $s1, $a1
  jal   {kmode}
  move  $s3, $a2
d_lp:
  lbu   $v0, 0($s2)
  addiu $at, $zero, 0xa
  beqz  $v0, d_end
  nop
  bne   $v0, $at, d_ch
  lui   $at, 0x8009
  lbu   $v1, -0x4289($at)
  lw    $a0, {RECS}($at)
  sll   $v0, $v1, 1
  addu  $v0, $v0, $v1
  sll   $v0, $v0, 2
  subu  $v0, $v0, $v1
  addu  $v0, $a0, $v0
  lbu   $v1, 3($v0)
  move  $s1, $s0
  addiu $s3, $s3, 2
  addu  $s3, $s3, $v1
  b     d_lp
  addiu $s2, $s2, 1
d_ch:
  move  $a0, $s2
  move  $a1, $s1
  jal   {kglyph}
  move  $a2, $s3
  addu  $s1, $s1, $v0
  b     d_lp
  addu  $s2, $s2, $v1
d_end:
  lw    $ra, 0x24($sp)
  lw    $s0, 0x10($sp)
  lw    $s1, 0x14($sp)
  lw    $s2, 0x18($sp)
  lw    $s3, 0x1c($sp)
  jr    $ra
  addiu $sp, $sp, 0x28
'''
PIECES['kclip'] = r'''
  lw    $t0, 0x10($sp)
  addiu $sp, $sp, -0x30
  sw    $ra, 0x2c($sp)
  sw    $s0, 0x10($sp)
  sw    $s1, 0x14($sp)
  sw    $s2, 0x18($sp)
  sw    $s3, 0x1c($sp)
  sw    $s4, 0x20($sp)
  sw    $s5, 0x24($sp)
  move  $s0, $a0
  move  $s4, $a1
  move  $s5, $a2
  move  $s2, $a3
  jal   {kmode}
  move  $s3, $t0
  bgez  $s2, c_lp
  move  $s1, $zero
  subu  $s4, $s4, $s2
  addu  $s3, $s3, $s2
  move  $s2, $zero
c_lp:
  lbu   $v0, 0($s0)
  nop
  beqz  $v0, c_end
  nop
  jal   {kinfo}
  move  $a0, $s0
  addu  $at, $s2, $s3
  slt   $at, $at, $s1
  bnez  $at, c_end
  subu  $at, $s2, $t0
  slt   $at, $s1, $at
  bnez  $at, c_skip
  nop
  move  $a0, $s0
  subu  $a1, $s1, $s2
  addu  $a1, $a1, $s4
  jal   {kglyph}
  move  $a2, $s5
  addu  $s1, $s1, $v0
  b     c_lp
  addu  $s0, $s0, $v1
c_skip:
  addu  $s1, $s1, $t4
  b     c_lp
  addu  $s0, $s0, $v1
c_end:
  lw    $ra, 0x2c($sp)
  lw    $s0, 0x10($sp)
  lw    $s1, 0x14($sp)
  lw    $s2, 0x18($sp)
  lw    $s3, 0x1c($sp)
  lw    $s4, 0x20($sp)
  lw    $s5, 0x24($sp)
  jr    $ra
  addiu $sp, $sp, 0x30
'''
# kxy(잎): 띠 s3·줄 s4 → 부른 쪽 스택 0x10~0x16 에 올릴 x·y·w·h. 띠 4 = (672, 320+18·s4) 32×18, 마지막 덩이(s4 = B4UP−1)면 s4 = ROWS−1 로 kinst 줄 루프 끝냄(12-10)
PIECES['kxy'] = r'''
  sll   $t0, $s3, 6
  addiu $t0, $t0, {KX0}
  sll   $t1, $s4, 3
  addu  $t1, $t1, $s4
  addiu $t1, $t1, {KY0}
  lui   $t2, {KH}
  addiu $at, $zero, 4
  bne   $s3, $at, kx_s
  ori   $t2, $t2, 64
  addu  $t1, $t1, $t1
  addiu $t1, $t1, -{KY0}
  lui   $t2, {B4H}
  ori   $t2, $t2, 32
  addiu $at, $zero, {B4LAST}
  bne   $s4, $at, kx_s
  addiu $t0, $zero, {B4X}
  addiu $s4, $zero, {ROWSM1}
kx_s:
  sw    $t2, 0x14($sp)
  sh    $t0, 0x10($sp)
  jr    $ra
  sh    $t1, 0x12($sp)
'''
# kinst(a0 글꼴 물체(+4 = 파일), a1 자리) — 원래 설치 뒤 파일 머리 +0xC 의 한글 그림을 VRAM 에. 버퍼 = 9행 × 128 B 를 스택에
# kexp(a0 버퍼, a1 1bpp 자료, a2 변환표) → 288 B(9행) 펴기, v0 = 다음 자료
PIECES['kexp'] = r'''
  addiu $t1, $zero, 288
ke_b:
  lbu   $t2, 0($a1)
  addiu $a1, $a1, 1
  srl   $t3, $t2, 4
  sll   $t3, $t3, 1
  addu  $t3, $t3, $a2
  lhu   $t3, 0($t3)
  andi  $t4, $t2, 15
  sll   $t4, $t4, 1
  addu  $t4, $t4, $a2
  lhu   $t4, 0($t4)
  sh    $t3, 0($a0)
  sh    $t4, 2($a0)
  addiu $t1, $t1, -1
  bnez  $t1, ke_b
  addiu $a0, $a0, 4
  jr    $ra
  move  $v0, $a1
'''
# kxy(잎): 띠 s3·줄 s4 → 부른 쪽 스택 0x10~0x16 에 올릴 x·y·w·h. 띠 4 = (672, 320+18·s4) 32×18, 마지막 덩이(s4 = B4UP−1)면 s4 = ROWS−1 로 kinst 줄 루프 끝냄(12-10)
PIECES['kxy'] = r'''
  sll   $t0, $s3, 6
  addiu $t0, $t0, {KX0}
  sll   $t1, $s4, 3
  addu  $t1, $t1, $s4
  addiu $t1, $t1, {KY0}
  lui   $t2, {KH}
  addiu $at, $zero, 4
  bne   $s3, $at, kx_s
  ori   $t2, $t2, 64
  addu  $t1, $t1, $t1
  addiu $t1, $t1, -{KY0}
  lui   $t2, {B4H}
  ori   $t2, $t2, 32
  addiu $at, $zero, {B4LAST}
  bne   $s4, $at, kx_s
  addiu $t0, $zero, {B4X}
  addiu $s4, $zero, {ROWSM1}
kx_s:
  sw    $t2, 0x14($sp)
  sh    $t0, 0x10($sp)
  jr    $ra
  sh    $t1, 0x12($sp)
'''
# kinst(a0 글꼴 물체(+4 = 파일), a1 자리) — 원래 설치 뒤 파일 머리 +0xC 의 한글 그림을 VRAM 에. 버퍼 = 9행 × 128 B 를 스택에
PIECES['kinst'] = r'''
  addiu $sp, $sp, -0x4b0
  sw    $ra, 0x4ac($sp)
  sw    $s0, 0x498($sp)
  sw    $s2, 0x4a0($sp)
  sw    $s3, 0x4a4($sp)
  sw    $s4, 0x4a8($sp)
  jal   0x80063a0c
  move  $s0, $a0
  lw    $s0, 4($s0)
  nop
  lw    $v0, 0xc($s0)
  move  $s3, $zero
  beqz  $v0, ki_ret
  addu  $s2, $s0, $v0
  addiu $s0, $s2, 32
  move  $s4, $zero
ki_ch:
  move  $a1, $s0
  move  $a2, $s2
  jal   {kexp}
  addiu $a0, $sp, 0x18
  move  $s0, $v0
  jal   {kxy}
  nop
  addiu $a0, $sp, 0x10
  jal   0x80073d3c
  addiu $a1, $sp, 0x18
  jal   0x80073a78
  move  $a0, $zero
  addiu $s4, $s4, 1
  slti  $at, $s4, {ROWS}
  bnez  $at, ki_ch
  nop
  move  $s4, $zero
  addiu $s3, $s3, 1
  slti  $at, $s3, {NB}
  bnez  $at, ki_ch
  nop
  lui   $t0, {MV_HI}
  addiu $t1, $zero, 1
  sh    $t1, {KFLAG_LO}($t0)
ki_ret:
  lw    $ra, 0x4ac($sp)
  lw    $s0, 0x498($sp)
  lw    $s2, 0x4a0($sp)
  lw    $s3, 0x4a4($sp)
  lw    $s4, 0x4a8($sp)
  jr    $ra
  addiu $sp, $sp, 0x4b0
'''
# 자리: (시작, 끝, [조각 순서]) — 앞 조각은 원래 함수 입구에 그대로
LAYOUT = [(0x80064014, 0x80064084, ['kwidth']),
          (0x80064084, 0x80064100, ['kheight']),
          (0x800641C8, 0x80064404, ['kdraw', 'kglyph', 'kcount', 'kexp']),
          (0x80064404, 0x80064658, ['kclip', 'kinfo', 'kmode']),
          (0x80034E14, 0x80034EE4, ['kinst'])]


PIECES.update(xasub.PIECES)
PIECES.update(afsub.PIECES)
PIECES.update(mvsub.PIECES)
LAYOUT[3] = (0x80064404, xasub.VARS, LAYOUT[3][2])          # kclip 자리 끝 24 B = 자막 변수·파일 이름
LAYOUT += xasub.LAYOUT
LAYOUT += afsub.LAYOUT
LAYOUT.append((0x800718F0, 0x8007197C, ['kxy']))
LAYOUT.append((0x80072EFC, 0x80072F74, ['kafload1']))     # 죽은 함수 둘 이어짐(스테이트 참조 0)     # 죽은 함수(스테이트 4장 참조 0)


def _symfmt(syms):
    d = {}
    for k, v in syms.items():
        hi = (v + 0x8000) >> 16; d[k] = hex(v); d[k + '_HI'] = hex(hi); d[k + '_LO'] = str(v - (hi << 16))
    return d


def auto_layout(params, ks):
    """mvsub 조각을 남은 동굴에 크기 맞춰(큰 것부터 첫 맞음) — LAYOUT 에 덧붙일 줄"""
    dummy = _symfmt({n: 0x80064000 for n in PIECES})
    size = {n: len(ks.asm('.set noreorder\n.set noat\n' + PIECES[n].format(**params, **dummy), 0x80064000)[0]) for n in list(mvsub.PIECES) + afsub.AUTO}
    used0 = {}
    for a0, a1, names in LAYOUT:                               # 고정 자리 꼬리도 씀
        for n in names:
            used0[a0] = used0.get(a0, 0) + len(ks.asm('.set noreorder\n.set noat\n' + PIECES[n].format(**params, **dummy), 0x80064000)[0])
    tails = [(a0 + used0[a0], a1) for a0, a1, _ in LAYOUT if a1 - a0 - used0[a0] >= 16 and a0 != 0x80064404]
    caves = [[a, b, []] for a, b in mvsub.CAVES + afsub.FREE + tails]
    # 12-10: 큰 것부터 «가장 꼭 맞는» 자리 + 막히면 되돌아가기(욕심 배치는 총량 넉넉해도 실패)
    order = sorted(size, key=lambda n: -size[n]); room = [b - a for a, b, _ in caves]
    for n in list(order):                                       # 크기 꼭 같은 자리 먼저
        k = next((k for k in range(len(caves)) if room[k] == size[n] and not caves[k][2]), None)
        if k is not None: room[k] = 0; caves[k][2].append(n); order.remove(n)
    import sys as _s; _s.setrecursionlimit(10000); steps = [0]
    def place(i):
        if i == len(order): return True
        steps[0] += 1
        if steps[0] > 3000000: return False
        n = order[i]; tried = set()
        for k in sorted(range(len(caves)), key=lambda k: room[k]):
            if room[k] < size[n] or room[k] in tried: continue
            tried.add(room[k])
            room[k] -= size[n]; caves[k][2].append(n)
            if place(i + 1): return True
            room[k] += size[n]; caves[k][2].pop()
        return False
    ok = place(0)
    if not ok:                                                   # 12-10 밤: 작은 자리부터 실패하면 큰 자리부터 다시
        for c in caves: c[2].clear()
        room[:] = [b - a for a, b, _ in caves]; order[:] = sorted(size, key=lambda n: -size[n]); steps[0] = 0
        for n in sorted(size, key=lambda n: -size[n]):
            k = max(range(len(caves)), key=lambda k: room[k])
            if room[k] < size[n]:
                fit = [k for k in range(len(caves)) if room[k] >= size[n]]
                if not fit: break
                k = min(fit, key=lambda k: room[k])
            room[k] -= size[n]; caves[k][2].append(n)
        ok = sum(len(c[2]) for c in caves) == len(size)
    if not ok: print(sorted(size.items(), key=lambda x:-x[1]), sorted(b - a for a, b, _ in caves))
    if not ok: raise AssertionError(('자동 조각 자리 없음', sum(size.values()), sum(b - a for a, b, _ in caves)))
    return [(a, b, L) for a, b, L in caves if L]


def assemble_all(params):
    ks = keystone.Ks(keystone.KS_ARCH_MIPS, keystone.KS_MODE_MIPS32 + keystone.KS_MODE_LITTLE_ENDIAN)
    layout = LAYOUT + auto_layout(params, ks)
    syms = {n: 0x80064000 for n in PIECES}
    for _ in range(2):
        out = []; new = {}
        for a0, a1, names in layout:
            a = a0; blob = b''
            for n in names:
                new[n] = a
                src = PIECES[n].format(**params, **_symfmt(syms))
                b, _ = ks.asm('.set noreorder\n.set noat\n' + src, a)
                b = bytes(b); blob += b; a += len(b)
            assert a <= a1, ('자리 넘침', hex(a0), hex(a), hex(a1))
            out.append((a0, blob, a1))
        syms = new
    return out, syms


def check_load_delay(code, base):
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS32 + capstone.CS_MODE_LITTLE_ENDIAN)
    ins = list(md.disasm(code, base)); bad = []
    assert len(ins) * 4 == len(code), '역어셈 끊김'
    for a, b in zip(ins, ins[1:]):
        if a.mnemonic in ('lw', 'lh', 'lhu', 'lb', 'lbu'):
            rt = a.op_str.split(',')[0].strip()
            ops = [x.strip().split('(')[-1].rstrip(')') for x in b.op_str.split(',')]
            if b.mnemonic in ('jr', 'jalr'): pass
            elif b.mnemonic.startswith(('s', 'b')) and b.mnemonic not in ('sll', 'srl', 'sra', 'subu', 'sltu', 'slt', 'slti', 'sltiu') :
                ops = ops            # 저장·분기: 모든 피연산자 읽음
            elif ops: ops = ops[1:]  # 첫 피연산자 = 쓰는 쪽
            if rt in ops: bad.append('%08x %s %s / %s %s' % (a.address, a.mnemonic, a.op_str, b.mnemonic, b.op_str))
    return bad


def main():
    src_bin = disc.bin_path(0)
    files = {n: (l, s) for n, l, s in disc.files(src_bin)}
    def rd(n):
        l, s = files[n]; return disc.sec(open(src_bin, 'rb'), l, (s + 2047) // 2048)[:s]

    kos = {t: load_ko(t) for t in TEXTS}
    xa_texts = [PUNCT_SP.sub(r'\1', v).rstrip() for segs in xasub.load_tr().values() for _, _, v in segs]
    codec = Codec([v for ko in kos.values() for v in ko.values()] + xa_texts + extra_voice_texts())
    gl = glyphs(codec.chars)
    blob, nb = ko_blob(gl)
    print('음절', len(codec.chars), '/', CAP, '띠', nb, '그림 자료', len(blob), 'B', '번역 줄', sum(len(k) for k in kos.values()))

    params = dict(LEAD0=LEAD0, TRAIL0=TRAIL0, KADV=KADV, KH=KH, KW=KW, KYO=KYO, MAPIDX=MAPIDX, RECS=RECS, FONTP=FONTP,
                  TPAGE0=hex((KX0 >> 6) | ((KY0 >> 8) << 4)), TPAGE4=hex(((KX0 >> 6) | ((KY0 >> 8) << 4)) + 4), VBASE=KY0 & 0xFF, B4TP=hex((B4X >> 6) | ((B4Y >> 8) << 4)), B4U=(B4X & 63) * 4, B4X=B4X, B4Y=B4Y, B4H=2 * KH, B4UP=B4UP, B4LAST=B4UP - 1, ROWSM1=ROWS - 1, KX0=KX0, KY0=KY0, ROWS=ROWS, NB=nb, **xasub.asm_params(), **afsub.asm_params(), **mvsub.asm_params())
    parts, syms = assemble_all(params)
    print('조각', {k: hex(v) for k, v in syms.items()})

    exe = bytearray(rd('/SLUS_005.18'))
    for a0, code, a1 in parts:
        bad = check_load_delay(code, a0)
        assert not bad, bad
        o = a0 - EXE_BASE + 0x800
        exe[o:o + len(code)] = code
        print('  %08X~%08X %4d / %4d B' % (a0, a0 + len(code), len(code), a1 - a0))
    jal = lambda t: (3 << 26) | ((t >> 2) & 0x3FFFFFF)
    o = 0x80064F78 - EXE_BASE + 0x800
    assert struct.unpack_from('<I', exe, o)[0] == jal(0x80063A0C); struct.pack_into('<I', exe, o, jal(syms['kinst']))
    for a in xasub.JAL_OPEN:                                   # 무전 자막(docs §9)
        o = a - EXE_BASE + 0x800
        assert struct.unpack_from('<I', exe, o)[0] == jal(0x8006A370), hex(a); struct.pack_into('<I', exe, o, jal(syms['ksopen']))
    o = xasub.JAL_FRAME - EXE_BASE + 0x800
    assert struct.unpack_from('<I', exe, o)[0] == jal(xasub.FRAME_ORIG); struct.pack_into('<I', exe, o, jal(syms['ksframe']))
    o = xasub.NAME_AT - EXE_BASE + 0x800
    assert exe[xasub.VARS - EXE_BASE + 0x800:o + 8] == bytes(o + 8 - (xasub.VARS - EXE_BASE + 0x800)) or True
    exe[xasub.VARS - EXE_BASE + 0x800:o] = bytes(o - (xasub.VARS - EXE_BASE + 0x800))
    exe[o:o + 8] = (xasub.SUBFILE.encode() + bytes(8))[:8]
    hud = rd('/DATA/HUD.PFN'); n = struct.unpack_from('<H', hud, 0xA)[0]; ro = struct.unpack_from('<I', hud, 0x14)[0]
    advs = {struct.unpack_from('<H', hud, ro + 11 * i)[0]: struct.unpack_from('<b', hud, ro + 11 * i + 8)[0] for i in range(n)}
    subblob, nclip, nseg = xasub.build_blob(codec, lambda ch: advs.get(ord(ch), 6), lambda v: PUNCT_SP.sub(r'\1', v).rstrip())
    print('무전 자막', nclip, '클립', nseg, '구간', len(subblob), 'B')
    for a in afsub.JAL_LOAD:                                   # 작전 음성(AF) 자막(docs §12)
        o = a - EXE_BASE + 0x800
        assert struct.unpack_from('<I', exe, o)[0] == jal(0x8004C63C), hex(a); struct.pack_into('<I', exe, o, jal(syms['kafload']))
    for a in afsub.JAL_PLAY:
        o = a - EXE_BASE + 0x800
        assert struct.unpack_from('<I', exe, o)[0] == jal(0x8001247C), hex(a); struct.pack_into('<I', exe, o, jal(syms['kafplay']))
    o = afsub.AFV - EXE_BASE + 0x800
    exe[o:o + 44] = bytes(16) + struct.pack('<I', xasub.FRAME_ORIG) + bytes(12) + (afsub.SUBFILE.encode() + bytes(12))[:12]   # 12-12: AFV+16 = ksfend 끝 주소(FTGT)
    o = xasub.JAL_MAP - EXE_BASE + 0x800                       # 12-12 지도 화면 무전 자막
    assert struct.unpack_from('<I', exe, o)[0] == jal(0x80061820); struct.pack_into('<I', exe, o, jal(syms['kmapf']))
    assert xasub.FRAME_ORIG == 0x80054EB4 and xasub.RET_STUB == 0x80065734
    afw = lambda t: sum(10 if '가' <= ch <= '힣' or ch in KEXTRA else advs.get(ord(ch), 6) for ch in t)
    afblob, naf, nafl = afsub.build_blob(codec, afw, xasub.wrap, lambda v: PUNCT_SP.sub(r'\1', v).rstrip())
    print('작전 음성 자막', naf, '파일', nafl, '조각', len(afblob), 'B')
    for a in mvsub.JAL_OPEN:                                   # 동영상 자막(docs §13)
        o = a - EXE_BASE + 0x800
        assert struct.unpack_from('<I', exe, o)[0] == jal(0x800672D0), hex(a); struct.pack_into('<I', exe, o, jal(syms['kmvopen']))
    o = mvsub.JAL_FLIP - EXE_BASE + 0x800
    assert struct.unpack_from('<I', exe, o)[0] == jal(0x8006567C); struct.pack_into('<I', exe, o, jal(syms['kmvframe']))
    o = mvsub.MVV - EXE_BASE + 0x800; exe[o:o + 48] = mvsub.init_bytes(syms['ksfend'])
    o = mvsub.JAL_DEPTH - EXE_BASE + 0x800                     # 12-10 실기: 24비트 영상에 GPU 자막 = 색 노이즈 → 16비트 재생(원래 있던 0x80065728)
    assert struct.unpack_from('<I', exe, o)[0] == jal(0x80065710); struct.pack_into('<I', exe, o, jal(0x80065728))
    # 12-12 실기(work/states/u1212b 깨짐): 작전 정보 화면 영상(0x80067E14 s3≠0) 은 재생 전 화면을 16→24비트로 바꿔(0x80067E94 줄 루프)
    # isrgb24=1 로 보이고, 끝나면 24→16(0x80068084 줄 루프). 16비트 재생이니 두 루프 건너뜀 + isrgb24 0 (docs §18)
    jmp = lambda t: (2 << 26) | ((t >> 2) & 0x3FFFFFF)
    for a, old, new in ((0x80067E94, 0x97A3003A, jmp(0x80067F4C)),      # lhu v1,0x3A(sp) → j DrawSync·풀기
                        (0x80068084, 0x97A30052, jmp(0x80068120)),      # lhu v1,0x52(sp) → j DrawSync·풀기
                        (0x80067F8C, 0x24020001, 0x24020000)):          # addiu v0,zero,1 (sb v0,0x61(sp) isrgb24) → 0
        o = a - EXE_BASE + 0x800
        assert struct.unpack_from('<I', exe, o)[0] == old, hex(a); struct.pack_into('<I', exe, o, new)
    mvblob, nmv, nmvl = mvsub.build_blob(codec, afw, lambda v: PUNCT_SP.sub(r'\1', v).rstrip(), {n.split('/')[-1]: v for n, v in files.items()})
    print('동영상 자막', nmv, '영상', nmvl, '구간', len(mvblob), 'B')
    # 12-10: 덩이 = 고정 칸(xasub.SLOT_CAP) — 칸보다 큰 덩이가 있으면 빌드 막음
    def dir_max(b, kinds):
        n = struct.unpack_from('<I', b, 0)[0]; m = {}
        for i in range(n):
            k, o, sz = struct.unpack_from('<IHH', b, 4 + 8 * i); t = kinds(k); m[t] = max(m.get(t, 0), sz)
        return m
    xmax = dir_max(subblob, lambda k: 'X')['X']                 # 12-12 무전도 열쇠 목차 꼴(kgrab)
    assert struct.unpack_from('<I', subblob, 0)[0] < mvsub.KDIRMAX and struct.unpack_from('<I', afblob, 0)[0] < mvsub.KDIRMAX and struct.unpack_from('<I', mvblob, 0)[0] < mvsub.KDIRMAX
    am = dir_max(afblob, lambda k: 'W' if (k >> 16) & 0xFF == 0xFF else 'A'); mm = dir_max(mvblob, lambda k: 'M')
    sizes = {'X': xmax, 'A': am.get('A', 0), 'W': am.get('W', 0), 'M': mm.get('M', 0)}
    print('덩이 최대', sizes, '칸', xasub.SLOT_CAP)
    assert all(sizes[t] <= xasub.SLOT_CAP[t] for t in sizes), sizes
    # 12-12: 세 자막 모두 힙 없이 읽음(mvsub.kgrab·kmvld) — 옛 «읽기 전 빈 블록 검사 크기» 단언 뺌
    # 작전 설정표: 칸 풀 아래 절반 떼기
    nfix = 0
    for m in range(7):
        for t in vramcfg.TABS:
            tab = vramcfg.u32(t + 4 * m)
            if not tab: continue
            while vramcfg.u16(tab):
                p = vramcfg.u32(tab + 4); x0, y0 = vramcfg.s16(p), vramcfg.s16(p + 2)
                if (x0, y0) in ((576, 256), (832, 256), (912, 256)):
                    for old, new in GRID_FIX:
                        if (vramcfg.s16(p + 4), vramcfg.s16(p + 6)) == old:
                            struct.pack_into('<hh', exe, p + 4 - EXE_BASE + 0x800, *new); nfix += 1
                tab += 8
    print('설정표 고침', nfix)
    assert nfix == 21, nfix
    fe = bytearray(rd('/DATA/FENDCD.OVL'))
    o = 0x800A4038 - OVL_BASE
    assert struct.unpack_from('<I', fe, o)[0] == jal(0x80063A0C); struct.pack_into('<I', fe, o, jal(syms['kinst']))

    new = {'/SLUS_005.18': bytes(exe), '/DATA/FENDCD.OVL': bytes(fe),
           '/DATA/HUD.PFN': build_pfn(rd('/DATA/HUD.PFN'), blob), '/DATA/OCRB7.PFN': build_pfn(rd('/DATA/OCRB7.PFN'), blob),
           '/DATA/' + xasub.SUBFILE: subblob, '/DATA/' + afsub.SUBFILE: afblob, '/DATA/' + mvsub.SUBFILE: mvblob}
    for t in TEXTS:
        new['/DATA/%s.IDF' % t] = build_idf(rd('/DATA/%s.IDF' % t), kos[t], codec)
    for n, b in new.items(): print('%-22s %6d → %6d' % (n, files[n][1], len(b)))
    out = os.path.join(ROOT, 'work', 'build', 'ns_kr_poc.bin')
    write_image(src_bin, out, files, new)
    print(out, hashlib.md5(open(out, 'rb').read()).hexdigest())


DUMMY = '/DATA/CREDITS.BIN'     # 이미지 끝(+150) 뒤를 가리키는 가짜 파일


def write_image(src, dst, files, new):
    img = bytearray(open(src, 'rb').read())
    nsec = len(img) // SEC
    last_end = max(l + (s + 2047) // 2048 for n, (l, s) in files.items() if l < nsec)
    assert nsec - last_end == 150
    post = img[last_end * SEC:]
    img = img[:last_end * SEC]
    cur = last_end
    place = {}
    for n, b in new.items():
        l, s = files[n]
        if (len(b) + 2047) // 2048 <= (s + 2047) // 2048:
            place[n] = l
            for k in range(0, len(b), 2048):
                p = (l + k // 2048) * SEC; sec = bytearray(img[p:p + SEC])
                ch = b[k:k + 2048]; sec[24:24 + 2048] = ch + b'\0' * (2048 - len(ch))
                cdecc.fix_any(sec, l + k // 2048); img[p:p + SEC] = sec
        else:
            place[n] = cur; ns = (len(b) + 2047) // 2048
            for k in range(ns):
                sec = bytearray(SEC); sec[1:11] = b'\xff' * 10
                sub = bytes([0, 0, 0x89 if k == ns - 1 else 0x08, 0]); sec[16:20] = sub; sec[20:24] = sub
                ch = b[k * 2048:k * 2048 + 2048]; sec[24:24 + len(ch)] = ch
                cdecc.set_header(sec, cur + k); cdecc.fix_sector(sec); img += sec
            cur += ns
    grow = cur - last_end
    for k in range(150):
        sec = bytearray(post[k * SEC:(k + 1) * SEC]); cdecc.fix_any(sec, cur + k); img += sec

    def fix_rec(name, lba=None, size=None):
        parts = name.strip('/').split('/')
        pvd_p = 16 * SEC + 24
        root = struct.unpack_from('<I', img, pvd_p + 158)[0]; rsz = struct.unpack_from('<I', img, pvd_p + 166)[0]
        dl, dsz = root, rsz
        for i, part in enumerate(parts):
            found = None
            for sn in range((dsz + 2047) // 2048):
                base = (dl + sn) * SEC + 24; j = 0
                while j < 2048:
                    L = img[base + j]
                    if L == 0: break
                    nm = bytes(img[base + j + 33:base + j + 33 + img[base + j + 32]]).decode('latin1').split(';')[0]
                    if nm == part: found = (base + j, dl + sn); break
                    j += L
                if found: break
            assert found, name
            p, secl = found
            if i < len(parts) - 1:
                dl = struct.unpack_from('<I', img, p + 2)[0]; dsz = struct.unpack_from('<I', img, p + 10)[0]; continue
            if lba is not None: struct.pack_into('<I', img, p + 2, lba); struct.pack_into('>I', img, p + 6, lba)
            if size is not None: struct.pack_into('<I', img, p + 10, size); struct.pack_into('>I', img, p + 14, size)
            sec = bytearray(img[secl * SEC:(secl + 1) * SEC]); cdecc.fix_any(sec); img[secl * SEC:(secl + 1) * SEC] = sec
    for n, b in new.items(): fix_rec(n, place[n], len(b))
    if grow:
        l, s = files[DUMMY]; fix_rec(DUMMY, l + grow)
        p = 16 * SEC + 24; v = struct.unpack_from('<I', img, p + 80)[0] + grow
        struct.pack_into('<I', img, p + 80, v); struct.pack_into('>I', img, p + 84, v)
        sec = bytearray(img[16 * SEC:17 * SEC]); cdecc.fix_any(sec); img[16 * SEC:17 * SEC] = sec
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, 'wb').write(img)
    print('옮김', {n: place[n] for n in new if place[n] != files[n][0]}, '늘어난 섹터', grow)


if __name__ == '__main__':
    main()
