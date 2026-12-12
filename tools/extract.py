# -*- coding: utf-8 -*-
"""번역 TSV 만들기(2026-12-10, 새턴 소비에트 tools/extract.py 방식) → work/text/text.tsv + my files/tsv/nuclearstrike_NNN.tsv
  18 KB 단위, 머리 = 번호 위치 EN KO. 화면 글: STRKTEXT·작전 7개 *TEXT.IDF(빈칸·파일 이름 *.wve/*.xa/*.fsv/*.str 제외). 위치 = 파일:번호
  KO = 이미 있는 번역(work/tr/ko_<파일>.tsv 새턴 재사용 + ko_add_<파일>.tsv)으로 미리 채움. ⛔스태프 롤(*CREDITS.IDF) 은 넣지 않음.
  python tools/extract.py [--tsv]"""
import os, re, sys, glob
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import idf
TEXTS = ['STRKTEXT', 'DELTTEXT', 'DMZTEXT', 'E3DETEXT', 'FORTTEXT', 'ISLATEXT', 'PEA1TEXT', 'PEA2TEXT']
SKIP = re.compile(r'^\s*$|^\w+\.(xa|wve|fsv|str)$', re.I)


def show(b):
    return ''.join(chr(c) if 0x20 <= c < 0x7F else '{%02X}' % c for c in b)


def known(t):
    ko = {}
    for fn in ('ko_%s.tsv' % t, 'ko_add_%s.tsv' % t, 'auto_%s.tsv' % t, 'tr_%s.tsv' % t):   # 빌더와 같은 순서
        p = os.path.join(ROOT, 'work', 'tr', fn)
        if os.path.exists(p):
            for l in open(p, encoding='utf-8').read().splitlines():
                k, _, v = l.partition('\t')
                if v.strip(): ko[k] = v
    return ko


def text_rows():
    rows = []
    for t in TEXTS:
        ko = known(t)
        for i, s in enumerate(idf.strings(open(os.path.join(ROOT, 'work', 'disc0', 'DATA', t + '.IDF'), 'rb').read())):
            e = show(s)
            if SKIP.match(e): continue
            k = '%s:%d' % (t, i); rows.append((k, e, ko.get(k, '')))
    return rows


def voice_rows():
    """무전 받아쓰기 work/voice/xa_asr.tsv + 번역 work/tr/ko_xa_*.tsv. 위치 = AXA_nn_cc@시작-끝"""
    ko = {}
    for p in sorted(glob.glob(os.path.join(ROOT, 'work', 'tr', 'ko_xa_*.tsv'))):
        for l in open(p, encoding='utf-8').read().splitlines():
            k, _, v = l.partition('\t'); ko[k] = v
    rows = []
    for l in open(os.path.join(ROOT, 'work', 'voice', 'xa_asr.tsv'), encoding='utf-8').read().splitlines()[1:]:
        c, a, b, en = l.split('\t'); k = '%s@%s-%s' % (c, a, b); rows.append((k, en, ko.get(k, '')))
    return rows


def write_split(stem, rows, lim=18 * 1024):
    od = os.path.join(ROOT, 'my files', 'tsv'); os.makedirs(od, exist_ok=True)
    for p in glob.glob(os.path.join(od, stem + '_*.tsv')): os.remove(p)
    head = '번호\t위치\tEN\tKO\n'; buf = head; k = 0
    for num, (pos, en, ko) in enumerate(rows, 1):
        ln = '%05d\t%s\t%s\t%s\n' % (num, pos, en, ko)
        if len((buf + ln).encode('utf-8')) > lim:
            k += 1; open(os.path.join(od, '%s_%03d.tsv' % (stem, k)), 'w', encoding='utf-8', newline='\n').write(buf); buf = head
        buf += ln
    k += 1; open(os.path.join(od, '%s_%03d.tsv' % (stem, k)), 'w', encoding='utf-8', newline='\n').write(buf)
    return k


if __name__ == '__main__':
    T = text_rows() + (voice_rows() if os.path.exists(os.path.join(ROOT, 'work', 'voice', 'xa_asr.tsv')) else [])
    os.makedirs(os.path.join(ROOT, 'work', 'text'), exist_ok=True)
    open(os.path.join(ROOT, 'work', 'text', 'text.tsv'), 'w', encoding='utf-8', newline='\n').write(
        'pos\ten\tko\n' + ''.join('%s\t%s\t%s\n' % r for r in T))
    print('화면 글', len(T), '미리 채움', sum(1 for r in T if r[2]), '빈칸', sum(1 for r in T if not r[2]),
          '원문 글자', sum(len(r[1]) for r in T if not r[2]))
    if '--tsv' in sys.argv: print('TSV', write_split('nuclearstrike', T), '개')
