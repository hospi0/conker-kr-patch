# -*- coding: utf-8 -*-
"""음성 자막 훅 흉내기 검산 (unicorn, 스테이트 novoice_1205 RAM = 음성 50번 재생 중)
  ① 받침: 묶음 없음 → 바로 0x15043384 (a0 그대로) / 있음 → RAM 자막 코드
  ② 첫 프레임(다시 시작) 경과 0 → 안 찍음 · 1초 뒤 → 1번 줄 printXY(160,196,1,글) · 3.5초 → 2번 줄 · 7초 → 없음
  ③ 읽은 바이트 줄어듦 → 다시 시작(경과 0) · 재생 멈춤(0x800E0E2C=0) → 안 찍음 · 자막 없는 번호 → 안 찍음
  ④ printXY 부를 때 색 흰·크기 1.0, 끝나면 전역 0x800CBD60~83 원래대로 · s0~s7/sp/a0/ra 보존
  ⑤ Count 32비트 넘침(0xFFFFxxxx → 작은 값)에도 경과 이어짐
python tools/test_subhook.py"""
import os
import struct
import sys

from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_MODE_BIG_ENDIAN, UC_HOOK_CODE
from unicorn.mips_const import *

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import wanhook as W
import rzip

ROM = "C:/claude/roms/n64/Conker's Bad Fur Day (USA).z64"
R = {n: getattr(sys.modules['unicorn.mips_const'], 'UC_MIPS_REG_' + n.upper()) for n in
     'zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 gp sp fp ra pc'.split()}
