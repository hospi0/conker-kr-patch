#!/bin/sh
# 한글 모드 빌드: 먼저  python tools/build_recomp.py  (patch.bps · src/krblob.bin · src/krdata.h)
set -e
cd "$(dirname "$0")"
ZIG=/c/claude/utils/zig-x86_64-windows-0.17.0/zig.exe
TOOL=../../../dk64-kr-patch/recomp/tools/RecompModTool.exe
CFLAGS="-target mips -mips2 -mabi=32 -O2 -fno-jump-tables -G0 -mno-abicalls -mno-odd-spreg -mno-check-zero-division -fomit-frame-pointer -ffast-math -fno-builtin-memset -fno-builtin-memcpy -funsigned-char -ffunction-sections -nostdinc -Wall -Wno-incompatible-library-redeclaration -Wno-unused-parameter -Werror=section -I include -I src"
mkdir -p build/pad bin
$ZIG clang $CFLAGS -c src/kr.c -o build/kr.o
$ZIG clang -target mips -mips2 -mabi=32 -G0 -mno-abicalls -c src/glyph.s -o build/glyph.o
$ZIG ld.lld build/kr.o build/glyph.o -nostdlib -T mod.ld -Map build/mod.map --unresolved-symbols=ignore-all --emit-relocs -e 0 -gc-sections --no-nmagic -o build/mod.elf
$ZIG cc -target x86_64-windows-gnu -O2 -shared -o bin/conker_korean_fix.dll native/kr_fix.c
# 개인용 패드 스테이트판(L3 저장·R3 불러오기) — 배포 묶음엔 안 들어감
$ZIG cc -target x86_64-windows-gnu -O2 -shared -DPAD_STATES -o build/pad/conker_korean_fix.dll native/kr_fix.c
rm -f bin/conker_korean_fix.lib bin/conker_korean_fix.pdb
$TOOL mod.toml bin
ls -l bin/
