# -*- coding: utf-8 -*-
r"""리컴프(Conker's Bad Fur Day: Reloaded / CBFD-Recompiled) 한글 모드 재료 만들기 (2026-12-05, 하스피 «리컴프용으로»)

  python tools/build_recomp.py   → recomp/mod/patch.bps · recomp/mod/src/krblob.bin · recomp/mod/src/krdata.h
  그다음 sh recomp/mod/build.sh  → recomp/mod/bin/conker_korean.nrm

리컴프는 코드를 미리 번역해 실행 파일에 넣어 두었다(롬의 코드 바이트는 안 씀) →
  · 데이터(대사 블록·메뉴 묶음·도움말)  = 모드 안 patch.bps (런타임이 원본 롬에 적용)
  · 코드(글자 번호 함수 0x15042C40 · 음성 자막) = 모드 C 코드 (recomp/mod/src)
  · 한글 글꼴 뱅크·자막 표 묶음 = 모드 안 데이터 → 첫 호출에 0x80410000 으로 복사(N64 판과 같은 자리)
N64 판(build_wan)과 다른 점:
  · 블록 66 패치(표 읽기 그림자·xoff 부호) 없음 → 모드가 글꼴 표 전역(0x80085990 pix / 0x80085994 meta)을
    뱅크 표로 바꿔 끼운다(그 전역을 읽는 곳은 그리기·폭 재기 4곳뿐이고 둘 다 번호 함수 뒤에 읽음)
  · 선행 바이트 = 널 글리프 meta (w+1=1, h+1=2, xoff 0, yoff 0) → 진행 0 (부호 없는 xoff 그대로 써도 됨)
  · 롬 0x3FC0000 묶음·블록 24/25 자막 자리 패치 없음
"""
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import project
import build_wan as BW
import wanhook as W
import build_kr as K

MOD = os.path.join(project.ROOT, 'recomp', 'mod')


def bps_encode(src, dst):
    """BPS1 — SourceRead / TargetRead 만 (같은 길이 롬)"""
    def num(v):
        out = bytearray()
        while True:
            x = v & 0x7F
            v >>= 7
            if v == 0:
                out.append(0x80 | x); return bytes(out)
            out.append(x); v -= 1
    assert len(src) == len(dst)
    p = bytearray(b'BPS1') + num(len(src)) + num(len(dst)) + num(0)
    i, n = 0, len(dst)
    while i < n:
        j = i
        while j < n and src[j] == dst[j]:
            j += 1
        if j > i:
            p += num(((j - i - 1) << 2) | 0); i = j
            continue
        # 다른 구간: 같은 바이트 16개 미만 틈은 묶어서 TargetRead
        k = i
        while k < n:
            if src[k] != dst[k]:
                k += 1; continue
            g = k
            while g < n and src[g] == dst[g] and g - k < 16:
                g += 1
            if g < n and g - k < 16:
                k = g; continue
            break
        p += num(((k - i - 1) << 2) | 1) + dst[i:k]; i = k
    p += struct.pack('<II', zlib.crc32(src), zlib.crc32(dst))
    p += struct.pack('<I', zlib.crc32(bytes(p)))
    return bytes(p)


