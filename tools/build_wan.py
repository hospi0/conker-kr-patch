# -*- coding: utf-8 -*-
r"""완성형 한글 빌드 (2026-12-05, 하스피 «콩커 배드퍼데이 완성형으로»)  — 자모 조합판(build_kr.py)을 대신한다

  python tools/build_wan.py [--check] → work/conker_wan.z64 (CRC 는 tools/n64crc.py 로 따로)
  ★확장팩(8 MB) 필수 — 한글 그림·훅 코드가 0x80410000~ 에 산다 (tools/wanhook.py)

바뀌는 것 (원본 롬 기준, 겹침·범위 밖 변경 0 검산):
  · 블록 66(렌더러): 글자 번호 함수 앞 토막 + 표 읽는 네 곳 그림자 + xoff 부호 3곳
  · 대사 블록들: 번역문을 «선행 0xC0+뱅크 · 후행» 2바이트 음절로, 남는 자리는 선행 0xC0 반복(폭 0)
  · 비압축 도움말 5쪽
  · 롬 0x3FC0000(원래 0xFF 빈자리): 묶음 = 머리·RAM 코드·뱅크별 meta/pix(게임 로더 결과와 같은 꼴, glyphload)
  ★영문 글꼴·문자표·서술자는 원본 그대로 — 영문 대사·숫자·부호는 원래 글리프로 나온다
글꼴: 물마루 12px(OFL) 완성형 — 원래 자모판과 같은 계열, 칸 12, xoff +1 → 음절 진행 13(자모판과 같음)
"""
import collections
import re
import json
import os
import struct
import sys
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import project
import rzip
import font as fontmod
import glyphload
import wanhook as W
import bubble
import build_kr as K

FONT = 'C:/claude/utils/font/Mulmaru/Mulmaru.ttf'
CELL_W = 12
SYL_XOFF = 1
PAD = W.LEAD0                     # 채움 = 선행 단독(널, 폭 0)
OUT = os.path.join(project.ROOT, 'work', 'conker_wan.z64')


# --- 글리프 ---
def render(chars):
    from PIL import Image, ImageDraw, ImageFont
    f = ImageFont.truetype(FONT, 12)
    out = {}
    for ch in chars:
        im = Image.new('L', (16, 16))
        ImageDraw.Draw(im).text((0, 0), ch, font=f, fill=255)
        a = np.asarray(im) > 127
        assert a.any() and not a[:, CELL_W:].any() and not a[11:].any(), '물마루 %r 가 칸(12×11) 밖' % ch
        out[ch] = a
    return out


def entry(a):
    """잉크 행만 잘라 글리프 항목 (w=12, xoff +1, yoff = 잉크 윗줄)"""
    ys = np.nonzero(a.any(1))[0]
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    sub = a[y0:y1, :CELL_W]
    px = [15 if v else 0 for v in sub.ravel()]
    pl = fontmod.encode_rle(px, CELL_W, y1 - y0)
    return struct.pack('>BBBBI', CELL_W, y1 - y0, SYL_XOFF & 0xFF, y0, fontmod.ENTRY_HEADER + len(pl)) + pl


def null_entry():
    pl = fontmod.encode_rle([0], 1, 1)
    return struct.pack('>BBBBI', 1, 1, 0xFF, 0, fontmod.ENTRY_HEADER + len(pl)) + pl


