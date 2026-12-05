# -*- coding: utf-8 -*-
r"""번역 전수 점검(2026-12-05, 하스피 «전체적인 번역 점검해») — 보고만, 고치지 않는다.
  C:/claude/utils/kiwi-venv/Scripts/python tools/qa.py [--test]
  대상: 대사(trans/번역완) + data/menu_kr.tsv + data/voice_subs.tsv
  결과: work/review/qa_<항목>.tsv + 요약 출력
  항목: 미번역 · 남은 영문 · 토큰(삐 소리·버튼 기호 등 비ASCII) · 부호 뒤 공백 · 줄 수 · 줄 머리 부호/조사 · 조사 받침 · 붙여 쓴 띄어쓰기 · 같은 원문 다른 번역
  --test = 일부러 틀린 예를 심어 조사·띄어쓰기·토큰 검출률 확인"""
import collections
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding='utf-8')
OUT = os.path.join(ROOT, 'work', 'review')

PUNCT = ',.!?;:…~'
SAFE = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 \n\t.,!?;:'\"-()&/+*…~")


def tokens(t):
    return ''.join(c for c in t if c not in SAFE and not ('가' <= c <= '힣'))


def jong(ch):
    return (ord(ch) - 0xAC00) % 28 if '가' <= ch <= '힣' else None


Z = {'은': 1, '는': 0, '을': 1, '를': 0, '과': 1, '와': 0, '이': 1, '가': 0, '이랑': 1, '랑': 0, '이나': 1,
     '이란': 1, '란': 0, '이라는': 1, '라는': 0, '이라고': 1, '라고': 0, '이라면': 1, '라면': 0, '이라도': 1, '라도': 0,
     '이야': 1, '야': 0, '이에요': 1, '예요': 0, '이었': 1, '였': 0}
RO = {'으로': 1, '으로는': 1, '으로도': 1, '으로만': 1, '로': 0, '로는': 0, '로도': 0, '로만': 0}


def josa_bad(n, j):
    b = jong(n[-1])
    if b is None:
        return False
    if j in RO:
        return (b in (0, 8)) if RO[j] else (b not in (0, 8))
    if j.startswith('이') and len(j) > 1 and n.endswith('이'):
        return False
    return bool(b) != bool(Z[j])


def load():
    import build_kr as K
    strings, msgs, ko, files = K.load_trans()
    rows = []                                           # (출처, id, 원문, 번역)
    for s in strings:
        rows.append(('대사', s['id'], s['text'], ko.get(s['id']), s))
    for ln in io.open(os.path.join(ROOT, 'data', 'menu_kr.tsv'), encoding='utf-8').read().splitlines()[1:]:
        f = ln.split('\t')
        if len(f) >= 4:
            rows.append(('메뉴', f[0] + '+' + f[1], f[2], f[3], None))
    for ln in io.open(os.path.join(ROOT, 'data', 'voice_subs.tsv'), encoding='utf-8').read().splitlines()[1:]:
        f = ln.split('\t')
        if len(f) >= 5:
            rows.append(('음성', f[0] + '@' + f[1], f[3], f[4], None))
    return rows


