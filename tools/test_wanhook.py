# -*- coding: utf-8 -*-
"""완성형 훅 흉내기 검산 (unicorn MIPS32 BE, kseg0 = 물리 0~8 MB 로 봄)
  ① 앞 토막: 첫 호출에만 DMA(롬·램·길이·1) 한 번 · t5/a3/t7/s*/sp 보존 · 뒤 호출은 DMA 없음
  ② 0x00~0xFF 중 선행 범위 밖 모든 바이트 × 두 호출처: v0 = 원래 함수 v0 · 그림자 = 원래 표
  ③ 선행+후행 쌍 (모든 뱅크 × 모든 후행): 선행 v0 = 0·그림자 = 뱅크 표 / 후행 v0 = 칸 번호
  ④ 선행 바로 뒤가 아닌 후행 모양 바이트 = 라틴 처리 · 선행 뒤 다른 호출처 포인터 = 라틴
  ⑤ 원래 함수가 안 건드린 레지스터(t5·a3·s0~s7·sp·gp·fp) 전부 그대로
python tools/test_wanhook.py"""
import json
import os
import struct
import sys

from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_MODE_BIG_ENDIAN, UC_HOOK_CODE
from unicorn.mips_const import *

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import wanhook as W
import charmap as C
import rzip

ROM = "C:/claude/roms/n64/Conker's Bad Fur Day (USA).z64"
REG = {n: getattr(sys.modules['unicorn.mips_const'], 'UC_MIPS_REG_' + n.upper()) for n in
       'zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 gp sp fp ra'.split()}
KEEP = 't5 a3 s0 s1 s2 s3 s4 s5 s6 s7 gp sp fp'.split()


def machine(blk66, ram, blob=None):
    u = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 | UC_MODE_BIG_ENDIAN)
    u.mem_map(0, 0x800000); u.mem_write(0, bytes(ram))
    u.mem_map(0x15041000, 0x2000); u.mem_write(0x15042000, blk66)
    u.mem_map(0x10004000, 0x1000); u.mem_write(0x10004514, struct.pack('>II', 0x03E00008, 0))
    u.mem_map(0x7F000000, 0x1000)
    u.dma = []
    if blob is not None:
        def hk(uc, addr, size, _):
            a = [uc.reg_read(REG[r]) for r in ('a0', 'a1', 'a2', 'a3')]
            uc.dma.append(tuple(a))
            assert a[1] & 0x1FFFFFFF == 0x410000
            uc.mem_write(a[1] & 0x1FFFFFFF, blob[:a[2]])
            for r in ('t0', 't1', 't2', 't3', 't4', 't5', 't6', 't7', 't8', 't9', 'a0', 'a1', 'a2', 'a3', 'v0', 'v1', 'at'):
                uc.reg_write(REG[r], 0xDEAD0000 | REG[r])          # 호출된 함수가 임시 레지스터를 망가뜨린다고 봄
        u.hook_add(UC_HOOK_CODE, hk, begin=0x10004514, end=0x10004514)
    return u


def call(u, b, ra, ptr):
    base = {r: 0x11110000 + i * 0x100 for i, r in enumerate(KEEP)}
    base['sp'] = 0x7F000800
    for r, v in base.items():
        u.reg_write(REG[r], v)
    if ra == W.RA_DRAW:
        u.reg_write(REG['t7'], ptr)
    else:
        u.reg_write(REG['s2'], ptr); base['s2'] = ptr
    u.reg_write(REG['a0'], b); u.reg_write(REG['ra'], ra)
    u.emu_start(W.FUNC, ra, count=2000)
    assert u.reg_read(UC_MIPS_REG_PC) == ra, '돌아오지 않음'
    bad = [r for r in KEEP if u.reg_read(REG[r]) != base[r]]
    return u.reg_read(REG['v0']), bad


