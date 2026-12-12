# -*- coding: utf-8 -*-
"""새턴 소비에트 번역(영어 = work/tr/filled/*.tsv, 한글 = 최종 ko_*TEXT.tsv) 중 영어가 같은 줄 → work/tr/ko_<파일>.tsv(파일:줄\t한글). 2026-12-10
  python tools/tr_reuse.py"""
import os, sys, glob, collections
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import idf
SAT = r'C:\claude\project\sovietstrike-kr-patch\work\tr'
TEXTS = ['STRKTEXT', 'DELTTEXT', 'DMZTEXT', 'E3DETEXT', 'FORTTEXT', 'ISLATEXT', 'PEA1TEXT', 'PEA2TEXT']

def main():
    en = {}                                    # 파일:줄 → 영어(filled/*.tsv: 번호·파일:줄·영어·한글)
    for f in glob.glob(os.path.join(SAT, 'filled', '*.tsv')):
        for l in open(f, encoding='utf-8').read().splitlines():
            p = l.split('\t')
            if len(p) >= 3: en[p[1]] = p[2]
    m = collections.defaultdict(collections.Counter)   # 영어 → 최종 한글(ko_*TEXT.tsv)
    for f in glob.glob(os.path.join(SAT, 'ko_*TEXT.tsv')):
        for l in open(f, encoding='utf-8').read().splitlines():
            k, _, v = l.partition('\t')
            if v.strip() and k in en: m[en[k]][v] += 1
    tot = 0
    for t in TEXTS:
        S = idf.strings(open(os.path.join(ROOT, 'work', 'disc0', 'DATA', t + '.IDF'), 'rb').read())
        rows = []
        for i, s in enumerate(S):
            e = s.decode('latin1')
            if e in m: rows.append('%s:%d\t%s' % (t, i, m[e].most_common(1)[0][0]))
        open(os.path.join(ROOT, 'work', 'tr', 'ko_%s.tsv' % t), 'w', encoding='utf-8').write('\n'.join(rows) + '\n')
        print(t, len(rows)); tot += len(rows)
    print('합', tot)

if __name__ == '__main__':
    main()
