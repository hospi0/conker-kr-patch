# -*- coding: utf-8 -*-
"""블록 21 글꼴 부팅 로더(0x15015A38) 파이썬 재현 — 글리프 항목 → meta 4 B + pix 224 B 칸
  meta = (w+1, h+1, xoff, yoff) · pix = I8(값 상위 니블), 행 간격 (w+1+7)&~7, 홀수 행 xor 4(TMEM 교차),
  0 행·0 열 = 테두리 0, 데이터 행 1..h, 마지막 행 h+1 은 게임 로더가 안 씀(우리는 0)
  검산: 스테이트 RAM(0x800C68B0 pix / 0x800CBBD0 meta)과 95칸 전부 일치해야 함 (python tools/glyphload.py)"""
import struct

SLOT = 224


def load(e, slot=0, pix=None, meta=None):
    w, h, xo, yo = e[0], e[1], e[2], e[3]
    W, H = (w + 1) & 255, (h + 1) & 255
    st = (W + 7) & ~7
    if pix is None:
        pix = bytearray(SLOT); meta = bytearray(4); slot = 0
    meta[slot * 4:slot * 4 + 4] = bytes((W, H, xo, yo))
    b = slot * SLOT
    for x in range(W):
        pix[b + x] = 0
    p = 8
    for row in range(1, H + 1):
        sw = 4 if row & 1 else 0
        x = 0
        if row < H:
            while x < W:
                if x == 0:
                    pix[b + row * st + sw] = 0; x = 1; continue
                a = e[p]; p += 1; n = (a & 15) + 1; v = a & 0xF0
                for i in range(n):
                    pix[b + row * st + ((x + i) ^ sw)] = v
                x += n
        for xx in range(x, st):
            pix[b + row * st + (xx ^ sw)] = 0
    return pix, meta


def _selftest():
    rom = open('work/conker_kr.z64', 'rb').read()
    r = open('work/chapters_rdram.bin', 'rb').read()
    s, _ = struct.unpack_from('>II', r, 0x82F80)
    pix = bytearray(95 * SLOT); meta = bytearray(380); p = s
    for slot in range(95):
        load(rom[p:], slot, pix, meta); p += struct.unpack_from('>I', rom, p + 4)[0]
    rp = r[0xC68B0:0xC68B0 + 95 * SLOT]; rm = r[0xCBBD0:0xCBBD0 + 380]
    # 마지막 행(h+1) 뒤는 로더가 안 씀(앞 내용 남음, 화면에 안 나옴) → 0..h 행만 대조
    def n(i): return (meta[i * 4 + 1]) * ((meta[i * 4] + 7) & ~7)
    bad = [i for i in range(95) if rp[i * SLOT:i * SLOT + n(i)] != pix[i * SLOT:i * SLOT + n(i)]]
    print('meta 일치', rm == bytes(meta), '/ pix 다른 칸', bad)
    return rm == bytes(meta) and not bad


if __name__ == '__main__':
    _selftest()
