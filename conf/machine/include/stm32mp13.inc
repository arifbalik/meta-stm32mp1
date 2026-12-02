# STM32MP131/133/135, any variant (the variant comes from the board's device tree)
SOC_FAMILY = "stm32mp1:stm32mp13"
UBOOT_MACHINE ?= "stm32mp13_defconfig"
require conf/machine/include/stm32mp1.inc

# no GPU on STM32MP13x: weston (core-image-weston) renders with pixman instead of GL in software (mesa)
PACKAGECONFIG:append:pn-weston-init = " use-pixman"
