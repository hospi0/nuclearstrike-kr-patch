# -*- coding: utf-8 -*-
"""내 번역(work/tr/tr_<파일>.tsv) 중 영어가 같은 다른 줄을 자동으로 채움 → work/tr/auto_<파일>.tsv, 남은 줄 목록 출력. 2026-12-10
  숫자·기호만인 줄(50A·10P·N·.)은 번역 안 함.
  python tools/tr_fill.py [파일 이름 → 그 파일 남은 줄 보기]"""
import os, sys, re, glob
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import extract
TR = os.path.join(ROOT, 'work', 'tr')
NOTXT = re.compile(r'^[\d\s.,:%*/+()A-Z-]{0,6}$|^\d+[AP]$|^[NSEW]{1,2}$')


def load(prefix):
    d = {}
    for p in glob.glob(os.path.join(TR, prefix + '_*.tsv')):
        for l in open(p, encoding='utf-8').read().splitlines():
            k, _, v = l.partition('\t')
            if v.strip(): d[k] = v
    return d


def main():
    rows = extract.text_rows()
    mine = load('tr')
    en2ko = {}
    for k, e, _ in rows:
        if k in mine: en2ko.setdefault(e, mine[k])
    auto = {}
    for k, e, _ in rows:
        if k not in mine and e in en2ko: auto[k] = en2ko[e]
    for p in glob.glob(os.path.join(TR, 'auto_*.tsv')): os.remove(p)
    by = {}
    for k, v in auto.items(): by.setdefault(k.split(':')[0], []).append((int(k.split(':')[1]), v))
    for t, L in by.items():
        open(os.path.join(TR, 'auto_%s.tsv' % t), 'w', encoding='utf-8').write(''.join('%s:%d\t%s\n' % (t, i, v) for i, v in sorted(L)))
    left = [(k, e) for k, e, _ in rows if k not in mine and k not in auto and not NOTXT.match(e)]
    print('내 번역', len(mine), '자동', len(auto), '남음', len(left))
    if len(sys.argv) > 1:
        for k, e in left:
            if k.startswith(sys.argv[1]): print(k.split(':')[1] + '\t' + e)


if __name__ == '__main__':
    main()
