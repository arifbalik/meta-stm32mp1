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
EXTRA_OEMAKE:append:stm32mp13 = " STM32MP13=1"
EXTRA_OEMAKE:append:stm32mp15 = " STM32MP15=1 BL32_EXTRA2=${RECIPE_SYSROOT}${nonarch_base_libdir}/firmware/tee-pageable_v2.bin"

# the board's own device trees (*.dts, *.dtsi in SRC_URI)
do_compile:prepend:stm32mp1() {
	find ${UNPACKDIR} -maxdepth 1 -name '*.dts*' -exec install -m 0644 -t ${S}/fdts {} +
}

# a BL2 per boot device: the device is a compile-time choice, so each gets its own build directory
do_compile:append:stm32mp1() {
	for dev in ${STM32MP_BOOT_DEVICES}; do
		lc=$(echo $dev | tr A-Z a-z)
		oe_runmake -C ${S} BUILD_BASE=${B}/$lc STM32MP_$dev=1 all
		install -m 0644 ${B}/$lc/${TFA_PLATFORM}/$(basename ${BUILD_DIR})/tf-a-${STM32MP_TFA_DT}.stm32 \
			${BUILD_DIR}/tf-a-${STM32MP_TFA_DT}-$lc.stm32
	done
}

FILES:${PN}:append:stm32mp1 = " ${FIRMWARE_DIR}/*.stm32"