def shadow(u):
    return struct.unpack('>II', u.mem_read(0x410008, 8))


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    rom = open(ROM, 'rb').read()
    ram = bytearray(open(os.path.join(ROOT, 'work/chapters_rdram.bin'), 'rb').read())
    ram[0x85930:0x85930 + 95] = bytes(C.extract(rom))
    orig_tab = struct.unpack_from('>II', ram, 0x85990)
    _, o66 = rzip.decode_at(rom, 0x6BDA2)
    nb = 9
    banks = [(bytes(range(256)) * 2)[:W.META_STRIDE] for _ in range(nb)]
    blob = W.make_blob([(m, bytes(W.PIX_STRIDE)) for m in banks])
    p66 = W.patch_block66(o66, len(blob))
    ok = True
    ref = machine(o66, ram)
    u = machine(p66, ram, blob)
    P = 0x80200000                                          # 시험 문자열 자리(포인터 값만 쓰임)

    # ①
    v, bad = call(u, 0x41, W.RA_LAYOUT, P)
    c1 = u.dma == [(W.BLOB_ROM, 0x80410000, len(blob), 1)] and not bad
    call(u, 0x42, W.RA_DRAW, P); c1 &= len(u.dma) == 1
    print('① 첫 호출 DMA 한 번(롬 %07X 길이 %d)·레지스터 보존·두 번째 DMA 없음' % (W.BLOB_ROM, len(blob)), c1, bad); ok &= c1

    # ②
    bad2 = []
    for ra in (W.RA_DRAW, W.RA_LAYOUT):
        for b in range(256):
            if W.LEAD0 <= b < W.LEAD0 + nb:
                continue
            want, _ = call(ref, b, ra, P + b)
            got, br = call(u, b, ra, P + 0x1000 + b)
            if got != want or br or shadow(u) != orig_tab:
                bad2.append((hex(ra), hex(b), hex(want), hex(got), br))
    c2 = not bad2
    print('② 선행 밖 바이트 256×2 = 원래 함수 값·원래 표·레지스터 보존', c2, bad2[:5]); ok &= c2

    # ③
    bad3 = []
    for ra in (W.RA_DRAW, W.RA_LAYOUT):
        for i in range(nb * len(W.TRAILS)):
            lead, trail = W.code_for(i)
            bank, slot = W.slot_for(i)
            q = P + 0x3000 + 2 * i
            v1, br1 = call(u, lead, ra, q)
            sh1 = shadow(u)
            v2, br2 = call(u, trail, ra, q + 1)
            sh2 = shadow(u)
            want_sh = (W.PIX0 + bank * W.PIX_STRIDE, W.META0 + bank * W.META_STRIDE)
            if v1 != 0 or v2 != slot or sh1 != want_sh or sh2 != want_sh or br1 or br2:
                bad3.append((i, hex(v1), hex(v2), slot))
    c3 = not bad3
    print('③ 음절 %d개 × 두 호출처: 선행 0·뱅크 표 / 후행 칸 번호' % (nb * len(W.TRAILS)), c3, bad3[:5]); ok &= c3

    # ④
    want, _ = call(ref, 0x41, W.RA_LAYOUT, P)
    call(u, 0xC1, W.RA_LAYOUT, P + 0x100)
    g1, _ = call(u, 0x41, W.RA_LAYOUT, P + 0x102)          # 선행 바로 뒤 아님
    call(u, 0xC1, W.RA_LAYOUT, P + 0x200)
    g2, _ = call(u, 0x41, W.RA_LAYOUT, P + 0x300)          # 다른 문자열
    c4 = g1 == want and g2 == want and shadow(u) == orig_tab
    print('④ 선행 바로 뒤가 아닌 0x41 = 라틴(%#x)' % want, c4, hex(g1), hex(g2)); ok &= c4
    # ⑤ 채움: 선행 단독 반복 → 널, 그 뒤 선행+후행 = 음절, 선행 뒤 0xBD = 원래 값
    q = P + 0x400
    r = [call(u, 0xC0, W.RA_DRAW, q)[0], call(u, 0xC0, W.RA_DRAW, q + 1)[0], call(u, 0xC2, W.RA_DRAW, q + 2)[0],
         call(u, 0x30, W.RA_DRAW, q + 3)[0]]
    sh = shadow(u)
    wbd, _ = call(ref, 0xBD, W.RA_LAYOUT, P)
    call(u, 0xC0, W.RA_LAYOUT, q + 0x10); gbd, _ = call(u, 0xBD, W.RA_LAYOUT, q + 0x11)
    c5 = r == [0, 0, 0, 0x10] and sh == (W.PIX0 + 2 * W.PIX_STRIDE, W.META0 + 2 * W.META_STRIDE) and gbd == wbd
    print('⑤ 선행 단독 ×2 → 널 · 이어 C2 30 → 뱅크 2 칸 0x10 · 선행 뒤 0xBD = 원래 값', c5, r, hex(gbd)); ok &= c5

    # 크기
    print('앞 토막 %d B (자리 %d B) · RAM 코드 %d B · 묶음 %d B (롬 빈자리 %d B)'
          % (len(W.stub(len(blob))), W.FUNC_END - W.FUNC, len(W.ram_code(nb)), len(blob), W.BLOB_MAX))
    print('★전체', '통과' if ok else '실패')
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