CALLER = 0x15018C60


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    rom = open(ROM, 'rb').read()
    ram = bytearray(open(os.path.join(ROOT, 'work/novoice_rdram.bin'), 'rb').read())
    _, o66 = rzip.decode_at(rom, 0x6BDA2)
    subs = {50: [(0.5, 3.0, b'AB'), (3.0, 6.0, b'CD\nEF')], 7: [(0.0, 9.0, b'X')]}
    blob = W.make_blob([(bytes(W.META_STRIDE), bytes(W.PIX_STRIDE))], subs)
    p66 = W.patch_block66(o66, len(blob))
    ok = True

    def mk(with_blob=True):
        u = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 | UC_MODE_BIG_ENDIAN)
        u.mem_map(0, 0x800000); u.mem_write(0, bytes(ram))
        if with_blob:
            u.mem_write(0x410000, blob)
        u.mem_map(0x15042000, 0x2000); u.mem_write(0x15042000, p66)
        u.mem_map(0x15018000, 0x1000); u.mem_map(0x7F000000, 0x1000)
        u.calls = []; u.count = 0
        mf = W.SUB_CODE + 4 * [i for i in range(0, len(W.sub_code()), 4)
                               if W.sub_code()[i:i + 4] == struct.pack('>I', 0x400F4800)][0] // 4

        def hk(uc, addr, size, _):
            if addr == mf:                                     # mfc0 t7, Count 를 흉내
                uc.reg_write(R['t7'], uc.count & 0xFFFFFFFF); uc.reg_write(R['pc'], addr + 4)
            elif addr == W.PRINTXY:
                g = bytes(uc.mem_read(0xCBD60, 0x24))
                txt = bytes(uc.mem_read(uc.reg_read(R['a3']) & 0x1FFFFFFF, 16)).split(b'\0')[0]
                uc.calls.append(('print', uc.reg_read(R['a0']), uc.reg_read(R['a1']), uc.reg_read(R['a2']), txt, g))
                for r in ('t0', 't1', 't2', 't3', 't4', 't5', 't6', 't7', 't8', 't9', 'v0', 'v1', 'a0', 'a1', 'a2', 'a3', 'at'):
                    uc.reg_write(R[r], 0xDEAD0000)
                uc.reg_write(R['pc'], uc.reg_read(R['ra']))
            elif addr == W.DRAW_Q:
                uc.calls.append(('draw', uc.reg_read(R['a0']), uc.reg_read(R['ra'])))
                uc.emu_stop()
        u.hook_add(UC_HOOK_CODE, hk)
        return u

    def frame(u):
        keep = {r: 0x22220000 + i * 16 for i, r in enumerate(['s0', 's1', 's2', 's3', 's4', 's5', 's6', 's7', 'gp', 'fp'])}
        for r, v in keep.items():
            u.reg_write(R[r], v)
        u.reg_write(R['sp'], 0x7F000800); u.reg_write(R['a0'], 0x80123450); u.reg_write(R['ra'], CALLER)
        g0 = bytes(u.mem_read(0xCBD60, 0x24))
        u.calls = []
        u.emu_start(W.TRAMP, 0x7FFFFFF0, count=5000)
        d = [c for c in u.calls if c[0] == 'draw']
        pr = [c for c in u.calls if c[0] == 'print']
        good = (len(d) == 1 and d[0][1] == 0x80123450 and d[0][2] == CALLER and u.reg_read(R['sp']) == 0x7F000800
                and all(u.reg_read(R[r]) == v for r, v in keep.items()) and (lambda g1: g1[:4] + g1[0xC:] == g0[:4] + g0[0xC:])(bytes(u.mem_read(0xCBD60, 0x24))))
        return good, pr

    # ①
    u0 = mk(False); g, pr = frame(u0)
    c1 = g and not pr
    u = mk(); g2, pr2 = frame(u)
    c1 &= g2 and not pr2
    print('① 묶음 없음 → 원래 그리기 / 첫 프레임(다시 시작, 경과 0) 안 찍음', c1); ok &= c1

    def at(sec):
        u.count = (base + int(sec * 46875000)) & 0xFFFFFFFF
        return frame(u)
    base = 0
    res = []
    for sec, want in ((0.2, None), (1.0, b'AB'), (2.9, b'AB'), (3.5, b'CD\nEF'), (5.9, b'CD\nEF'), (7.0, None)):
        g, pr = at(sec)
        got = pr[0][4] if pr else None
        good = g and got == want and (not pr or pr[0][1:4] == (W.SUB_X, W.SUB_Y, 0x81))
        if pr:
            gl = pr[0][5]
            good &= gl[0:4] == b'\xff\xff\xff\xff' and gl[0x20:0x24] == b'\x3f\x80\x00\x00' and gl[0x18:0x1C] == b'\0\0\0\0'
        res.append((sec, got, good))
    c2 = all(x[2] for x in res)
    print('② 경과 0.2/1/2.9/3.5/5.9/7 초 → 없음·AB·AB·CD·CD·없음', c2, [(a, b) for a, b, _ in res]); ok &= c2

    # ③
    u.mem_write(0xE0DE4, struct.pack('>I', 0x100))      # 읽은 바이트 줄어듦
    g, pr = at(8.0)
    c3 = g and not pr
    u.mem_write(0xE0DE4, struct.pack('>I', 0x200))
    g, pr = at(9.0)                                       # 다시 시작 뒤 1초 → AB
    c3 &= g and pr and pr[0][4] == b'AB'
    u.mem_write(0xE0E2C, b'\0'); g, pr = at(9.5); c3 &= g and not pr
    u.mem_write(0xE0E2C, b'\1'); u.mem_write(0x427F4, struct.pack('>h', 60)); g, pr = at(10.0); c3 &= g and not pr
    print('③ 읽은 바이트 줄어듦 → 다시 시작 · 멈춤 → 없음 · 자막 없는 번호 → 없음', bool(c3)); ok &= bool(c3)

    # ⑤ Count 넘침
    u.mem_write(0x427F4, struct.pack('>h', 50))
    base = 0xFFFFFFFF - int(0.3 * 46875000)
    u.count = base; frame(u)                              # 번호 바뀜 → 다시 시작
    g, pr = at(1.2)                                       # 넘침을 지나 1.2 초
    c5 = g and pr and pr[0][4] == b'AB'
    print('⑤ Count 32비트 넘침 지나도 경과 이어짐', bool(c5)); ok &= bool(c5)
    print('④ 전역·레지스터 보존은 ①~⑤ 매 프레임에서 함께 검사')
    print('★전체', '통과' if ok else '실패')
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
