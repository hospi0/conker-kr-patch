// 개인용(배포판엔 안 넣음, 하스피 12-05 «엑박패드 L3 R3»): 엑스박스 패드 L3 = 세이브 스테이트 저장(F5) · R3 = 불러오기(F7)
// Reloaded 의 스테이트 기능은 SDL 키다운(F5/F6/F7) 이벤트 감시만 본다 → XInput 으로 L3/R3 눌림 순간을 잡아
// SDL2.dll 의 SDL_PushEvent 로 F5/F7 키다운·키업을 넣는다(이벤트 감시는 PushEvent 때 불림 → 창 포커스 무관).
// build.sh PAD=1 일 때 kr_fix.c 끝에 #include 된다.
#include <xinput.h>

typedef DWORD (WINAPI *XGetState)(DWORD, XINPUT_STATE*);
typedef int (__cdecl *SdlPush)(void*);

static void push_key(SdlPush push, uint32_t type, uint32_t scancode, uint32_t sym) {
    uint8_t ev[56] = {0};                       /* SDL_Event (SDL2) */
    *(uint32_t*)(ev + 0) = type;                /* SDL_KEYDOWN 0x300 / SDL_KEYUP 0x301 */
    ev[12] = type == 0x300;                     /* state */
    ev[13] = 0;                                 /* repeat */
    *(uint32_t*)(ev + 16) = scancode;
    *(uint32_t*)(ev + 20) = sym;
    push(ev);
}

static DWORD WINAPI pad_thread(void* arg) {
    HMODULE xi = LoadLibraryA("xinput1_4.dll");
    XGetState get;
    SdlPush push = 0;
    WORD prev[4] = {0};
    (void)arg;
    if (!xi) xi = LoadLibraryA("xinput9_1_0.dll");
    if (!xi) return 0;
    get = (XGetState)GetProcAddress(xi, "XInputGetState");
    if (!get) return 0;
    for (;;) {
        DWORD i;
        Sleep(16);
        if (!push) {
            HMODULE sdl = GetModuleHandleA("SDL2.dll");
            if (sdl) push = (SdlPush)GetProcAddress(sdl, "SDL_PushEvent");
            if (!push) continue;
        }
        for (i = 0; i < 4; i++) {
            XINPUT_STATE s;
            WORD b, down;
            if (get(i, &s) != ERROR_SUCCESS) { prev[i] = 0; continue; }
            b = s.Gamepad.wButtons;
            down = b & ~prev[i];
            prev[i] = b;
            if (down & XINPUT_GAMEPAD_LEFT_THUMB) {     /* L3 → F5 저장 */
                push_key(push, 0x300, 62, 0x4000003E);
                push_key(push, 0x301, 62, 0x4000003E);
            }
            if (down & XINPUT_GAMEPAD_RIGHT_THUMB) {    /* R3 → F7 불러오기 */
                push_key(push, 0x300, 64, 0x40000040);
                push_key(push, 0x301, 64, 0x40000040);
            }
        }
    }
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD reason, LPVOID r) {
    (void)h; (void)r;
    if (reason == DLL_PROCESS_ATTACH) CloseHandle(CreateThread(NULL, 0, pad_thread, NULL, 0, NULL));
    return TRUE;
}
