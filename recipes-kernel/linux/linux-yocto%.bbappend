# only for STM32MP1 machines: kernel-yocto checksums every directory of the search path that holds fragments, so
# an unscoped path would change the kernel's task signatures for every machine
FILESEXTRAPATHS:prepend:stm32mp1 := "${THISDIR}/files:"

# linux-yocto for STM32MP1 machines: multi_v7_defconfig (conf/machine/include/stm32mp1.inc) cut down to the SoC.
# The name matches every linux-yocto recipe (also linux-yocto-dev).
COMPATIBLE_MACHINE:stm32mp1 = "stm32mp1"
SRC_URI:append:stm32mp1 = " file://stm32mp1.cfg"
# STM32MP13x has a single core: SMP off
SRC_URI:append:stm32mp13 = " file://stm32mp13.cfg"

# the board's own device trees (*.dts, *.dtsi in SRC_URI). In do_configure, not do_compile as in the other
# stages: the name also matches linux-yocto-fitimage, whose do_compile is a Python function
do_configure:prepend:stm32mp1() {
	find ${UNPACKDIR} -maxdepth 1 -name '*.dts*' -exec install -m 0644 -t ${S}/arch/arm/boot/dts/st {} +
}
