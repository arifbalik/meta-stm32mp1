# One FIP with OP-TEE (BL32) and U-Boot (BL33 + its DTB as HW_CONFIG), and one BL2 with the STM32 header per boot
# device in STM32MP_BOOT_DEVICES (TF-A builds one boot device into a BL2: docs/plat/st/stm32mpus.rst), for the SoC
# of the machine (so any device tree name works). Flags from TF-A docs/plat/st/stm32mp1.rst, except
# BL33: with AARCH32_SP=optee, BL2 starts OP-TEE with arg2=0 ("No DT supported", bl2_plat_setup.c) and OP-TEE
# relays that r2 to U-Boot, so U-Boot never gets the HW_CONFIG address and falls back to the DTB appended at its
# _end: u-boot.bin (TFA_UBOOT) has one, u-boot-nodtb.bin does not and dies before its console comes up.
COMPATIBLE_MACHINE:stm32mp1 = "stm32mp1"
TFA_PLATFORM:stm32mp1 = "stm32mp1"
TFA_UBOOT:stm32mp1 = "1"
TFA_BUILD_TARGET:stm32mp1 = "fip"
TFA_INSTALL_TARGET:stm32mp1 = "fip ${@' '.join('tf-a-${STM32MP_TFA_DT}-%s.stm32' % dev.lower() for dev in (d.getVar('STM32MP_BOOT_DEVICES') or '').split())}"
DEPENDS:append:stm32mp1 = " optee-os"

EXTRA_OEMAKE:append:stm32mp1 = " \
    ARCH=aarch32 ARM_ARCH_MAJOR=7 DTB_FILE_NAME=${STM32MP_TFA_DT}.dtb AARCH32_SP=optee \
    BL32=${RECIPE_SYSROOT}${nonarch_base_libdir}/firmware/tee-header_v2.bin \
    BL32_EXTRA1=${RECIPE_SYSROOT}${nonarch_base_libdir}/firmware/tee-pager_v2.bin \
    BL33_CFG=${DEPLOY_DIR_IMAGE}/u-boot.dtb \
    "
# trusted boot (STM32MP_TRUSTED_BOARD_BOOT): the FIP gets certificates for its images (ECDSA P-256, TF-A's choice
# for this platform) and BL2 verifies them, on MP13 in the PKA and HASH hardware
EXTRA_OEMAKE:append:stm32mp1 = "${@' TRUSTED_BOARD_BOOT=1 GENERATE_COT=1' if d.getVar('STM32MP_TRUSTED_BOARD_BOOT') == '1' else ''}"
EXTRA_OEMAKE:append:stm32mp1 = "${@' ROT_KEY=${STM32MP_ROT_KEY}' if d.getVar('STM32MP_TRUSTED_BOARD_BOOT') == '1' and d.getVar('STM32MP_ROT_KEY') else ''}"
# without STM32MP_ROT_KEY, TF-A makes a new root key in every build, and a board whose OTP holds the hash of one
# build's key does not boot the next build. Said once at parse time, not again in every task's worker.
python () {
    if d.getVar('BB_WORKERCONTEXT') == '1':
        return
    if d.getVar('STM32MP_TRUSTED_BOARD_BOOT') == '1' and not d.getVar('STM32MP_ROT_KEY'):
        bb.warn("STM32MP_TRUSTED_BOARD_BOOT is 1 but STM32MP_ROT_KEY is not set: TF-A signs this build with a new "
                "root key. Do not fuse its hash: the next build has another key and will not boot on that board.")
}
EXTRA_OEMAKE:append:stm32mp13 = " STM32MP13=1"
EXTRA_OEMAKE:append:stm32mp15 = " STM32MP15=1 BL32_EXTRA2=${RECIPE_SYSROOT}${nonarch_base_libdir}/firmware/tee-pageable_v2.bin"

# the board's own device trees (*.dts, *.dtsi in SRC_URI)
do_compile:prepend:stm32mp1() {
	find ${UNPACKDIR} -maxdepth 1 -name '*.dts*' -exec install -m 0644 -t ${S}/fdts {} +
}

