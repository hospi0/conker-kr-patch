# -*- coding: utf-8 -*-
"""번역 손 고침 적용(2026-12-05 점검) — data/fix_ko.tsv(id · 새 번역, \\n = 줄바꿈)를 trans/번역완 JSON 에 넣고
  바꾼 줄을 work/review/fix_log.tsv 에 (파일·id·옛·새) 남긴다. 고치기 전 파일은 work/review/bak_fix_<파일> 로 한 번만 백업.
  python tools/apply_fix.py"""
import glob
import io
import json
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    fix = {}
    for ln in io.open(os.path.join(ROOT, 'data', 'fix_ko.tsv'), encoding='utf-8').read().splitlines()[1:]:
        if not ln.strip():
            continue
        i, k = ln.split('\t')[:2]
        fix[int(i)] = k.replace(chr(92) + 'n', chr(10))
    log = []
    done = set()
    for p in sorted(glob.glob(os.path.join(ROOT, 'trans', '번역완', '*.json'))):
        d = json.load(io.open(p, encoding='utf-8'))
        ch = False
        for m in d['messages']:
            for s in m['subs']:
                if s['id'] in fix:
                    done.add(s['id'])
                    if s.get('ko') != fix[s['id']]:
                        log.append((os.path.basename(p), s['id'], s.get('ko', ''), fix[s['id']]))
                        s['ko'] = fix[s['id']]
                        ch = True
        if ch:
            bk = os.path.join(ROOT, 'work', 'review', 'bak_fix_' + os.path.basename(p))
            if not os.path.exists(bk):
                shutil.copy(p, bk)
            io.open(p, 'w', encoding='utf-8', newline='\n').write(json.dumps(d, ensure_ascii=False, indent=1) + '\n')
    miss = set(fix) - done
    assert not miss, '없는 id %s' % sorted(miss)
    with io.open(os.path.join(ROOT, 'work', 'review', 'fix_log.tsv'), 'a', encoding='utf-8') as f:
        for r in log:
            f.write('\t'.join(str(x).replace('\n', '\\n') for x in r) + '\n')
    print('고친 줄', len(log))


if __name__ == '__main__':
    main()
