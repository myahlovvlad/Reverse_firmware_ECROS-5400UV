ENTRY(session_step)

SECTIONS
{
    .hook 0x08004E56 : { *(.hook) }
    .hook_half 0x0800675A : { *(.hook_half) }
    .hook_dispatch 0x080041A2 : { *(.hook_dispatch) }
    .text 0x08009000 : { *(.text*) *(.rodata*) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.note*) *(.comment*) }
}
