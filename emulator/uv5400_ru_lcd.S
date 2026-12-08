.syntax unified
.cpu cortex-m3
.thumb
.section .text

/* Fixed call sites pass an ASCII literal in r2 or r3. The original routine
   receives the same registers and stack arguments after this tail call. */
.macro localized name, argument, text, renderer
.balign 2
.global \name
.thumb_func
\name:
    ldr.w r12, =0x2000027c
    ldrb.w r12, [r12]
    cmp.w r12, #2
    bne 1f
    ldr \argument, =\text
1:  b.w \renderer
.endm

localized ru_length, r3, length, lcd_draw
localized ru_mm, r3, mm, lcd_draw
localized ru_kb, r3, kb, lcd_draw
localized ru_file_k, r2, file_k, format_text
localized ru_file_b, r2, file_b, format_text
localized ru_file_b_small, r2, file_b_small, format_text

.ltorg
length:       .asciz "Дл."
mm:           .asciz "мм"
kb:           .asciz "КБ"
file_k:       .asciz "%0.1fК"
file_b:       .asciz " %ldБ"
file_b_small: .asciz "  %ldБ"