# a BL2 per boot device: the device is a compile-time choice, so each gets its own build directory, and so does
# the FIP's offset in a flash device (STM32MP_FIP_OFFSETS)
do_compile:append:stm32mp1() {
	for dev in ${STM32MP_BOOT_DEVICES}; do
		lc=$(echo $dev | tr A-Z a-z)
		offset=
		for o in ${STM32MP_FIP_OFFSETS}; do
			case $o in $dev:*) offset=STM32MP_FORCE_MTD_START_OFFSET=${o#*:} ;; esac
		done
		oe_runmake -C ${S} BUILD_BASE=${B}/$lc STM32MP_$dev=1 $offset all
		install -m 0644 ${B}/$lc/${TFA_PLATFORM}/$(basename ${BUILD_DIR})/tf-a-${STM32MP_TFA_DT}.stm32 \
			${BUILD_DIR}/tf-a-${STM32MP_TFA_DT}-$lc.stm32
	done
}

FILES:${PN}:append:stm32mp1 = " ${FIRMWARE_DIR}/*.stm32 ${FIRMWARE_DIR}/*.tsv"

# a flash layout per boot device for U-Boot's stm32prog, to write the device over USB (docs/programming.md): one
# line per partition (option, phase id, name, type, device, offset, file), the device numbered as U-Boot does (mmc0
# the SD card, mmc1 the eMMC). U-Boot reads the first six columns, the file column says what to send. The two lines
# with device "none" are what the boot ROM and BL2 load before U-Boot: the programmer BL2 (USB_PROGRAMMER, else
# UART_PROGRAMMER) and the FIP. This layer writes the SD card and eMMC layouts when STM32MP_BOOT_DEVICES has a
# programmer; a flash device's layout must list the MTD partitions of the board's U-Boot device tree, so the board
# brings it as flashlayout-<device>.tsv in SRC_URI (and can replace this layer's ones the same way).
do_compile:append:stm32mp1() {
	line() { printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$@"; }
	prog=
	case " ${STM32MP_BOOT_DEVICES} " in
	*" USB_PROGRAMMER "*) prog=usb_programmer ;;
	*" UART_PROGRAMMER "*) prog=uart_programmer ;;
	esac
	for dev in ${STM32MP_BOOT_DEVICES}; do
		lc=$(echo $dev | tr A-Z a-z)
		bl2=tf-a-${STM32MP_TFA_DT}-$lc.stm32
		wic="<image>-${MACHINE}.rootfs.wic"
		if [ -e ${UNPACKDIR}/flashlayout-$lc.tsv ]; then
			install -m 0644 ${UNPACKDIR}/flashlayout-$lc.tsv ${BUILD_DIR}/
			continue
		fi
		case $dev in
		SDMMC|EMMC) ;;
		*) continue ;;
		esac
		if [ -z "$prog" ]; then
			bbnote "no flashlayout-$lc.tsv: STM32MP_BOOT_DEVICES has no USB_PROGRAMMER or UART_PROGRAMMER"
			continue
		fi
		{
			line "#Opt" Id Name Type IP Offset Binary
			line - 0x01 fsbl-boot Binary none 0x0 tf-a-${STM32MP_TFA_DT}-$prog.stm32
			line - 0x03 fip-boot FIP none 0x0 fip.bin
			if [ $dev = SDMMC ]; then
				line P 0x10 sdcard RawImage mmc0 0x0 "$wic"
			else
				line P 0x04 fsbl1 Binary mmc1 boot1 $bl2
				line P 0x05 fsbl2 Binary mmc1 boot2 $bl2
				line P 0x10 emmc RawImage mmc1 0x0 "$wic"
			fi
		} > ${BUILD_DIR}/flashlayout-$lc.tsv
	done
}

do_install:append:stm32mp1() {
	find ${BUILD_DIR} -maxdepth 1 -name 'flashlayout-*.tsv' -exec install -m 0644 -t ${D}${FIRMWARE_DIR} {} +
}
