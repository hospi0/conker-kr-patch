// Conker's Bad Fur Day (리컴프) 한글 모드 — tools/build_recomp.py 가 만든 patch.bps(대사·메뉴 데이터) 와 짝.
//
// 한글 = 선행 0xC0+뱅크 + 후행 0x21~0x7F(0x23·0x25 제외) 2바이트 음절 (N64 판 tools/wanhook.py 와 같은 규칙).
// 글자 번호 함수 func_15042C40 을 갈아끼운다(glyph.s 가 t7·s2 를 넘겨 kr_glyph 로):
//   호출처 둘 = 그리기 func_150417AC(글 포인터 t7) · 폭 재기 func_150428D4(s2), 둘 다 포인터가 «지금 글자»를 가리킨다.
//   선행 : 글꼴 표 전역(0x80085990 pix / 0x80085994 meta)을 그 뱅크 표로 바꾸고 0번(널, 진행 0) 돌려줌
//   후행 : 바로 앞 호출이 선행이고 포인터가 그 다음 바이트면 번호 = 후행 − 0x20
//   나머지 : 전역을 원래 표로 되돌리고 원래 함수와 같은 규칙
//   ★그 전역을 읽는 곳은 그리기·폭 재기 4곳뿐이고 둘 다 번호 함수 다음에 읽는다(N64 판 조사).
// 글꼴 뱅크·음성 자막 표 묶음(krblob.bin)은 첫 호출에 0x80410000 으로 복사(리컴프 RDRAM 8 MB, 게임은 4 MB 만 씀).
// 음성 자막: 글 대기열 그리기 func_15043384 앞 훅에서, 재생 중인 음성 번호·경과 시각으로 printXY(func_15042D94).

#include "modding.h"
#include "krdata.h"

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed short s16;
typedef signed int s32;

#define BASE       0x80410000u
#define MAGIC      0x4B523031u          /* 'KR01' */
#define META0      (BASE + 0x1000u)
#define PIX0       (BASE + 0x3000u)
#define META_STRIDE 0x180u
#define PIX_STRIDE  0x5400u
#define LEAD0      0xC0u

#define G_PIX      (*(volatile u32*)0x80085990)
#define G_META     (*(volatile u32*)0x80085994)
#define CHARMAP    ((volatile u8*)0x80085930)

extern const u8 kr_blob[];

// conker_korean_fix.dll (native/kr_fix.c): Reloaded exe 의 썽크 덮어쓰기 되돌림 — 첫 프레임에 한 번
RECOMP_IMPORT(".", void kr_fix_thunks(void));
static int thunks_fixed;
static void fix_thunks(void) {
    if (!thunks_fixed) {
        thunks_fixed = 1;
        kr_fix_thunks();
    }
}

static u32 orig_pix, orig_meta;
static u32 lead_t7, lead_s2;
static int lead_valid;

static void kr_init(void) {
    volatile u32* dst = (volatile u32*)BASE;
    const u32* src = (const u32*)kr_blob;
    u32 i;
    if (dst[0] == MAGIC) {
        return;
    }
    for (i = 1; i < (KR_BLOB_SIZE + 3) / 4; i++) {
        dst[i] = src[i];
    }
    dst[0] = MAGIC;
}

static int in_bank(u32 a) {
    return a >= META0 && a < PIX0 + KR_NBANK * PIX_STRIDE;
}

static int in_ram(u32 a) {
    return a >= 0x80000000u && a < 0x80800000u;
}

static int at(u32 p, u32 c) {
    return in_ram(p) && *(volatile u8*)p == c;
}

