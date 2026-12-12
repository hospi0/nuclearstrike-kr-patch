# -*- coding: utf-8 -*-
r"""5차 비교(2026-12-12): work/movie/full.tsv(동영상 전체 받아쓰기) ↔ 지금 자막(work/tr/ko_mv_*.tsv)
  받아쓴 말 구간마다 자막이 덮는 비율 → 없음(<30%) · 일부(30~80%) · 덮음
  헛것 거름: 목소리 세기(vrms) 낮고 nospeech 높은 것, 흔한 헛말
  원음·목소리 두 판: 원음 구간 우선, 원음에 없는 시간대만 목소리 판으로 채움
  → work/movie/full_cmp.tsv (name start end 상태 덮음% en 원음/목소리 · 겹친 지금 자막)
  python tools/movie_cmp.py [vrms 문턱=0.012]"""
import os, sys, re, glob, collections
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JUNK = re.compile(r'thank(s| you) for watching|subtitles? by|amara\.org|^\W*$|please subscribe|^(you|bye\.?|oh\.?|uh\.?|hmm\.?)$', re.I)
VTH = float(sys.argv[1]) if len(sys.argv) > 1 else 0.012


def subs():
    ko = collections.defaultdict(list)
    for p in sorted(glob.glob(os.path.join(ROOT, 'work', 'tr', 'ko_mv_*.tsv'))):
        for l in open(p, encoding='utf-8').read().splitlines():
            k, _, v = l.partition('\t'); m = re.match(r'(\w+)@([\d.]+)-([\d.]+)$', k)
            if m and v.strip(): ko[m.group(1)].append((float(m.group(2)), float(m.group(3)), v.strip()))
    return ko


def asr():
    A = collections.defaultdict(lambda: collections.defaultdict(list))
    for l in open(os.path.join(ROOT, 'work', 'movie', 'full.tsv'), encoding='utf-8').read().splitlines()[1:]:
        n, src, s, e, t, lp, ns, vr = l.split('\t')
        s, e, lp, ns, vr = float(s), float(e), float(lp), float(ns), float(vr)
        if e - s < 0.15 or JUNK.search(t.strip()): continue
        if vr < VTH and ns > 0.5: continue
        if vr < VTH * 0.4: continue                     # 목소리 거의 없음 = 음악·효과음 헛말
        A[n][src].append((s, e, t, lp, vr))
    return A


def ov(a, b, c, d):
    return max(0.0, min(b, d) - max(a, c))


def main():
    K = subs(); A = asr(); out = []
    cnt = collections.Counter()
    for n in sorted(A):
        prim = A[n].get('원음', [])
        extra = [x for x in A[n].get('목소리', []) if not any(ov(x[0], x[1], p[0], p[1]) > 0.3 * (x[1] - x[0]) for p in prim)]
        for s, e, t, lp, vr in sorted(prim + extra):
            src = '원음' if (s, e, t, lp, vr) in prim else '목소리'
            cov = sum(ov(s, e, a, b) for a, b, _ in K[n]) / (e - s)
            st = '없음' if cov < 0.3 else ('일부' if cov < 0.8 else '덮음')
            hit = ' / '.join(v for a, b, v in K[n] if ov(s, e, a, b) > 0)
            cnt[st] += 1
            out.append((n, s, e, st, int(cov * 100), t, src, lp, vr, hit))
    with open(os.path.join(ROOT, 'work', 'movie', 'full_cmp.tsv'), 'w', encoding='utf-8') as f:
        f.write('name\tstart\tend\t상태\t덮음%\ten\t판\tlogprob\tvrms\t지금 자막\n')
        for r in out: f.write('%s\t%.2f\t%.2f\t%s\t%d\t%s\t%s\t%.2f\t%.4f\t%s\n' % r)
    print('받아쓴 말 구간', len(out), dict(cnt), '· 동영상', len(A), '/ 자막 있는 동영상', len(K))


if __name__ == '__main__':
    main()