def bps_apply(src, patch):
    sys.path.insert(0, os.path.join(project.ROOT, '..', 'banjo-kr-patch', 'tools'))
    import bps
    return bps.apply(src, patch)[0]


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    got = {}

    # 1) 널 글리프 meta → (1, 2, 0, 0)
    orig_make_banks = BW.make_banks

    def make_banks(syls):
        banks, metas = orig_make_banks(syls)
        out = []
        for m, p in banks:
            m = bytearray(m)
            assert m[0:4] == bytes((2, 2, 0xFF, 0)), m[0:4].hex()
            m[0:4] = bytes((1, 2, 0, 0))
            out.append((bytes(m), p))
        return out, metas
    BW.make_banks = make_banks

    # 1-2) ★리컴프(RT64 Modern)에서는 글리프 텍스처의 «첫 행»이 1/3~1/2 깎인다(12-05 하스피 «잘려» — 스샷 실측:
    #      윗행 획 두께 ~3px, 다른 행 4~5px · N64 ares 는 정상). 위치(yoff) 문제가 아니라 텍스처 첫 행 문제라
    #      1px 내리기로는 안 고쳐졌다 → 글리프 맨 위에 «빈 행 하나»를 넣어 깎이는 쪽을 빈 행으로(잉크 위치는 yoff 그대로 → +1 행)
    import numpy as np
    import struct as _st
    import font as fontmod

    def entry(a):
        ys = np.nonzero(a.any(1))[0]
        y0, y1 = int(ys.min()), int(ys.max()) + 1
        sub = np.vstack([np.zeros((1, BW.CELL_W), bool), a[y0:y1, :BW.CELL_W]])
        h = sub.shape[0]
        px = [15 if v else 0 for v in sub.ravel()]
        pl = fontmod.encode_rle(px, BW.CELL_W, h)
        return _st.pack('>BBBBI', BW.CELL_W, h, BW.SYL_XOFF & 0xFF, y0, fontmod.ENTRY_HEADER + len(pl)) + pl
    BW.entry = entry

    # 2) 묶음은 롬이 아니라 모드로 — 내용만 잡아 둔다
    orig_make_blob = W.make_blob

    def make_blob(banks, subs=None):
        b = orig_make_blob(banks, subs)
        got['blob'] = b; got['nbank'] = len(banks)
        return b
    W.make_blob = make_blob

    # 3) 코드 블록(66 렌더러, 24/25 자막 자리) 은 건드리지 않음
    W.patch_block66 = lambda raw, blob_len: raw
    W.patch_sub_site = lambda raw, off: raw

    out_rom = os.path.join(project.ROOT, 'work', 'conker_recomp.z64')
    BW.OUT = out_rom
    argv = sys.argv
    sys.argv = [argv[0]]
    try:
        BW.main()
    finally:
        sys.argv = argv

    orig = project.load_rom()
    rom = bytearray(open(out_rom, 'rb').read())
    # 묶음 자리 원래대로(0xFF) · 코드 블록 원래 바이트로
    blob = got['blob']
    rom[W.BLOB_ROM:W.BLOB_ROM + len(blob)] = orig[W.BLOB_ROM:W.BLOB_ROM + len(blob)]
    import json
    bl = json.load(open(os.path.join(project.ROOT, 'extract', 'blocks.json')))
    import rzip
    code_blocks = [K.B.RENDER_BLOCK] + [bl[k][0] for k, _o in W.SUB_SITES]
    for off in code_blocks:
        u, r = rzip.decode_at(orig, off)
        rom[off:off + u] = orig[off:off + u]
    # 헤더 CRC 는 원본 그대로(리컴프는 안 봄) — 바뀐 곳은 데이터뿐인지 확인
    d = [i for i in range(0, 0x1000) if rom[i] != orig[i]]
    assert not d, '헤더·부트 바뀜'
    open(out_rom, 'wb').write(bytes(rom))

    patch = bps_encode(bytes(orig), bytes(rom))
    assert bps_apply(bytes(orig), patch) == bytes(rom), 'bps 되짚기 실패'
    os.makedirs(os.path.join(MOD, 'src'), exist_ok=True)
    open(os.path.join(MOD, 'patch.bps'), 'wb').write(patch)
    open(os.path.join(MOD, 'src', 'krblob.bin'), 'wb').write(blob)
    with open(os.path.join(MOD, 'src', 'krdata.h'), 'w', encoding='utf-8') as f:
        f.write('// tools/build_recomp.py 가 만든 파일 — 손대지 말 것\n')
        f.write('#define KR_NBANK %d\n#define KR_BLOB_SIZE %d\n' % (got['nbank'], len(blob)))
    nd = sum(1 for a, b in zip(orig, rom) if a != b)
    print('patch.bps %d B (바뀐 바이트 %d) · 묶음 %d B · 뱅크 %d' % (len(patch), nd, len(blob), got['nbank']))


if __name__ == '__main__':
    main()
