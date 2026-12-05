# -*- coding: utf-8 -*-
r"""완성형 한글 훅 (2026-12-05, 하스피 «콩커 완성형으로»)

말풍선 렌더러(블록 66, TLB 0x15042000)의 글자 번호 함수 0x15042C40(a0 = 바이트 → v0 = 글리프 번호)을
갈아끼운다.  호출처는 둘뿐: 그리기(블록 65 0x15041BD8, 글 포인터 = t7) · 폭 재기(블록 66 0x15042968, s2).

한글 = 선행 0xC0+뱅크 + 후행 0x21~0x7F(0x23·0x25 제외 — 프런트엔드 제어 문자와 겹치지 않게)
  선행 : 뱅크 표를 그림자 포인터에 걸고 0 번(널 글리프, 폭 1 = 음절 사이 1px) 돌려줌, 선행 주소 기억
  후행 : 포인터 == 기억한 선행 주소+1 이고 0x21~0x7F 이면 번호 = 후행 − 0x20 (그림자 = 뱅크 표 그대로)
  ★선행 단독(뒤가 선행·구분자·끝)도 널 글리프 → 남는 자리 채움 = 선행 바이트(0xC0) 반복, 문자열 끝에만
  ★널 글리프 폭 0 은 xoff −1 이라 부호 있는 xoff 패치(블록 66 +0x210/+0xB2C lbu→lb, +0x21C bgez→b, 자모판 실기 검증)를 같이 씀
  나머지 : 그림자 = 원래 표(0x80085990 pix / 0x80085994 meta) 다시 걸고 원래 함수와 같은 규칙
           (소문자→대문자 접기, 공백 → 0x60, 문자표 0x80085930 95칸 선형 검색, 없으면 바이트 그대로)
표 읽는 네 곳(그리기 meta +0x1A4/8 · pix +0x300/4, 폭 +0xB14/8 · +0xB30/+0xB44)은 그림자(0x80410008/C)를 읽게 고친다.
  ★폭 재기·그리기 모두 글자마다 번호 함수를 먼저 부르고 나서 표를 읽으므로 그림자는 늘 그 글자의 표다.

확장 RAM(8 MB 확장팩 필수):  0x80410000 머리('KR01', 선행 주소, 그림자 pix, 그림자 meta)
  0x80410040 RAM 코드 · 0x80411000 meta 뱅크(0x180 간격) · 0x80413000 pix 뱅크(0x5400 간격)
적재: 블록 66 의 짧은 앞 토막이 첫 호출에 머리를 보고 없으면 게임 DMA 0x10004514(롬, 램, 길이, 1)로
  롬 BLOB_ROM 묶음을 0x80410000 에 한 번 올린 뒤 RAM 코드로 jr (ra 그대로 → 호출처로 바로 돌아감)
  ★원래 함수가 안 건드린 레지스터(t5·a3·s*)는 보존 — DMA 호출 둘레에서 t5·a3·t7·a0·ra 저장
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mips

BASE = 0x80410000
CODE = BASE + 0x40
META0 = BASE + 0x1000
PIX0 = BASE + 0x3000
META_STRIDE = 96 * 4          # 0x180
PIX_STRIDE = 96 * 224         # 0x5400
MAGIC = 0x4B523031            # 'KR01'
LEAD0 = 0xC0
MAX_BANK = 16
TRAILS = [c for c in range(0x21, 0x80) if c not in (0x23, 0x25)]   # 93
BLOB_ROM = 0x3FC0000          # 롬 끝 0xFF 빈자리(0x3F8B800~0x4000000) 안
BLOB_MAX = 0x4000000 - BLOB_ROM

FUNC = 0x15042C40             # 블록 66 +0xC40
FUNC_END = 0x15042D50         # 다음 함수(0x15042D50) 앞까지 = 0x110 B
RA_DRAW = 0x15041BE0          # 블록 65 jal 0x15042C40 다음
RA_LAYOUT = 0x15042970        # 블록 66 jal 다음
DMA = 0x10004514

# 블록 66 오프셋 → (원래 낱말, 새 낱말)
SITES = [
    (0x1A4, 0x3C0F8008, 0x3C0F8041),   # lui t7,0x8008        → 0x8041
    (0x1A8, 0x25EF5994, 0x25EF000C),   # addiu t7,t7,0x5994   → 그림자 meta
    (0x300, 0x3C0F8008, 0x3C0F8041),
    (0x304, 0x25EF5990, 0x25EF0008),   # addiu t7,t7,0x5990   → 그림자 pix
    (0xB14, 0x3C098008, 0x3C098041),
    (0xB18, 0x8D295994, 0x8D29000C),   # lw t1,0x5994(t1)
    (0xB30, 0x3C188008, 0x3C188041),
    (0xB44, 0x8F185994, 0x8F18000C),   # lw t8,0x5994(t8)
]


SIGNED = [(0x210, 0x90, 0x80), (0xB2C, 0x90, 0x80)]                 # lbu → lb (xoff 부호)
SIGNED_W = [(0x21C, 0x07210004, 0x10000004)]                         # bgez t9 → b


def stub(blob_len):
    """블록 66 +0xC40 에 들어갈 앞 토막."""
    a = mips.Asm(FUNC, {'ROM': BLOB_ROM, 'LEN': blob_len, 'DMA': DMA})
    return a.assemble([
        'lui t0, 0x8041',
        'lw t1, 0(t0)',
        'lui t2, 0x4B52',
        'ori t2, t2, 0x3031',
        'beq t1, t2, go',
        'nop',
        'addiu sp, sp, -0x30',
        'sw ra, 0x10(sp)',
        'sw a0, 0x14(sp)',
        'sw a3, 0x18(sp)',
        'sw t5, 0x1C(sp)',
        'sw t7, 0x20(sp)',
        'lui a0, %hi(ROM)',
        'addiu a0, a0, %lo(ROM)',
        'lui a1, 0x8041',
        'lui a2, %hi(LEN)',
        'addiu a2, a2, %lo(LEN)',
        'jal DMA',
        'li a3, 1',
        'lw ra, 0x10(sp)',
        'lw a0, 0x14(sp)',
        'lw a3, 0x18(sp)',
        'lw t5, 0x1C(sp)',
        'lw t7, 0x20(sp)',
        'addiu sp, sp, 0x30',
        'go:',
        'lui t0, 0x8041',
        'addiu t0, t0, 0x40',
        'jr t0',
        'nop',
    ])


def ram_code(nbank):
    a = mips.Asm(CODE, {'NB': nbank, 'L0': LEAD0})
    return a.assemble([
        'lui t0, 0x8041',             # 머리
        'lui t1, 0x1504',
        'ori t1, t1, 0x1BE0',         # RA_DRAW
        'bne ra, t1, p1',
        'move t2, s2',                # 폭 재기: s2
        'move t2, t7',                # 그리기: t7
        'p1:',
        'andi a0, a0, 0xff',
        # 후행?
        'lw t1, 4(t0)',
        'addiu t1, t1, 1',
        'bne t1, t2, notrail',
        'addiu t3, a0, -0x21',        # (지연) 후행 범위 0x21~0x7F 인가 — 아니면 선행/라틴으로
        'sltiu t3, t3, 0x5F',
        'beq t3, zero, notrail',
        'nop',
        'sw zero, 4(t0)',
        'jr ra',
        'addiu v0, a0, -0x20',
        'notrail:',
        'addiu t1, a0, -0xC0',
        'sltiu t3, t1, NB',
        'beq t3, zero, latin',
        'nop',
        'sw t2, 4(t0)',               # 선행 주소 기억
        'sll t3, t1, 8',              # meta = META0 + b*0x180
        'sll t4, t1, 7',
        'addu t3, t3, t4',
        'lui t4, 0x8041',
        'ori t4, t4, 0x1000',
        'addu t3, t3, t4',
        'sw t3, 0xC(t0)',
        'sll t3, t1, 14',             # pix = PIX0 + b*0x5400
        'sll t4, t1, 12',
        'addu t3, t3, t4',
        'sll t4, t1, 10',
        'addu t3, t3, t4',
        'lui t4, 0x8041',
        'ori t4, t4, 0x3000',
        'addu t3, t3, t4',
        'sw t3, 8(t0)',
        'jr ra',
        'move v0, zero',
        'latin:',
        'lui t1, 0x8008',
        'lw t3, 0x5990(t1)',
        'lw t4, 0x5994(t1)',
        'sw t3, 8(t0)',
        'sw t4, 0xC(t0)',
        'move v1, a0',
        'li t3, 0x20',
        'bne a0, t3, p2',
        'nop',
        'jr ra',
        'li v0, 0x60',
        'p2:',
        'move a1, a0',
        'sltiu t3, a0, 0x61',
        'bne t3, zero, p3',
        'nop',
        'sltiu t3, a0, 0x7B',
        'beq t3, zero, p3',
        'nop',
        'addiu a1, a0, -0x20',
        'p3:',
        'addiu t1, t1, 0x5930',
        'move v0, zero',
        'li t4, 95',
        'loop:',
        'lbu t3, 0(t1)',
        'beq t3, a1, done',
        'addiu t1, t1, 1',
        'addiu v0, v0, 1',
        'bne v0, t4, loop',
        'nop',
        'move v0, v1',
        'done:',
        'jr ra',
        'nop',
    ])


def make_blob(banks, subs=None):
    """banks: [ (meta 96*4 B, pix 96*224 B) ] · subs: {음성 번호: [(시작초, 끝초, 바이트)]} → 0x80410000 에 올릴 묶음"""
    nb = len(banks)
    assert 0 < nb <= MAX_BANK
    code = ram_code(nb)
    assert CODE + len(code) <= SUB_CODE
    sc = sub_code()
    assert SUB_CODE + len(sc) <= SUB_IDX
    head = struct.pack('>IIIIiIII', MAGIC, 0, 0, 0, -1, 0, 0, 0)       # +0x10 지난 음성 번호 = −1
    b = bytearray(head.ljust(0x40, b'\0') + code)
    b = b.ljust(SUB_CODE - BASE, b'\0') + sc
    b = b.ljust(SUB_IDX - BASE, b'\0')
    pix_end = PIX0 - BASE + nb * PIX_STRIDE
    idx, body = sub_tables(subs or {}, BASE + pix_end)
    b += idx
    assert len(b) <= META0 - BASE
    b = b.ljust(META0 - BASE, b'\0')
    for m, _p in banks:
        assert len(m) == META_STRIDE
        b += m
    assert len(b) <= PIX0 - BASE, 'meta 뱅크가 pix 자리를 침범'
    b = b.ljust(PIX0 - BASE, b'\0')
    for _m, p in banks:
        assert len(p) == PIX_STRIDE
        b += p
    assert len(b) == pix_end
    b += body
    b = bytes(b.ljust((len(b) + 15) & ~15, b'\0'))
    assert len(b) <= BLOB_MAX, '묶음 %d B > 롬 빈자리 %d B' % (len(b), BLOB_MAX)
    return b


def code_for(i):
    """i 번째 음절(0부터) → (선행, 후행) 바이트"""
    bank, k = divmod(i, len(TRAILS))
    assert bank < MAX_BANK
    return LEAD0 + bank, TRAILS[k]


def slot_for(i):
    """i 번째 음절 → (뱅크, 뱅크 안 칸 번호 = 후행 − 0x20)"""
    bank, k = divmod(i, len(TRAILS))
    return bank, TRAILS[k] - 0x20


def patch_block66(raw, blob_len):
    m = bytearray(raw)
    for off, old, new in SITES:
        assert struct.unpack_from('>I', m, off)[0] == old, '블록 66 +%X 기대 %08X' % (off, old)
        struct.pack_into('>I', m, off, new)
    for off, old, new in SIGNED:
        assert m[off] == old; m[off] = new
    for off, old, new in SIGNED_W:
        assert struct.unpack_from('>I', m, off)[0] == old; struct.pack_into('>I', m, off, new)
    s = stub(blob_len)
    o = FUNC - 0x15042000
    assert FUNC + len(s) <= TRAMP
    m[o:o + len(s)] = s
    t = tramp()
    o = TRAMP - 0x15042000
    assert TRAMP + len(t) <= FUNC_END
    m[o:o + len(t)] = t
    return bytes(m)


def patch_sub_site(raw, off):
    """블록 24/25 의 jal 0x15043384 → jal 받침"""
    m = bytearray(raw)
    old = 0x0C000000 | ((DRAW_Q & 0x0FFFFFFF) >> 2)
    assert struct.unpack_from('>I', m, off)[0] == old, '자막 자리 %X 기대 %08X' % (off, old)
    struct.pack_into('>I', m, off, 0x0C000000 | ((TRAMP & 0x0FFFFFFF) >> 2))
    return bytes(m)


# ===================== 음성 자막 (2026-12-05, 하스피 «자막 없는 음성 대사에 자막 훅») =====================
# 음성 재생: 0x1001263C(번호) → 자산(묶음 2, 종류 0x16) 롬 주소 → MP3 흘리기 0x151F2960.  지금 번호 = s16 0x800427F4,
#   재생 중 = u8 0x800E0E2C(버퍼 잡힘) ≠ 0, 읽은 바이트 = 0x800E0DE4 (줄면 다시 시작으로 봄)
# 매 프레임 글자 대기열 그리기 jal 0x15043384 (블록 24 +0xC58, 블록 25 +0xF08) → jal 0x15042CC0(블록 66 빈자리 받침)
#   받침: 묶음 머리 있으면 RAM 자막 코드로, 없으면 원래 0x15043384 로
# RAM 자막 코드: 경과 = CP0 Count 누적(>>10 단위, 45,776/초), 표[번호] 에서 [시작,끝) 안 줄을 printXY(0x15042D94: x,y,가운데,글)
#   로 대기열에 넣고(색·위치·크기 전역 0x800CBD60~0x800CBD83 저장·복원, 단 대기열 머리·꼬리 +4·+8 은 복원 금지) 원래 그리기로 jr (a0 = 화면 목록 포인터 보존)
SUB_CODE = CODE + 0x200
SUB_IDX = BASE + 0x800            # u32 × 462 (0 = 자막 없음)
SUB_N = 462
TICK = 46875000 / 1024            # 초당 단위
TRAMP = 0x15042CC0
DRAW_Q = 0x15043384
PRINTXY = 0x15042D94
SUB_SITES = [(24, 0xC58), (25, 0xF08)]
SUB_X, SUB_Y = 143, 196           # 가운데 정렬 x · 윗줄 y — 160 이면 실기 스샷에서 글 가운데가 약 17px 오른쪽(12-05 sub_shot1·2 실측) → 143


def tramp():
    a = mips.Asm(TRAMP, {'Q': DRAW_Q})
    return a.assemble([
        'lui t0, 0x8041',
        'lw t1, 0(t0)',
        'lui t2, 0x4B52',
        'ori t2, t2, 0x3031',
        'bne t1, t2, orig',
        'nop',
        'addiu t0, t0, %d' % (SUB_CODE - BASE),
        'jr t0',
        'nop',
        'orig:',
        'j Q',
        'nop',
    ])


def sub_code():
    a = mips.Asm(SUB_CODE, {'IDX': SUB_IDX})
    return a.assemble([
        'addiu sp, sp, -0x60',
        'sw ra, 0x20(sp)',
        'sw a0, 0x24(sp)',
        'lui t0, 0x8041',
        'lui t1, 0x800E',
        'lbu t2, 0x0E2C(t1)',
        'beq t2, zero, idle',
        'nop',
        'lui t3, 0x8004',
        'lh t3, 0x27F4(t3)',          # 번호
        'lw t4, 0x0DE4(t1)',          # 읽은 바이트
        'lw t5, 0x10(t0)',            # 지난 번호
        'lw t6, 0x1C(t0)',            # 지난 읽은 바이트
        'mfc0 t7, $9',
        'bne t3, t5, restart',
        'sltu t8, t4, t6',
        'bne t8, zero, restart',
        'nop',
        'lw t8, 0x14(t0)',            # 지난 Count
        'subu t9, t7, t8',
        'srl t9, t9, 10',
        'lw v0, 0x18(t0)',
        'addu v0, v0, t9',
        'sw v0, 0x18(t0)',
        'sll t9, t9, 10',
        'addu t8, t8, t9',
        'sw t8, 0x14(t0)',
        'b look',
        'nop',
        'restart:',
        'sw t3, 0x10(t0)',
        'sw t7, 0x14(t0)',
        'sw zero, 0x18(t0)',
        'move v0, zero',
        'look:',
        'sw t4, 0x1C(t0)',
        'sltiu t8, t3, %d' % SUB_N,
        'beq t8, zero, done',
        'sll t8, t3, 2',
        'lui t9, %hi(IDX)',
        'addu t9, t9, t8',
        'lw t9, %lo(IDX)(t9)',
        'beq t9, zero, done',
        'nop',
        'loop:',
        'lw t8, 0(t9)',
        'sltu t1, v0, t8',
        'bne t1, zero, done',         # 아직 시작 전(끝 표시 0xFFFFFFFF 포함)
        'lw t8, 4(t9)',
        'sltu t1, v0, t8',
        'bne t1, zero, show',
        'nop',
        'b loop',
        'addiu t9, t9, 12',
        'show:',
        'lw a3, 8(t9)',
        'lui t1, 0x800D',             # 전역 0x800CBD60~83 저장 (9 낱말, 복원은 +4·+8 빼고)
        'addiu t1, t1, -0x42A0',
        'lw t2, 0(t1)', 'sw t2, 0x28(sp)', 'lw t2, 4(t1)', 'sw t2, 0x2C(sp)', 'lw t2, 8(t1)', 'sw t2, 0x30(sp)',
        'lw t2, 0xC(t1)', 'sw t2, 0x34(sp)', 'lw t2, 0x10(t1)', 'sw t2, 0x38(sp)', 'lw t2, 0x14(t1)', 'sw t2, 0x3C(sp)',
        'lw t2, 0x18(t1)', 'sw t2, 0x40(sp)', 'lw t2, 0x1C(t1)', 'sw t2, 0x44(sp)', 'lw t2, 0x20(t1)', 'sw t2, 0x48(sp)',
        'li t2, -1',
        'sw t2, 0(t1)',               # 색 흰
        'sw zero, 0x18(t1)',          # 0x800CBD78 (붙박이 아님)
        'lui t2, 0x3F80',
        'sw t2, 0x20(t1)',            # 크기 1.0
        'li a0, %d' % SUB_X,
        'li a1, %d' % SUB_Y,
        'li a2, 0x81',                # 게임과 같은 깃발: 0x80 그림자 + 1 가운데
        'lui t9, 0x1504',
        'ori t9, t9, 0x2D94',
        'jalr t9',
        'nop',
        'lui t1, 0x800D',
        'addiu t1, t1, -0x42A0',
        'lw t2, 0x28(sp)', 'sw t2, 0(t1)',             # ★+4·+8 = 글 대기열 머리·꼬리(0x800CBD64/68) — 되돌리면 방금 넣은 줄이 사라진다
        'lw t2, 0x34(sp)', 'sw t2, 0xC(t1)', 'lw t2, 0x38(sp)', 'sw t2, 0x10(t1)', 'lw t2, 0x3C(sp)', 'sw t2, 0x14(t1)',
        'lw t2, 0x40(sp)', 'sw t2, 0x18(t1)', 'lw t2, 0x44(sp)', 'sw t2, 0x1C(t1)', 'lw t2, 0x48(sp)', 'sw t2, 0x20(t1)',
        'b done',
        'nop',
        'idle:',
        'li t2, -1',
        'sw t2, 0x10(t0)',
        'done:',
        'lw ra, 0x20(sp)',
        'lw a0, 0x24(sp)',
        'addiu sp, sp, 0x60',
        'lui t9, 0x1504',
        'ori t9, t9, 0x3384',
        'jr t9',
        'nop',
    ])


def sub_tables(subs, base_addr):
    """subs: {번호: [(시작초, 끝초, 바이트)]} → (색인 462×4 B, base_addr 에 놓일 목록·글 덩어리)"""
    idx = [0] * SUB_N
    body = bytearray()
    texts = bytearray()
    lists = []
    for k in sorted(subs):
        ent = sorted(subs[k])
        lists.append((k, ent))
    nlist = sum(len(e) * 12 + 4 for _k, e in lists)
    tbase = base_addr + nlist
    for k, ent in lists:
        idx[k] = base_addr + len(body)
        for s, e, b in ent:
            assert 0 <= s < e
            body += struct.pack('>III', int(s * TICK), int(e * TICK), tbase + len(texts))
            texts += b + b'\x00'
            texts += b'\x00' * (-len(texts) % 4)
        body += b'\xff\xff\xff\xff'
    assert len(body) == nlist
    return b''.join(struct.pack('>I', v) for v in idx), bytes(body + texts)
