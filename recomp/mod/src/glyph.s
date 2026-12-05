# 글자 번호 함수 func_15042C40 갈아끼우기 — 호출처의 글 포인터(t7 그리기 / s2 폭 재기)를 C 로 넘긴다.
# ★원래 함수가 안 건드린 레지스터(a3·t5·s*·ra)는 보존 — 호출처가 기대고 있다(N64 판 실기).
    .set noreorder
    .set noat
    .section .recomp_patch, "axR", @progbits
    .balign 4
    .global func_15042C40
    .type func_15042C40, @function
func_15042C40:
    addiu   $sp, $sp, -0x28
    sw      $ra, 0x18($sp)
    sw      $a3, 0x1C($sp)
    sw      $t5, 0x20($sp)
    move    $a1, $t7
    jal     kr_glyph
    move    $a2, $s2
    lw      $ra, 0x18($sp)
    lw      $a3, 0x1C($sp)
    lw      $t5, 0x20($sp)
    jr      $ra
    addiu   $sp, $sp, 0x28
    .size func_15042C40, . - func_15042C40

    .section .data
    .balign 16
    .global kr_blob
kr_blob:
    .incbin "src/krblob.bin"
