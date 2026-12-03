# the board's device tree (OF_UPSTREAM) instead of the defconfig's default; TF-A's FIP takes u-boot.bin (BL33)
# and the DTB separately (BL33_CFG / HW_CONFIG)
EXTRA_OEMAKE:append:stm32mp1 = " DEVICE_TREE=st/${STM32MP_UBOOT_DT}"
do_deploy:append:stm32mp1() {
	install -m 0644 ${B}/u-boot.dtb ${DEPLOYDIR}/u-boot.dtb
}

# the board's own device trees (*.dts, *.dtsi in SRC_URI): *-u-boot.dtsi where U-Boot adds it automatically,
# the rest next to the upstream ST device trees
do_compile:prepend:stm32mp1() {
	find ${UNPACKDIR} -maxdepth 1 -name '*-u-boot.dtsi' -exec install -m 0644 -t ${S}/arch/arm/dts {} +
	find ${UNPACKDIR} -maxdepth 1 -name '*.dts*' ! -name '*-u-boot.dtsi' -exec install -m 0644 -t ${S}/dts/upstream/src/arm/st {} +
}

# fw_printenv/fw_setenv's /etc/fw_env.config for the image layouts' u-boot-env partition; OE-core's u-boot.inc
# installs it into u-boot-env, next to /etc/u-boot-initial-env
FILESEXTRAPATHS:prepend:stm32mp1 := "${THISDIR}/files:"
SRC_URI:append:stm32mp1 = " file://fw_env.config"

# the SoC's peripherals that one SoC's defconfig has and the other's lacks
SRC_URI:append:stm32mp13 = " file://stm32mp13.cfg"
SRC_URI:append:stm32mp15 = " file://stm32mp15.cfg"

# signed FIT (STM32MP_SIGNED_FIT, conf/machine/include/stm32mp1.inc): after the SoC fragments, which it overrides.
# uboot-sign adds the public key to ${B}/u-boot.dtb and rebuilds u-boot.bin from it before do_deploy, so both the
# u-boot.bin and the u-boot.dtb in TF-A's FIP carry the key.
SRC_URI:append:stm32mp1 = "${@oe.utils.conditional('STM32MP_SIGNED_FIT', '1', ' file://stm32mp1-signed-fit.cfg', '', d)}"
python () {
    if d.getVar('STM32MP_SIGNED_FIT') != '1' or d.getVar('BB_WORKERCONTEXT') == '1':
        return
    if d.getVar('STM32MP_TRUSTED_BOARD_BOOT') != '1':
        bb.warn("STM32MP_SIGNED_FIT is 1 but STM32MP_TRUSTED_BOARD_BOOT is not: nothing verifies the U-Boot that "
                "checks the FIT, so a replaced U-Boot boots any kernel.")
    if d.getVar('FIT_GENERATE_KEYS') == '1':
        bb.warn("STM32MP_SIGNED_FIT signs with a key the build made in %s (FIT_GENERATE_KEYS). For a product, "
                "set UBOOT_SIGN_KEYDIR and UBOOT_SIGN_KEYNAME to your own key and FIT_GENERATE_KEYS = \"0\"."
                % d.getVar('UBOOT_SIGN_KEYDIR'))
}
