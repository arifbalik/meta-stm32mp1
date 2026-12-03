# Kernel

This layer builds linux-yocto from `multi_v7_defconfig` (`KBUILD_DEFCONFIG`) and its own configuration fragment,
`recipes-kernel/linux/files/stm32mp1.cfg`. The fragment cuts the generic ARMv7 configuration down to the
STM32MP1.

The bbappend is named `linux-yocto%.bbappend`, so it applies to every linux-yocto recipe: `linux-yocto`,
`linux-yocto-dev`, `linux-yocto-rt` and `linux-yocto-tiny`. A board's kernel bbappend should use the same name.

`linux-yocto-tiny` still builds a different kernel from this configuration, because it applies it over
`allnoconfig`. `linux-yocto-rt` builds the same kernel with real-time preemption (see
[Real time](#real-time-with-linux-yocto-rt)).

## What the fragment does

### Turned off

- The other SoC families and, with them, their drivers.
- The Ethernet, PMIC and panel drivers that `multi_v7_defconfig` builds in for other SoCs' boards.

### Turned on

- What `multi_v7_defconfig` only gets through the other families' options: VFP, NEON, HIGHMEM, regulators, the
  watchdog core, mailbox, SRAM, and the USB EHCI and OHCI platform drivers.
- Full preemption (`PREEMPT`), as in ST's kernel.

### Built in

- The STM32MP1 peripheral drivers that `multi_v7_defconfig` has as modules or not at all: IPCC, the Cortex-M4
  loader (`STM32_RPROC`), hwspinlock, timers and PWM, ADC, DFSDM, DAC, HASH, CRYP, SPI, the LTDC display
  controller and DSI, FDCAN, the OTP and VREFBUF.
- SPI NAND on the QSPI (`MTD_SPI_NAND`), like `multi_v7_defconfig`'s SPI NOR, raw NAND and UBI.

The display has to be built in to be up before weston starts. As a module it loads too late, and weston fails.

### Modules

These stay modules, because their subsystems are modules in `multi_v7_defconfig`: the camera (DCMI, DCMIPP), audio
(SAI, I2S, SPDIFRX, DFSDM audio) and counters. CEC and the MP157 GPU (etnaviv) stay modules too, as
`multi_v7_defconfig` builds those drivers.

The fragment adds these as modules:

- Linux's driver for OP-TEE's firmware TPM (`TCG_FTPM_TEE`), next to `multi_v7_defconfig`'s `TCG_TPM=m`.
- Kernel trusted keys sealed by OP-TEE (`TRUSTED_KEYS_TEE`), and dm-crypt. See [Trusted keys](#trusted-keys) for
  what the image needs.
- CoreSight trace for the SoC's ETM, ETF, TPIU, CTI and, on the MP15, the STM (System Trace Macrocell).
- The Cortex-M4's RPMsg serial port (`RPMSG_TTY`).
- The sigma-delta modulator that DFSDM reads (`SD_ADC_MODULATOR`).

### Trusted keys

The kernel also builds `TRUSTED_KEYS_TPM` and seals with the first trust source it finds, trying the TPM before
OP-TEE. With the firmware TPM on, give the `trusted` module `source=tee`, for example with
`KERNEL_MODULE_PROBECONF += "trusted"` and `module_conf_trusted = "options trusted source=tee"`.

The OP-TEE build has to include the trusted application as an early TA, with
`CFG_IN_TREE_EARLY_TAS:append:pn-optee-os = " trusted_keys/f04a0fe7-1f5d-4b9b-abf7-619b85b4ce8c"`. The kernel
finds it through OP-TEE's device enumeration, which lists only pseudo TAs and early TAs. A TA that `tee-supplicant`
loads from the root file system, such as meta-arm's `optee-os-ta`, is not listed, and the kernel does not use it.

### Result

The fragment was resolved against Linux 7.2 and 6.18. On 7.2, built-in symbols go from 2966 to 1596, and modules
from 946 to 546. The `ptest` distro feature adds linux-yocto's test features, and with them a few more of each. A
symbol that a kernel version does not have only gives a warning. `STM32_DBG_BUS`, for example, is not in
6.18.

## Single core on the STM32MP13

The STM32MP13 has one Cortex-A7 core, so its machines also get `stm32mp13.cfg`, which turns off SMP.
`multi_v7_defconfig` builds for up to 16 CPUs, and a uniprocessor kernel avoids the cost of locking, IPIs and CPU
hotplug. The STM32MP15 machines keep SMP for the two cores of the STM32MP153 and STM32MP157.

## Real time with linux-yocto-rt

`linux-yocto-rt` builds from linux-yocto's `preempt-rt` branch. The kernel-cache turns on `PREEMPT_RT` only in its
`preempt-rt` kernel type, and a machine built from a defconfig never includes that type. Without help, the RT
recipe would build a kernel with ordinary full preemption.

This layer's `linux-yocto-rt_%.bbappend` adds one more fragment, `preempt-rt.cfg`, which turns on `PREEMPT_RT` and
the `EXPERT` option it depends on. `EXPERT` changes the defaults of three options (`NAMESPACES`, `RFKILL_INPUT` and
`DEBUG_MEMORY_INIT`), so the fragment sets them back. The RT kernel then differs from the standard one only in
how it preempts.

Select it in the machine, the distro or `local.conf`:

```
PREFERRED_PROVIDER_virtual/kernel = "linux-yocto-rt"
```

`rt-tests` (with `cyclictest`) and `stress-ng` measure the latency under load.

## Driver coverage

The configuration covers every `compatible` in the SoC device trees
(`stm32mp131/133/135.dtsi`, `stm32mp13xc/xf.dtsi`, `stm32mp151/153/157.dtsi`, `stm32mp15xc/xf.dtsi`) and in ST's own
MP13 trees. Every device with a driver in Linux 7.2 has it built in or as a module.

The CRC unit (`st,stm32f7-crc`) has no driver in Linux 7.2.

ST's trees also have a few things that upstream Linux does not:

- CPU idle power domains (`st,stm32mp-pm-domain`).
- The TAMP backup registers as NVMEM, with reboot modes (`st,stm32mp15-tamp-nvram`).
- The DDR performance counters (`st,stm32mp131-ddr-pmu`).

## Firewall

This layer leaves the firewall to the product. To add one, put linux-yocto's `features/netfilter/netfilter.scc`
and `features/nf_tables/nf_tables.scc` into `KERNEL_FEATURES`.

Linux keeps the legacy iptables tables behind a switch of their own (`NETFILTER_XTABLES_LEGACY`), and that switch
stays off. `iptables-nft` and `nft` both work on nf_tables.

## A board's own fragment

A board adds a fragment for its own chips, such as PHYs, panels, touchscreens, sensors and I/O expanders. The
fragment goes into the board's own `linux-yocto%.bbappend`. [meta-stm32mp1-bsp]'s
`recipes-kernel/linux/files/stm32mp135f-dk.cfg` is an example.

Give the board layer a higher priority than this one, so that its fragment applies after the SoC's.

## Modules in the image

The fragment builds many drivers as [modules](#modules). Whether an image has them depends on the image recipe.

This layer asks for all of them. It puts `kernel-modules`, the package that pulls in every module, into
`MACHINE_EXTRA_RRECOMMENDS`. OpenEmbedded-Core's `packagegroup-base` installs what that variable names, so an
image gets the modules only if it has `packagegroup-base`:

| Image | Modules |
|---|---|
| `core-image-base`, `core-image-weston`, `core-image-sato` and every other image that keeps `core-image`'s default packages | All |
| `core-image-minimal`, `core-image-full-cmdline` | None |

An image without modules still boots, and it has what the fragment builds in, such as the SD card, Ethernet, USB
host and the display. It has no Wi-Fi, Bluetooth, camera, audio or USB gadget, because those drivers are
modules.

To change what an image gets:

| Goal | Setting |
|---|---|
| All modules, in an image that has none | `IMAGE_INSTALL:append = " kernel-modules"` |
| Single modules | `IMAGE_INSTALL:append = " kernel-module-brcmfmac"`, with one package per module |
| No modules, in an image that has them | `MACHINE_EXTRA_RRECOMMENDS:remove = "kernel-modules"` |

udev loads a module when the device tree has a device for it. A module without a device, such as `g_ether`,
needs `KERNEL_MODULE_AUTOLOAD`.

[meta-stm32mp1-bsp]: https://github.com/arifbalik/meta-stm32mp1-bsp