def main():
    from kiwipiepy import Kiwi
    import build_wan as BW
    kw = Kiwi()
    for w in '컨커 베리 로던트 테디즈 프랭키 버디 그렉 마빈 주가 팽지 배츄라 하인리히 배리 우가 랩터'.split():
        kw.add_user_word(w, 'NNP', 0)
    test = '--test' in sys.argv
    rows = load()
    skip_rom = {BW.STAFF_ROLL} | set(BW.MENU_BLOCKS.values())
    if test:
        seed = [('t', 900000 + i, e, k, None) for i, (e, k) in enumerate([
            ('a', '컨커은 간다'), ('a', '베리를와 우유'), ('a', '돈를 줘'), ('a', '집으로 간다로'), ('a', '탁자가 있어요'),
            ('a', '우유을 쏟았어'), ('a', '탱크로 가자'), ('a', '벌집으로 가'), ('a', '그 사람가 왔다'), ('a', '똥이랑 우유와'),
            ('a', '나는집에간다'), ('a', '너를보고싶어'), ('a ¦¢²¡', '삐 소리'), ('a ®', '버튼')])]
        rows += seed
    R = collections.defaultdict(list)
    for src, i, en, k, s in rows:
        if s is not None and s['rom'] in skip_rom:
            continue
        if not k:
            if re.search('[A-Za-z]{2,}', en):
                R['미번역'].append((src, i, en, ''))
            continue
        flat = k.replace('\n', ' ')
        if re.search('[A-Za-z]{2,}', k):
            R['남은영문'].append((src, i, en, k))
        if tokens(en) != tokens(k):
            R['토큰'].append((src, i, en, k, repr(tokens(en)), repr(tokens(k))))
        if re.search('[%s] +\\S' % re.escape(PUNCT), k):
            R['부호뒤공백'].append((src, i, en, k))
        el, kl = en.strip('\n').split('\n'), k.split('\n')
        if src == '대사' and len(kl) > len(el):
            R['줄수'].append((src, i, en, k, '%d→%d' % (len(el), len(kl))))
        for ln in kl[1:]:
            t = ln.strip()
            if t and (t[0] in PUNCT or re.fullmatch('(은|는|이|가|을|를|와|과|도|의|에|로|으로|에게|한테)[,.!?]*', t)):
                R['줄머리'].append((src, i, en, k))
                break
        # 조사 받침
        for m in re.finditer(r'([가-힣]+?)(%s)(?=[\s,.!?…~]|$)' % '|'.join(sorted(list(Z) + list(RO), key=len, reverse=True)), flat):
            n, j = m.group(1), m.group(2)
            if not josa_bad(n, j):
                continue
            toks = kw.tokenize(n)
            if toks and toks[-1].tag.startswith(('NN', 'NP', 'NR', 'SL', 'XSN')) and toks[-1].start + toks[-1].len == len(n):
                R['조사'].append((src, i, en, k, m.group(0)))
        # 붙여 쓴 띄어쓰기 (조사·어미 바로 뒤 실질 형태소)
        for seg in re.finditer(r'[가-힣]+', flat):
            w = seg.group(0)
            if len(w) < 4:
                continue
            toks = kw.tokenize(w)
            for a, b in zip(toks, toks[1:]):
                ok = ((a.tag.startswith('J') or a.tag in ('EC', 'EF')) and b.tag.startswith(('NN', 'NP', 'VV', 'VA', 'MA', 'MM'))
                      and b.form not in ('하', '되', '시', '거', '것', '수', '줄', '때'))
                if ok:
                    R['띄어쓰기'].append((src, i, en, k, w))
                    break
    # 같은 원문 다른 번역 (짧은 줄)
    g = collections.defaultdict(set)
    for src, i, en, k, s in rows:
        if k and len(en.split()) <= 4:
            g[re.sub(r'[^a-z ]', '', ' '.join(en.lower().split()))].add(re.sub(r'[\s,.!?…~]', '', k))
    for e, ks in sorted(g.items()):
        if len(ks) > 1 and e:
            R['같은원문'].append(('', '', e, ' / '.join(sorted(ks))))
    os.makedirs(OUT, exist_ok=True)
    for name, lst in R.items():
        if test:
            continue
        with io.open(os.path.join(OUT, 'qa_%s.tsv' % name), 'w', encoding='utf-8') as f:
            for r in lst:
                f.write('\t'.join(str(x).replace('\n', '\\n') for x in r) + '\n')
    if test:
        for name in ('조사', '띄어쓰기', '토큰'):
            hit = [r for r in R[name] if isinstance(r[1], int) and r[1] >= 900000]
            print(name, '심은 것 검출', len(hit), [r[3] for r in hit])
        return
    for name in ('미번역', '남은영문', '토큰', '부호뒤공백', '줄수', '줄머리', '조사', '띄어쓰기', '같은원문'):
        print('%-6s %4d' % (name, len(R[name])))


if __name__ == '__main__':
    main()
