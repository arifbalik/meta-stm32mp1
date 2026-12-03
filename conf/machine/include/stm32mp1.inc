# Common to all STM32MP1 boards, included through stm32mp13.inc or stm32mp15.inc: the SoC family and how the boot
# stages hand over, no board choices. A board's machine file sets what README.md lists. Defaults are ?=, because
# recipes set some of these with ?= too (OPTEEMACHINE, KERNEL_EXTRA_FEATURES, ...): a board sets its own before the
# require, or with = after it. Only this layer's STM32MP_* variables are ??=.
require conf/machine/include/soc-family.inc

DEFAULTTUNE ?= "cortexa7thf-neon-vfpv4"
require conf/machine/include/arm/armv7a/tune-cortexa7.inc

# device tree name, the same in every stage unless a board names one per stage: the projects do not all have the
# same files (TF-A has no -scmi ones), and a board changes only the stages it needs to
STM32MP_DT ??= "${MACHINE}"
STM32MP_TFA_DT ??= "${STM32MP_DT}"
STM32MP_OPTEE_DT ??= "${STM32MP_DT}"
STM32MP_UBOOT_DT ??= "${STM32MP_DT}"
STM32MP_LINUX_DT ??= "${STM32MP_DT}"
# boot devices, one TF-A BL2 each (tf-a-<dt>-<device>.stm32): any of SDMMC EMMC SPI_NOR SPI_NAND RAW_NAND
# USB_PROGRAMMER UART_PROGRAMMER
STM32MP_BOOT_DEVICES ??= ""
# where BL2 finds the FIP in a flash device when it is not at TF-A's default (SPI NOR 0x80000, NAND 0x200000), as
# device:offset pairs, for example "SPI_NOR:0x100000"
STM32MP_FIP_OFFSETS ??= ""
# "1": TF-A trusted boot, BL2 verifies the FIP's images against certificates that the build signs with
# STM32MP_ROT_KEY (an ECDSA P-256 private key file, PEM; unset: TF-A makes new keys in every build)
STM32MP_TRUSTED_BOARD_BOOT ??= "0"
STM32MP_ROT_KEY ??= ""
# "1": U-Boot boots only a signed FIT image (kernel, device tree, initramfs if any) from /boot/fitImage of the
# partition named rootfs on the SD card or eMMC it booted from, with a fixed boot command and no stored environment
# (docs/security.md). Meant with STM32MP_TRUSTED_BOARD_BOOT, which verifies the U-Boot that holds the public key.
STM32MP_SIGNED_FIT ??= "0"

SERIAL_CONSOLES ?= "115200;ttySTM0"

# mainline Linux (multi_v7_defconfig cut down to STM32MP1, the board's dtb) booted by U-Boot's extlinux.conf
PREFERRED_PROVIDER_virtual/kernel ?= "linux-yocto"
KERNEL_DEVICETREE ?= "st/${STM32MP_LINUX_DT}.dtb"
KBUILD_DEFCONFIG ?= "multi_v7_defconfig"
KCONFIG_MODE ?= "alldefconfig"
KERNEL_EXTRA_FEATURES ?= ""
MACHINE_EXTRA_RRECOMMENDS += "kernel-modules"

PREFERRED_PROVIDER_virtual/bootloader ?= "u-boot"
# no extlinux.conf with a signed FIT (STM32MP_SIGNED_FIT): U-Boot's boot command is fixed
UBOOT_EXTLINUX ?= "${@oe.utils.conditional('STM32MP_SIGNED_FIT', '1', '0', '1', d)}"
UBOOT_EXTLINUX_CONSOLE ?= "console=ttySTM0,115200"
UBOOT_EXTLINUX_FDT ?= "../${STM32MP_LINUX_DT}.dtb"
# the root partition's name in this layer's image layouts (files/wic)
UBOOT_EXTLINUX_ROOT ?= "root=PARTLABEL=rootfs"
# a root file system in NAND (IMAGE_FSTYPES "ubi"): U-Boot boots from volume "boot" of the MTD partition "UBI"
UBI_VOLNAME ?= "boot"
# extlinux.conf boots the kernel and DTB from /boot; UEFI boot (UBOOT_EXTLINUX = "0") has them in a UKI on the ESP
MACHINE_ESSENTIAL_EXTRA_RDEPENDS += "${@oe.utils.conditional('UBOOT_EXTLINUX', '1', 'kernel-image kernel-devicetree u-boot-extlinux', '', d)}"

# signed FIT (STM32MP_SIGNED_FIT), with OE-core's FIT and U-Boot signing variables. Plain defaults rather than an
# override, because kernel-signing-keys-native reads them too. linux-yocto-fitimage puts /boot/fitImage in the image;
# U-Boot gets the public key in its DTB (uboot-sign) and a fixed boot command (recipes-bsp/u-boot). The keys live
# in UBOOT_SIGN_KEYDIR; with FIT_GENERATE_KEYS the build makes them there when they are missing.
UBOOT_SIGN_ENABLE ?= "${STM32MP_SIGNED_FIT}"
UBOOT_SIGN_KEYDIR ?= "${TOPDIR}/fit-keys"
UBOOT_SIGN_KEYNAME ?= "fit"
UBOOT_SIGN_IMG_KEYNAME ?= "fit-img"
FIT_GENERATE_KEYS ?= "${STM32MP_SIGNED_FIT}"
FIT_CONF_DEFAULT_DTB ?= "${STM32MP_LINUX_DT}.dtb"
# the kernel's place in the FIT, as U-Boot's kernel_addr_r
UBOOT_LOADADDRESS ?= "0xc2000000"
UBOOT_ENTRYPOINT ?= "0xc2000000"
KERNEL_CLASSES:append = "${@oe.utils.conditional('STM32MP_SIGNED_FIT', '1', ' kernel-fit-extra-artifacts', '', d)}"
MACHINE_ESSENTIAL_EXTRA_RDEPENDS += "${@oe.utils.conditional('STM32MP_SIGNED_FIT', '1', 'linux-yocto-fitimage', '', d)}"

# TF-A (BL2 + FIP) and OP-TEE come from meta-arm (bbappends in recipes-bsp, recipes-security); every image needs
# them built, the wic ones need them deployed first
OPTEEMACHINE ?= "stm32mp1"
# OP-TEE's test suite (xtest), which meta-arm marks incompatible with every machine
COMPATIBLE_MACHINE:pn-optee-test ?= "stm32mp1"
EXTRA_IMAGEDEPENDS += "trusted-firmware-a"
do_image_wic[depends] += "trusted-firmware-a:do_deploy"
