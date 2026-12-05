// conker_korean_fix.dll — Conker's Bad Fur Day: Reloaded 의 «썽크 덮어쓰기» 우회 (2026-12-05)
//
// 문제: Reloaded exe 는 증분 링크 썽크(E9 rel32, 5 B 씩 줄지어 있음)를 함수 포인터로 쓴다.
//   런타임(N64ModernRuntime patch_func)은 모드가 갈아끼운·훅 건 함수 포인터 자리에 12 B(movabs rax; jmp rax)를 써서
//   바로 뒤 썽크 두 개를 망가뜨린다 → 그 함수가 불리면 튕김(세이브 화면에서 B = 0xE606).
// 고침: .text 를 디스크의 exe 와 비교해 «원래 E9 썽크였는데 지금 48 B8 … FF E0» 인 자리를 모두 찾고,
//   ① 그 12 B 점프를 썽크가 가리키던 원래 함수 몸체 머리로 옮겨 쓰고(이제 안 쓰는 몸체)
//   ② 썽크 자리 12 B 를 디스크 원본으로 되돌린다(자기 썽크 = 몸체로 가는 원래 점프, 이웃 썽크 복구).
// 모드 코드가 첫 프레임에 kr_fix_thunks 를 한 번 부른다.
#include <windows.h>
#include <stdint.h>

__declspec(dllexport) uint32_t recomp_api_version = 1;

static int done = 0;

static uint8_t* read_exe(DWORD* size) {
    wchar_t path[MAX_PATH];
    HANDLE h;
    uint8_t* buf;
    DWORD got = 0;
    if (!GetModuleFileNameW(NULL, path, MAX_PATH)) return NULL;
    h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING, 0, NULL);
    if (h == INVALID_HANDLE_VALUE) return NULL;
    *size = GetFileSize(h, NULL);
    buf = (uint8_t*)VirtualAlloc(NULL, *size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (buf && (!ReadFile(h, buf, *size, &got, NULL) || got != *size)) {
        VirtualFree(buf, 0, MEM_RELEASE);
        buf = NULL;
    }
    CloseHandle(h);
    return buf;
}

static void write_code(uint8_t* dst, const uint8_t* src, size_t n) {
    DWORD old;
    VirtualProtect(dst, n, PAGE_EXECUTE_READWRITE, &old);
    memcpy(dst, src, n);
    VirtualProtect(dst, n, old, &old);
    FlushInstructionCache(GetCurrentProcess(), dst, n);
}

#define MAXP 256

__declspec(dllexport) void kr_fix_thunks(uint8_t* rdram, void* ctx) {
    uint8_t* base = (uint8_t*)GetModuleHandleW(NULL);
    IMAGE_NT_HEADERS64* nt;
    IMAGE_SECTION_HEADER* sec;
    uint8_t* file;
    DWORD fsize, i, n;
    uint32_t starts[MAXP];
    int np = 0, k;
    (void)rdram; (void)ctx;
    if (done) return;
    done = 1;
    file = read_exe(&fsize);
    if (!file) return;
    nt = (IMAGE_NT_HEADERS64*)(base + ((IMAGE_DOS_HEADER*)base)->e_lfanew);
    if (((IMAGE_NT_HEADERS64*)(file + ((IMAGE_DOS_HEADER*)file)->e_lfanew))->FileHeader.TimeDateStamp != nt->FileHeader.TimeDateStamp) {
        VirtualFree(file, 0, MEM_RELEASE);
        return;
    }
    sec = IMAGE_FIRST_SECTION(nt);
    for (i = 0; i < nt->FileHeader.NumberOfSections; i++, sec++) {
        if (!(sec->Characteristics & IMAGE_SCN_MEM_EXECUTE)) continue;
        n = sec->SizeOfRawData < sec->Misc.VirtualSize ? sec->SizeOfRawData : sec->Misc.VirtualSize;
        if (sec->PointerToRawData + n > fsize) continue;
        {
            uint8_t* m = base + sec->VirtualAddress;
            uint8_t* f = file + sec->PointerToRawData;
            DWORD j;
            for (j = 0; j + 12 <= n && np < MAXP; j++) {
                if (m[j] == f[j]) continue;
                if (f[j] == 0xE9 && m[j] == 0x48 && m[j + 1] == 0xB8 && m[j + 10] == 0xFF && m[j + 11] == 0xE0) {
                    starts[np++] = sec->VirtualAddress + j;
                    j += 11;
                }
            }
        }
        // ① 점프를 원래 몸체로 옮김
        for (k = 0; k < np; k++) {
            uint32_t rva = starts[k];
            uint8_t* t = base + rva;
            uint8_t* fo = file + sec->PointerToRawData + (rva - sec->VirtualAddress);
            int32_t rel = *(int32_t*)(fo + 1);
            uint8_t* body = t + 5 + rel;
            uint8_t jmp[12];
            memcpy(jmp, t, 12);
            if (body < base + sec->VirtualAddress || body + 12 > base + sec->VirtualAddress + n) continue;
            write_code(body, jmp, 12);
        }
        // ② 썽크 자리 원본으로
        for (k = 0; k < np; k++) {
            uint32_t rva = starts[k];
            write_code(base + rva, file + sec->PointerToRawData + (rva - sec->VirtualAddress), 12);
        }
        np = 0;
    }
    VirtualFree(file, 0, MEM_RELEASE);
}

#ifdef PAD_STATES
#include "padstate.c"
#endif
