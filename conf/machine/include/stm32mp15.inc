# STM32MP151/153/157, any variant (the variant comes from the board's device tree)
SOC_FAMILY = "stm32mp1:stm32mp15"
UBOOT_MACHINE ?= "stm32mp15_defconfig"
require conf/machine/include/stm32mp1.inc
