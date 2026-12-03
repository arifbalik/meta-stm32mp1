# meta-stm32mp1

[![CI](https://github.com/arifbalik/meta-stm32mp1/actions/workflows/ci.yml/badge.svg?branch=blacksail)](https://github.com/arifbalik/meta-stm32mp1/actions/workflows/ci.yml)
[![TF-A CVEs](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Farifbalik%2Fmeta-stm32mp1%2Fbadges%2Fcve-trusted-firmware-a.json)](https://github.com/arifbalik/meta-stm32mp1/actions/workflows/ci.yml)
[![OP-TEE CVEs](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Farifbalik%2Fmeta-stm32mp1%2Fbadges%2Fcve-optee-os.json)](https://github.com/arifbalik/meta-stm32mp1/actions/workflows/ci.yml)
[![U-Boot CVEs](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Farifbalik%2Fmeta-stm32mp1%2Fbadges%2Fcve-u-boot.json)](https://github.com/arifbalik/meta-stm32mp1/actions/workflows/ci.yml)
[![Linux CVEs](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Farifbalik%2Fmeta-stm32mp1%2Fbadges%2Fcve-linux-yocto.json)](https://github.com/arifbalik/meta-stm32mp1/actions/workflows/ci.yml)
[![Yocto Project 6.1 blacksail](https://img.shields.io/badge/Yocto_Project-6.1_blacksail-2a7ab0)](https://docs.yoctoproject.org)
[![MIT license](https://img.shields.io/badge/license-MIT-blue)](COPYING.MIT)

STM32MP1 support for the Yocto Project, built entirely from upstream sources.

An STM32MP135F-DK (an open development board) with trusted boot and a signed kernel, from its serial console:
BL2 checks the FIP, U-Boot checks the kernel and its device tree, and Linux starts.

```
NOTICE:  BL2: v2.15.0(release):v2.15.0
NOTICE:  TRUSTED_BOARD_BOOT support enabled
NOTICE:  BL2: Booting BL32
I/TC: OP-TEE version: 4.10.0 (gcc version 16.2.0 (GCC)) #1 Fri Apr 17 09:49:20 UTC 2026 arm
...
U-Boot 2026.07 (Jul 06 2026 - 23:50:43 +0000)
...
Loading Environment from nowhere... OK
...
## Loading kernel (any) from FIT Image at c4400000 ...
   Using 'conf-stm32mp135f-dk-plus.dtb' configuration
   Verifying Hash Integrity ... sha256,rsa2048:fit+ OK
...
   Verifying Hash Integrity ... sha256+ OK
## Loading fdt (any) from FIT Image at c4400000 ...
   Using 'conf-stm32mp135f-dk-plus.dtb' configuration
   Verifying Hash Integrity ... sha256,rsa2048:fit+ OK
...
   Verifying Hash Integrity ... sha256+ OK
...
Starting kernel ...
...
stm32mp135f-dk login:
```

meta-stm32mp1 builds the boot chain and kernel for STMicroelectronics' STM32MP13x and STM32MP15x SoCs without
vendor layers or forks: TF-A and OP-TEE come from meta-arm, U-Boot and linux-yocto from OpenEmbedded-Core.

This layer has no recipes and no machines of its own. It ships bbappends that apply only to STM32MP1 machines,
SoC include files, a kernel configuration fragment and image layouts. Boards come from a board layer, such as
[meta-stm32mp1-bsp], which has ST's kits and takes other boards too.

The boot ROM loads TF-A BL2, and BL2 loads the FIP, which holds OP-TEE, U-Boot and U-Boot's device tree. OP-TEE
runs the secure world. With device trees that use SCMI, as the MP13 trees and the MP15 `-scmi` trees do, OP-TEE is
also the SCMI server for clocks, resets and regulators. U-Boot boots Linux from `/boot/extlinux/extlinux.conf`, or, with a signed kernel,
from the FIT image `/boot/fitImage`.

## Features

- TF-A BL2, OP-TEE, U-Boot and Linux each build from their own project's device tree. A board can use upstream's
  tree where it fits and its own where it does not.
- A machine needs one include for its SoC, `stm32mp13.inc` or `stm32mp15.inc`, and a few variables.
- A kernel fragment reduces `multi_v7_defconfig` to the STM32MP1 and keeps every upstream SoC driver, built in or
  as a module.
- The SD card and eMMC images (wic, GPT) hold the FIP. The SD card image also holds the TF-A BL2. On eMMC, BL2
  goes to the boot partitions, outside the image.
- Flash layouts for U-Boot's `stm32prog` let a PC write an SD card or eMMC over USB with `dfu-util`. A board's
  own layout writes SPI NOR or NAND the same way.
- With trusted boot (`STM32MP_TRUSTED_BOARD_BOOT`), TF-A signs the FIP and BL2 verifies it.
- With a signed kernel (`STM32MP_SIGNED_FIT`), U-Boot boots only a signed FIT image of the kernel and its device
  tree. With trusted boot as well, BL2 checks U-Boot and U-Boot checks the kernel.
- `linux-yocto-rt` builds a PREEMPT_RT kernel for the same configuration.
- A firmware TPM, kernel trusted keys sealed by OP-TEE and OP-TEE's test suite are each ready to switch on.

## SoC coverage

This layer covers the parts of each SoC that the upstream projects support. Further configuration lists what is
left to a board or a product.

| | STM32MP13x | STM32MP15x |
|---|---|---|
| Boot chain: TF-A BL2, OP-TEE, U-Boot | Yes | Yes |
| Linux | Yes, single core | Yes, both cores |
| Boot from SD card, eMMC, SPI NOR, SPI NAND, raw NAND | Yes | Yes |
| Programming over USB or UART | Yes | Yes |
| GPU | The SoC has none | Linux's etnaviv driver is built. User space needs mesa's etnaviv driver ([further configuration](docs/further-configuration.md#the-stm32mp157s-gpu)) |
| Cortex-M4 | The SoC has none | Linux can load and start firmware. This layer has no firmware for it ([further configuration](docs/further-configuration.md#cortex-m4-firmware-on-the-stm32mp15)) |

## Dependencies

| Layer | URI | Branch for blacksail | Branch for master |
|---|---|---|---|
| bitbake | https://git.openembedded.org/bitbake | 2.20 | master |
| openembedded-core (`meta`) | https://git.openembedded.org/openembedded-core | blacksail | master |
| meta-arm (`meta-arm`, `meta-arm-toolchain`) | https://git.yoctoproject.org/meta-arm | blacksail | master |

This layer supports blacksail (Yocto Project 6.1, the stable branch of this layer) and master. Build on
`blacksail`. `master` follows the upstream master branches for development and can stop parsing when upstream
changes, until this layer catches up. wrynose (6.0 LTS) is not supported: its U-Boot cannot boot the STM32MP13 (see
[docs/board-porting.md](docs/board-porting.md#known-limitations)).

This layer needs no distro layer: it builds with OpenEmbedded-Core's `nodistro` and with Poky.

## Quick start

Add this layer and its dependencies to `bblayers.conf`:

```bash
bitbake-layers add-layer meta-arm/meta-arm-toolchain meta-arm/meta-arm meta-stm32mp1
```

Then write a machine in your board layer. A minimal one:

```
# conf/machine/myboard.conf
require conf/machine/include/stm32mp13.inc      # or stm32mp15.inc
STM32MP_BOOT_DEVICES ?= "SDMMC USB_PROGRAMMER"
IMAGE_FSTYPES ?= "wic wic.bmap"
WKS_FILE ?= "stm32mp1-sdcard.wks.in"
```

With `MACHINE = "myboard"` and a device tree named `myboard` in TF-A, OP-TEE, U-Boot and Linux, any image builds.
OP-TEE takes the DRAM size and the crypto drivers from the device tree name only for the boards it knows, so set
them for `myboard` before you boot it (see
[docs/board-porting.md](docs/board-porting.md#dram-size-and-crypto-drivers)).

The build writes its output to `deploy/images/myboard/`. The `.wic` image there goes onto an SD card. The boot
chain is also there on its own, in `trusted-firmware-a/`: `fip.bin`, one TF-A BL2 per boot device and the flash
layouts for programming over USB.

## Machine configuration

A board sets these variables. They are weak defaults (`??=`), so a board's `?=` wins whether it comes before or
after the `require`.

| Variable | Default | Meaning |
|---|---|---|
| `STM32MP_DT` | `${MACHINE}` | Device tree name used by every stage, unless a stage has its own name below |
| `STM32MP_TFA_DT` | `${STM32MP_DT}` | TF-A: `fdts/<name>.dts` and `fdts/<name>-fw-config.dts` |
| `STM32MP_OPTEE_DT` | `${STM32MP_DT}` | OP-TEE: `core/arch/arm/dts/<name>.dts`, embedded in OP-TEE |
| `STM32MP_UBOOT_DT` | `${STM32MP_DT}` | U-Boot: `st/<name>.dts` from `dts/upstream`, plus `arch/arm/dts/<name>-u-boot.dtsi` if present. Deployed as `u-boot.dtb`, which goes into the FIP |
| `STM32MP_LINUX_DT` | `${STM32MP_DT}` | Linux: `st/<name>.dts`; sets `KERNEL_DEVICETREE` and `UBOOT_EXTLINUX_FDT` |
| `STM32MP_BOOT_DEVICES` | empty | Boot devices, any of `SDMMC EMMC SPI_NOR SPI_NAND RAW_NAND USB_PROGRAMMER UART_PROGRAMMER`. Each one gets its own BL2, deployed as `trusted-firmware-a/tf-a-<TF-A dt>-<device>.stm32` with the device name in lower case. Empty: only the FIP is built. `USB_PROGRAMMER` adds programming over USB ([docs/programming.md](docs/programming.md)) |
| `STM32MP_FIP_OFFSETS` | empty | Where BL2 finds the FIP in a flash device when it is not at TF-A's default (SPI NOR 0x80000, NAND 0x200000), as `device:offset` pairs, for example `SPI_NOR:0x100000` |
| `STM32MP_TRUSTED_BOARD_BOOT` | `0` | `1`: BL2 verifies the FIP's images against signed certificates ([docs/security.md](docs/security.md)) |
| `STM32MP_ROT_KEY` | empty | Root of trust key that signs the certificates: path of an ECDSA P-256 private key (PEM). Empty: TF-A makes new keys in every build, and the build warns |
| `STM32MP_SIGNED_FIT` | `0` | `1`: U-Boot boots only a signed FIT image from `/boot/fitImage`, with a fixed boot command and no stored environment ([docs/security.md](docs/security.md#a-signed-kernel)) |
| `WKS_FILE` | unset | Image layout: `stm32mp1-sdcard.wks.in` or `stm32mp1-emmc.wks.in` ([docs/image-layouts.md](docs/image-layouts.md)) |

The other settings in the includes are plain `?=`, because recipes set some of them with `?=` too
(`OPTEEMACHINE`, `KERNEL_EXTRA_FEATURES`). Change those with `?=` before the `require`, or with `=` after it.

The SoC (MP13 or MP15) comes from the include and reaches TF-A and OP-TEE as a build flag, so any device tree
name builds. OP-TEE still takes the DRAM size and the crypto drivers from the name for the boards it knows. Any
other name gets 1 GB of DRAM and the crypto drivers on, unless the board sets them (see
[docs/board-porting.md](docs/board-porting.md#dram-size-and-crypto-drivers)).

The include also sets `SOC_FAMILY`, which gives you the overrides `stm32mp1` and `stm32mp13` or `stm32mp15`. The
part number (131/133/135, 151/153/157, A/C/D/F) follows from the SoC files the board's device tree includes.

U-Boot boots the kernel through `extlinux.conf` from the root file system. With `STM32MP_SIGNED_FIT = "1"` it boots
`/boot/fitImage` instead. A board that boots another way (for example UEFI) sets `UBOOT_EXTLINUX = "0"`, and this
layer leaves `extlinux.conf` and the device tree out of `/boot`. The kernel image still comes in with `kernel-modules`, because every module depends on the kernel, which
recommends its image. `RRECOMMENDS:${KERNEL_PACKAGE_NAME}-base = ""` keeps it out as well.

## Documentation

| Topic | |
|---|---|
| [Board porting](docs/board-porting.md) | Your own device trees in each stage, OP-TEE settings, the watchdog, U-Boot, firmware TPM, known limitations |
| [Kernel](docs/kernel.md) | What the kernel fragment changes and why, and how a board adds its own |
| [Image layouts](docs/image-layouts.md) | The SD card and eMMC partition layouts, NOR and NAND flash, U-Boot's environment |
| [Programming over USB](docs/programming.md) | Writing an SD card, eMMC, NOR or NAND from a PC with `dfu-util`, flash layouts, a root file system in NAND |
| [Security](docs/security.md) | Trusted boot, the signed kernel, FIP encryption, OTP fuses, secure storage, OP-TEE's defaults |
| [Further configuration](docs/further-configuration.md) | Features that upstream has and this layer leaves to you: why, and how to turn each one on. Other boot chains |

## Layer check

`yocto-check-layer` checks this layer as a software layer, since it has no machines. It skips layers that are
already in the build, so run it from a plain `oe-init-build-env` directory with the other layers given as
`--dependency`.

## Maintainers

- arifbalik <arifbalik@outlook.com>

## Contributing

Send patches against `blacksail` to the maintainer with `git send-email`, subject prefix `[meta-stm32mp1][PATCH]`.
Follow the Yocto Project's [patch guidelines](https://docs.yoctoproject.org/contributor-guide/submit-changes.html),
and run `yocto-check-layer` before sending.

Keep to the rules of this layer:

- Use upstream sources only. A change that needs a vendor fork belongs in a board layer.
- Add no recipes. This layer holds only bbappends, configuration, config fragments and device trees.
- Keep upstream defaults unless the hardware needs something else. Product choices belong in the image or distro.

## Security

Report vulnerabilities privately by email to the maintainer, see [SECURITY.md](SECURITY.md).

## License

MIT, see [COPYING.MIT](COPYING.MIT).

[meta-stm32mp1-bsp]: https://github.com/arifbalik/meta-stm32mp1-bsp
