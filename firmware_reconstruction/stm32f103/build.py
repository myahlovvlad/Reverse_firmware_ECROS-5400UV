"""Build the editable STM32F103C8T6 project with Arm GNU Toolchain."""

import argparse
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(__file__).resolve().parent / "5300_prot"
OUTPUT = ROOT / ".toolchain" / "v5300-f103"


def build(output, renode=False, usb_echo=False):
    gcc = shutil.which("arm-none-eabi-gcc")
    objcopy = shutil.which("arm-none-eabi-objcopy")
    size = shutil.which("arm-none-eabi-size")
    if not all((gcc, objcopy, size)):
        raise ValueError("Install Arm GNU Toolchain and add arm-none-eabi tools to PATH.")

    output = output.resolve()
    variant = "renode" if renode else "usb_echo" if usb_echo else "usb"
    objects = output / "obj" / variant
    objects.mkdir(parents=True, exist_ok=True)
    hal = SOURCE / "Drivers/STM32F1xx_HAL_Driver"
    cmsis = SOURCE / "Drivers/CMSIS"
    includes = [
        SOURCE / "Inc", hal / "Inc", hal / "Inc/Legacy", cmsis / "Include",
        cmsis / "Device/ST/STM32F1xx/Include",
    ]
    usb = SOURCE / "Middlewares/ST/STM32_USB_Device_Library"
    usb_platform = {"pc_transport_usb.c", "usb_device.c", "usbd_cdc_if.c", "usbd_conf.c", "usbd_desc.c"}
    app_sources = list(SOURCE.glob("Src/*.c"))
    if renode:
        app_sources = [path for path in app_sources if path.name not in usb_platform]
        app_sources.append(SOURCE.parent / "pc_transport_renode.c")
    else:
        includes += [usb / "Core/Inc", usb / "Class/CDC/Inc"]
        app_sources += list(usb.glob("**/Src/*.c"))
        if usb_echo:
            app_sources.append(SOURCE.parent / "usb_echo.c")
    sources = sorted((*app_sources, *hal.glob("Src/*.c"), *SOURCE.glob("Startup/*.s")))
    if not (SOURCE / "Src/main.c").is_file() or not (hal / "Src/stm32f1xx_hal.c").is_file():
        raise ValueError(f"Incomplete source tree at {SOURCE}")

    arch = ["-mcpu=cortex-m3", "-mthumb"]
    flags = arch + [
        "-Os", "-g", "-ffunction-sections", "-fdata-sections", "-fstack-usage", "-fno-common",
        "-DUSE_HAL_DRIVER", "-DSTM32F103xB", "--specs=nano.specs",
    ] + [f"-I{path}" for path in includes]
    compiled = []
    for source in sources:
        target = objects / f"{source.name}.o"
        subprocess.run([gcc, *flags, "-c", source, "-o", target], check=True)
        compiled.append(target)
    elf = output / f"v5300_f103_{variant}.elf"
    hex_file = elf.with_suffix(".hex")
    subprocess.run([
        gcc, *arch, "--specs=nano.specs", "--specs=nosys.specs",
        "-T", SOURCE / "STM32F103C8TX_FLASH.ld",
        "-Wl,--gc-sections", f"-Wl,-Map={elf.with_suffix('.map')}",
        *(["-Wl,--wrap=loop", "-Wl,--wrap=pc_protocol_init"] if usb_echo else []),
        "-u", "_printf_float", *compiled, "-lm", "-o", elf,
    ], check=True)
    if not renode:
        subprocess.run([objcopy, "-O", "ihex", elf, hex_file], check=True)
    subprocess.run([size, elf], check=True)
    return elf


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    variants = parser.add_mutually_exclusive_group()
    variants.add_argument("--renode", action="store_true", help="Use the virtual CDC byte-stream adapter.")
    variants.add_argument("--usb-echo", action="store_true", help="Build USB CDC echo without the instrument application.")
    arguments = parser.parse_args()
    try:
        print(build(arguments.output, arguments.renode, arguments.usb_echo))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"F103 build failed: {error}\n")


if __name__ == "__main__":
    main()
