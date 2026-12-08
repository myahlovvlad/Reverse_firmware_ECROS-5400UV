.syntax unified
.thumb
.section .hook, "ax", %progbits
    bl session_step
.section .hook_half, "ax", %progbits
    bl curve_half_receive
.section .hook_dispatch, "ax", %progbits
    bl curve_dispatch
