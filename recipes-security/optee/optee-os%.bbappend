# OP-TEE's stm32mp1 platform (OPTEEMACHINE) for the SoC of the machine, with the board's device tree embedded.
# SCMI server for clocks, resets and regulators. Outputs tee-header_v2.bin, tee-pager_v2.bin (and
# tee-pageable_v2.bin) for TF-A's FIP. DRAM size and crypto follow the name for boards OP-TEE knows (conf.mk);
# others set them (see README.md). The name matches optee-os and optee-os-tadevkit, which builds the same OP-TEE
# for its TA development kit: both need the same settings, and a board changes OP-TEE in a bbappend of this name.
COMPATIBLE_MACHINE:stm32mp1 = "stm32mp1"
EXTRA_OEMAKE:append:stm32mp1 = " CFG_EMBED_DTB_SOURCE_FILE=${STM32MP_OPTEE_DT}.dts"
EXTRA_OEMAKE:append:stm32mp13 = " CFG_STM32MP13=y"
EXTRA_OEMAKE:append:stm32mp15 = " CFG_STM32MP15=y"

# the board's own device trees (*.dts, *.dtsi in SRC_URI)
do_compile:prepend:stm32mp1() {
	find ${UNPACKDIR} -maxdepth 1 -name '*.dts*' -exec install -m 0644 -t ${S}/core/arch/arm/dts {} +
}