def make_banks(syls):
    g = render(syls)
    nb = -(-len(syls) // len(W.TRAILS))
    banks = []
    metas = {}                               # 음절 → (w+1, h+1, xoff, yoff)  — 폭 재기용
    for b in range(nb):
        pix = bytearray(W.PIX_STRIDE); meta = bytearray(W.META_STRIDE)
        glyphload.load(null_entry(), 0, pix, meta)
        for k, t in enumerate(W.TRAILS):
            i = b * len(W.TRAILS) + k
            if i >= len(syls):
                break
            slot = t - 0x20
            glyphload.load(entry(g[syls[i]]), slot, pix, meta)
            metas[syls[i]] = tuple(meta[slot * 4:slot * 4 + 4])
        banks.append((bytes(meta), bytes(pix)))
    return banks, metas


STAFF_ROLL = 0x3F8B378
MENU_BLOCKS = {'10463': 0x3F8AB60, '10464': 0x3F8B100, '10465': 0x3F8B180}   # 10466 스태프 롤은 손대지 않음(하스피)


def load_menu():
    import io
    rows = collections.defaultdict(list)
    for ln in io.open(os.path.join(project.ROOT, 'data', 'menu_kr.tsv'), encoding='utf-8').read().splitlines()[1:]:
        f = ln.split('	')
        if len(f) < 4 or not f[3] or f[3] == f[2]:
            continue
        rows[MENU_BLOCKS[f[0]]].append((int(f[1], 16), f[2], f[3]))
    return rows


PUNCT_SP = re.compile('([,.!?;:…~]) +(?=\\S)')
TAB, NL, BSN = chr(9), chr(10), chr(92) + 'n'


def strip_punct_space(ko):
    """★전프로젝트 규칙: 문장부호 뒤 공백은 빌더에서 지운다(줄 머리 정렬 공백은 그대로) — 바꾼 줄 work/review/punct_space_log.tsv"""
    out, log = {}, []
    for i, t in ko.items():
        n = PUNCT_SP.sub(lambda m: m.group(1), t)
        if n != t:
            log.append(TAB.join((str(i), t.replace(NL, BSN), n.replace(NL, BSN))))
        out[i] = n
    os.makedirs(os.path.join(project.ROOT, 'work', 'review'), exist_ok=True)
    with open(os.path.join(project.ROOT, 'work', 'review', 'punct_space_log.tsv'), 'w', encoding='utf-8') as f:
        f.write(NL.join(log) + NL)
    print('부호 뒤 공백 지움 %d줄' % len(log))
    return out


SUB_MAX_W = 300                   # 음성 자막 한 줄 최대 폭(화면 320, 실기 보고 조정)


def load_voice_subs():
    """data/voice_subs.tsv: 번호 · 시작초 · 끝초 · 원문 · 번역(빈 칸 = 안 넣음, \n = 줄바꿈)"""
    import io
    p = os.path.join(project.ROOT, 'data', 'voice_subs.tsv')
    out = collections.defaultdict(list)
    if not os.path.exists(p):
        return out
    for ln in io.open(p, encoding='utf-8').read().splitlines()[1:]:
        f = ln.split(chr(9))
        if len(f) < 5 or not f[4].strip():
            continue
        out[int(f[0])].append((float(f[1]), float(f[2]), f[4].replace(chr(92) + 'n', chr(10))))
    return out


# --- 인코딩·폭 ---
class Enc:
    def __init__(self, syls, metas, m_orig):
        self.code = {s: W.code_for(i) for i, s in enumerate(syls)}
        self.metas = metas
        self.m = m_orig
        self.trail_meta = {}
        for s, (l, t) in self.code.items():
            self.trail_meta[(l, t)] = metas[s]

    def encode(self, text):
        out = bytearray()
        for ch in text:
            cp = ord(ch)
            if 0xAC00 <= cp <= 0xD7A3:
                if ch not in self.code:
                    raise ValueError('글리프 없는 음절 %r' % ch)
                out += bytes(self.code[ch])
            elif ch in '\n ':
                out.append(cp)
            elif 0xA1 <= cp <= 0xBF and cp not in (0xBD, 0xBF):
                out.append(cp)                                   # 버튼 아이콘 토큰
            elif cp < 0x80:
                f = cp - 0x20 if 0x61 <= cp <= 0x7A else cp
                if f not in self.m.by_code:
                    raise ValueError('영문 글꼴에 없는 문자 %r' % ch)
                out.append(cp)
            else:
                raise ValueError('인코딩 불가 문자 %r' % ch)
        return bytes(out)

    def decode(self, data):
        """훅과 같은 규칙으로 되읽기 (선행 단독 = 채움, 버림)"""
        back = {v: k for k, v in self.code.items()}
        out, i = [], 0
        while i < len(data):
            b = data[i]
            if W.LEAD0 <= b < W.LEAD0 + W.MAX_BANK:
                if i + 1 < len(data) and 0x21 <= data[i + 1] <= 0x7F:
                    out.append(back[(b, data[i + 1])]); i += 2; continue
                i += 1; continue
            out.append(chr(b)); i += 1
        return ''.join(out)

    def measure(self, data, token_width=0):
        """bubble.measure 와 같은 규칙 + 훅 (선행 = 널 폭 0, 바로 뒤 0x21~0x7F = 음절)"""
        pen = maxw = line_h = total_h = 0
        lines = []
        i, n, last = 0, len(data), -9
        while i < n:
            b = data[i]
            if b == 0x00:
                break
            if b == 0xBC:
                i += 2; continue
            if last == i - 1 and 0x21 <= b <= 0x7F:
                w1, h1, xo, yo = self.trail_meta[(data[i - 1], b)]
                pen += w1 + xo - 1; line_h = max(line_h, yo + h1); last = -9; i += 1; continue
            if W.LEAD0 <= b < W.LEAD0 + W.MAX_BANK:
                last = i; line_h = max(line_h, 2); i += 1; continue        # 널 (w1 2, xoff −1 → 0)
            v = self.m.lookup(b)
            if v == 0x60:
                pen += bubble.SPACE_ADV; line_h = max(line_h, bubble.MIN_LINE_H); i += 1; continue
            if 0xA1 <= v < 0xA8:
                i += 1; continue
            if v >= 0xA8:
                pen += token_width; i += 1; continue
            if b == 0x0A:
                maxw = max(maxw, pen); lines.append(pen); pen = 0
                line_h = max(line_h, bubble.MIN_LINE_H); total_h += line_h; line_h = 0; i += 1; continue
            w1, h1, xo, yo = self.m.meta[v]
            pen += self.m.advance(v); line_h = max(line_h, yo + h1); i += 1
        maxw = max(maxw, pen); lines.append(pen); total_h += max(line_h, bubble.MIN_LINE_H)
        return maxw, total_h, lines


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    orig = project.load_rom()
    rom = bytearray(orig)
    plan = []
    m_orig = bubble.Metrics.from_rom(orig)

    strings, msgs, ko, tfiles = K.load_trans()
    skip_rom = {STAFF_ROLL} | set(MENU_BLOCKS.values())
    ko = {s['id']: ko[s['id']] for s in strings if s['id'] in ko and s['rom'] not in skip_rom}
    ko = strip_punct_space(ko)
    cnt = collections.Counter(c for t in ko.values() for c in t if 0xAC00 <= ord(c) <= 0xD7A3)
    menu = load_menu()
    for rows in menu.values():
        for _o, _en, t in rows:
            cnt.update(c for c in t if 0xAC00 <= ord(c) <= 0xD7A3)
    for _o, _n, t in K.HELP_PAGES:
        cnt.update(c for c in t if 0xAC00 <= ord(c) <= 0xD7A3)
    vsubs = load_voice_subs()
    for rows in vsubs.values():
        for _s, _e, t in rows:
            cnt.update(c for c in t if 0xAC00 <= ord(c) <= 0xD7A3)
    syls = sorted(cnt, key=lambda c: (-cnt[c], c))           # 많이 쓰는 음절부터 (뱅크 0)
    banks, metas = make_banks(syls)
    enc = Enc(syls, metas, m_orig)
    print('번역 파일 %d개 · 자막 %d개 · 음절 %d종(%d회) → 뱅크 %d' % (len(tfiles), len(ko), len(syls), sum(cnt.values()), len(banks)))
    sub_bytes = {}
    for k, rows in vsubs.items():
        sub_bytes[k] = []
        for st, en, t in rows:
            b = enc.encode(t)
            assert enc.decode(b) == t
            assert b'#' not in b and b'%' not in b, '자막에 서식 문자(# %%): %r' % t     # printXY 서식 함수가 먹는다
            w = enc.measure(b)[0]
            assert w <= SUB_MAX_W, '자막 폭 %d > %d: %r' % (w, SUB_MAX_W, t)
            sub_bytes[k].append((st, en, b))
    blob = W.make_blob(banks, sub_bytes)
    print('음성 자막 %d개 파일 · %d줄' % (len(sub_bytes), sum(len(v) for v in sub_bytes.values())))
    assert orig[W.BLOB_ROM:W.BLOB_ROM + len(blob)] == b'\xff' * len(blob), '롬 빈자리가 0xFF 가 아님'
    plan.append((W.BLOB_ROM, orig[W.BLOB_ROM:W.BLOB_ROM + len(blob)], blob, '한글 묶음 %d B' % len(blob)))

    blk_used, blk_raw = {}, {}

    def get_raw(off):
        if off not in blk_raw:
            u, r = rzip.decode_at(orig, off)
            blk_used[off] = u; blk_raw[off] = bytearray(r)
        return blk_raw[off]

    m66 = get_raw(K.B.RENDER_BLOCK)
    m66[:] = W.patch_block66(bytes(m66), len(blob))
    if sub_bytes:
        bl = json.load(open(os.path.join(project.ROOT, 'extract', 'blocks.json')))
        for k, off in W.SUB_SITES:
            mk = get_raw(bl[k][0])
            mk[:] = W.patch_sub_site(bytes(mk), off)

    # --- 대사 (build_kr 와 같은 메시지 단위 규칙) ---
    # ★추출이 악센트 글자(0xEA ê 등)에서 자막을 끊은 곳: 뒤 틈에 구분자가 없고 영문 조각이 남아 있으면
    #   그 조각까지 이 자막 자리로 쓴다(틈 영문이 화면에 남지 않게 — msg 762 «tête-à-tête»).
    #   틈이 기호뿐이면(«TM & @ 2001» 의 @=©) 그대로 둔다.
    by_rom = collections.defaultdict(list)
    for st in strings:
        by_rom[st['rom']].append(st['off'])
    for v in by_rom.values():
        v.sort()
    import bisect

    def region_end(r):
        e = r['off'] + r['bytes']
        raw = get_raw(r['rom'])
        if raw[e] in (0x00, 0xBD):
            return e
        offs = by_rom[r['rom']]
        k = bisect.bisect_right(offs, r['off'])
        nxt = offs[k] if k < len(offs) else e
        gap = bytes(raw[e:nxt])
        if 0 in gap or 0xBD in gap or not any(0x41 <= (c & 0xDF) <= 0x5A or c >= 0xC0 for c in gap):
            return e
        return nxt

    def place(buf, n, after):
        """buf 를 n 바이트로 채움. 채움(선행 단독)은 뒤가 0x21~0x7F 면 후행으로 읽히므로 자리를 고른다."""
        k = n - len(buf)
        if k == 0:
            return bytes(buf)
        if after in (0x00, 0xBD):
            return bytes(buf) + bytes([PAD]) * k
        for j, c in enumerate(buf):                      # 첫 구분자 앞
            if c in (0x00, 0xBD):
                return bytes(buf[:j]) + bytes([PAD]) * k + bytes(buf[j:])
        if buf and W.LEAD0 <= buf[0] < W.LEAD0 + W.MAX_BANK:   # 한글로 시작 → 앞에
            return bytes([PAD]) * k + bytes(buf)
        raise ValueError('채움 자리 없음 (뒤 %02X, 앞이 영문)' % after)

    by_block = collections.defaultdict(list)
    skipped = []
    n_msg = n_sub = 0
    for msg in msgs:
        # ★스태프 롤(10466)은 하스피 «놔두라» — 넣지 않는다 · 메뉴 세 묶음은 data/menu_kr.tsv 로만
        if msg[0]['rom'] in (STAFF_ROLL,) + tuple(MENU_BLOCKS.values()):
            continue
        ids = [r['id'] for r in msg]
        if not any(i in ko for i in ids):
            continue
        if not all(i in ko for i in ids):
            rest = [r for r in msg if r['id'] not in ko]
            if not all(t.isupper() and ' ' not in t and len(t) >= 8 for t in (r['text'] for r in rest)):
                skipped.append((msg[0]['msg'], '부분번역 (%d/%d)' % (sum(1 for i in ids if i in ko), len(ids))))
                continue
            msg = [r for r in msg if r['id'] in ko]
        limit = msg[0]['msg_wmax']
        encd, bad = [], None
        for r in msg:
            try:
                b = enc.encode(ko[r['id']])
                assert enc.decode(b) == ko[r['id']], '되읽기 다름 id %d' % r['id']
            except ValueError as ex:
                bad = 'id %d: %s' % (r['id'], ex); break
            w = enc.measure(b)[0]
            if w > limit:
                bad = 'id %d: 폭 %d > 한도 %d' % (r['id'], w, limit); break
            encd.append((r, b, region_end(r)))
        if bad:
            skipped.append((msg[0]['msg'], bad)); continue
        raw = get_raw(msg[0]['rom'])
        need = any(len(b) > e - r['off'] for r, b, e in encd)
        same_blk = len(set(r['rom'] for r in msg)) == 1
        contig = all(msg[i + 1]['off'] == encd[i][2] + 1 for i in range(len(msg) - 1))
        try:
            if need and same_blk and contig and sum(len(b) for _, b, _e in encd) + len(msg) - 1 <= encd[-1][2] - msg[0]['off']:
                s0, s1 = msg[0]['off'], encd[-1][2]
                buf = bytearray()
                for i, (r, b, e) in enumerate(encd):
                    buf += b
                    if i < len(encd) - 1:
                        buf.append(raw[e])
                by_block[msg[0]['rom']].append((s0, bytes(raw[s0:s1]), place(buf, s1 - s0, raw[s1])))
                n_msg += 1; n_sub += len(encd); continue
            for r, b, e in encd:
                if len(b) > e - r['off']:
                    raise ValueError('id %d: %d B > %d B (재분배 불가)' % (r['id'], len(b), e - r['off']))
            for r, b, e in encd:
                by_block[r['rom']].append((r['off'], bytes(raw[r['off']:e]), place(b, e - r['off'], raw[e])))
        except ValueError as ex:
            skipped.append((msg[0]['msg'], str(ex))); continue
        n_msg += 1; n_sub += len(encd)
    print('삽입: 메시지 %d개 / 자막 %d개, %d블록' % (n_msg, n_sub, len(by_block)))
    if skipped:
        print('건너뛴 메시지 %d개 (통째로 영문 유지):' % len(skipped))
        for mid, why in skipped[:30]:
            print('   msg %-5d %s' % (mid, why))
    for off in sorted(by_block):
        mT = get_raw(off)
        for o, ob, kr in sorted(by_block[off]):
            assert bytes(mT[o:o + len(ob)]) == ob, '원문 불일치 블록 %08X +0x%X' % (off, o)
            assert len(kr) == len(ob)
            mT[o:o + len(ob)] = kr
        # ★다 넣은 뒤 검산: 선행(0xC0~)으로 끝나는 자리 바로 뒤가 0x21~0x7F 면 후행으로 읽혀 글자가 바뀐다
        for o, ob, kr in by_block[off]:
            if W.LEAD0 <= kr[-1] < W.LEAD0 + W.MAX_BANK:
                assert not 0x21 <= mT[o + len(kr)] <= 0x7F, '채움 뒤 %02X (블록 %08X +0x%X)' % (mT[o + len(kr)], off, o)

    # --- 메뉴·일시정지·장면 이름 묶음 (롬 끝 컨테이너, 대사 코퍼스 밖) ---
    # ★게임이 읽을 때 «0 건너뛰며 다음 문자열» 로 고정 칸 수 포인터 표를 만든다(블록 486 0x151E6BA4)
    #   → 순서·개수만 지키면 길이는 바뀌어도 된다. 문자열 사이 0 하나, 끝은 원래 풀린 길이까지 0.
    for rom_off, rows in sorted(menu.items()):
        raw = get_raw(rom_off)
        segs = [(m.start(), m.group()) for m in re.finditer(rb'[^\x00]+', bytes(raw))]
        tr = {o: (en, t) for o, en, t in rows}
        out = bytearray()
        for o, sgm in segs:
            if o in tr:
                en, t = tr.pop(o)
                assert sgm.decode('latin-1') == en, '메뉴 원문 다름 %X +%X %r %r' % (rom_off, o, sgm, en)
                b = enc.encode(t)
                assert enc.decode(b) == t
                out += b
            else:
                out += sgm
            out.append(0)
        assert not tr, '메뉴 자리 못 찾음 %s' % list(tr)
        assert len(out) <= len(raw), '메뉴 묶음 %X 커짐 %d > %d' % (rom_off, len(out), len(raw))
        raw[:] = bytes(out.ljust(len(raw), b'\x00'))
        n2 = len(re.findall(rb'[^\x00]+', bytes(raw)))
        assert n2 == len(segs), '문자열 개수 바뀜'
    print('메뉴 묶음 %d개 · %d줄' % (len(menu), sum(len(v) for v in menu.values())))

    # --- 비압축 도움말 ---
    for off, n, t in K.HELP_PAGES:
        ob = orig[off:off + n]
        kr = enc.encode(t)
        assert len(kr) <= n, '도움말 %X %d > %d B' % (off, len(kr), n)
        kr += bytes([PAD]) * (n - len(kr))
        assert not 0x21 <= orig[off + n] <= 0x7F, '도움말 채움 뒤 %02X' % orig[off + n]
        wo = bubble.measure(ob, m_orig)[0]; wn = enc.measure(kr)[0]
        assert wn <= wo, '도움말 폭 %d > %d' % (wn, wo)
        plan.append((off, ob, kr, '도움말'))

    # --- 블록 재압축 ---
    for off in sorted(blk_raw):
        mT = bytes(blk_raw[off]); u = blk_used[off]
        bT = rzip.deflate_raw(mT)
        assert zlib.decompressobj(-15).decompress(bT) == mT
        assert len(bT) <= u - 4, '블록 %08X 재압축 %d > %d' % (off, len(bT), u - 4)
        nb = (struct.pack('>I', len(mT)) + bT).ljust(u, b'\0')
        plan.append((off, orig[off:off + u], nb, '렌더러' if off == K.B.RENDER_BLOCK else '대사 %d' % len(by_block.get(off, []))))

    # --- 적용 + 겹침·범위 밖 검산 ---
    spans = sorted((a, a + len(n)) for a, _e, n, _d in plan)
    assert all(spans[i][1] <= spans[i + 1][0] for i in range(len(spans) - 1)), '변경 구간 겹침'
    for a, e, n, d in plan:
        assert orig[a:a + len(e)] == e and len(n) == len(e)
        rom[a:a + len(n)] = n
    covered = np.zeros(len(orig), bool)
    for a, b in spans:
        covered[a:b] = True
    diff = np.frombuffer(bytes(rom), np.uint8) != np.frombuffer(orig, np.uint8)
    assert not (diff & ~covered).any(), '계획 밖 변경'
    print('변경 %d건 · 바뀐 바이트 %d' % (len(plan), int(diff.sum())))
    if '--check' in sys.argv:
        print('검사만 (롬 안 씀)'); return
    open(OUT, 'wb').write(bytes(rom))
    json.dump({'syllables': syls}, open(os.path.join(project.ROOT, 'work', 'wan_codes.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    print('->', OUT, '(CRC 전)')


if __name__ == '__main__':
    main()