u32 kr_glyph(u32 c, u32 t7, u32 s2) {
    u32 f, i;
    c &= 0xFF;
    fix_thunks();
    kr_init();
    if (lead_valid && c >= 0x21 && c <= 0x7F &&
        ((t7 == lead_t7 + 1 && at(t7, c)) || (s2 == lead_s2 + 1 && at(s2, c)))) {
        lead_valid = 0;
        return c - 0x20;
    }
    lead_valid = 0;
    if (c >= LEAD0 && c < LEAD0 + KR_NBANK) {
        u32 b = c - LEAD0;
        if (!in_bank(G_PIX)) {
            orig_pix = G_PIX;
            orig_meta = G_META;
        }
        lead_t7 = t7;
        lead_s2 = s2;
        lead_valid = 1;
        G_PIX = PIX0 + b * PIX_STRIDE;
        G_META = META0 + b * META_STRIDE;
        return 0;
    }
    if (in_bank(G_PIX)) {
        G_PIX = orig_pix;
        G_META = orig_meta;
    }
    // 원래 func_15042C40: 소문자 접기, 공백 → 0x60, 문자표 95칸 검색, 없으면 바이트 그대로
    if (c == 0x20) {
        return 0x60;
    }
    f = (c >= 0x61 && c < 0x7B) ? c - 0x20 : c;
    for (i = 0; i < 95; i++) {
        if (CHARMAP[i] == f) {
            return i;
        }
    }
    return c;
}

// ---------------- 음성 자막 ----------------
#define SUB_IDX    ((volatile u32*)(BASE + 0x800u))
#define SUB_N      462
#define SUB_X      143   /* 160 이면 약 17px 오른쪽으로 치우침(실기 스샷 실측) */
#define SUB_Y      196
#define VOICE_NUM   (*(volatile s16*)0x800427F4)
#define VOICE_PLAY  (*(volatile u8*)0x800E0E2C)
#define VOICE_READ  (*(volatile u32*)0x800E0DE4)
#define TXT_GLOBALS ((volatile u32*)0x800CBD60)   /* 0x800CBD60~0x800CBD83 9 낱말, +4·+8 = 글 대기열 머리·꼬리 */

u32 osGetCount(void);
void func_15042D94(s32 x, s32 y, s32 flags, const u8* text);

static s32 last_num = -1;
static u32 last_count, last_read, elapsed;

RECOMP_HOOK("func_15043384") void kr_voice_subs(void* dl) {
    u32 now, num, read, ent;
    volatile u32* e;
    fix_thunks();
    if (*(volatile u32*)BASE != MAGIC) {
        return;
    }
    if (VOICE_PLAY == 0) {
        last_num = -1;
        return;
    }
    num = (u32)(s32)VOICE_NUM;
    read = VOICE_READ;
    now = osGetCount();
    if ((s32)num != last_num || read < last_read) {
        last_num = (s32)num;
        last_count = now;
        elapsed = 0;
    } else {
        u32 d = (now - last_count) >> 10;
        elapsed += d;
        last_count += d << 10;
    }
    last_read = read;
    if (num >= SUB_N) {
        return;
    }
    ent = SUB_IDX[num];
    if (ent == 0) {
        return;
    }
    for (e = (volatile u32*)ent; ; e += 3) {
        if (elapsed < e[0]) {
            return;                         /* 아직 시작 전 (끝 표시 0xFFFFFFFF 포함) */
        }
        if (elapsed < e[1]) {
            break;
        }
    }
    {
        u32 save[9];
        int i;
        for (i = 0; i < 9; i++) {
            save[i] = TXT_GLOBALS[i];
        }
        TXT_GLOBALS[0] = 0xFFFFFFFFu;       /* 색 흰 */
        TXT_GLOBALS[6] = 0;                 /* 0x800CBD78 */
        TXT_GLOBALS[8] = 0x3F800000u;       /* 크기 1.0 */
        func_15042D94(SUB_X, SUB_Y, 0x81, (const u8*)e[2]);   /* 0x80 그림자 + 1 가운데 */
        for (i = 0; i < 9; i++) {
            if (i != 1 && i != 2) {         /* ★+4·+8 되돌리면 방금 넣은 줄이 사라진다 */
                TXT_GLOBALS[i] = save[i];
            }
        }
    }
}
