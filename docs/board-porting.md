# Board porting

A board layer adds its machine and device trees on top of meta-stm32mp1. Some boards also need a few OP-TEE,
U-Boot or kernel settings. The [README](../README.md) lists the machine variables.

## Device trees per stage

TF-A, OP-TEE, U-Boot and Linux each build their own device tree, and the four projects do not ship the same
files. On the STM32MP15, for example, OP-TEE, U-Boot and Linux recommend the `-scmi` trees, and TF-A has none.

So each stage has its own variable for the device tree name: `STM32MP_TFA_DT`, `STM32MP_OPTEE_DT`,
`STM32MP_UBOOT_DT` and `STM32MP_LINUX_DT`. All four default to `STM32MP_DT`. A board that changes only some
stages names its own tree for those and keeps upstream's tree for the rest.

[meta-stm32mp1-bsp] does this for the STM32MP157F kits, whose trees OP-TEE does not have: their
`STM32MP_OPTEE_DT` names the `-scmi` tree of the STM32MP157C kit on the same board.

### Adding your own device trees

Add the `*.dts` and `*.dtsi` files to the stage's `SRC_URI`. This layer copies them into the stage's device tree
directory before the stage compiles:

| Stage | Copied to |
|---|---|
| TF-A | `fdts/` |
| OP-TEE | `core/arch/arm/dts/` |
| U-Boot | `arch/arm/dts/` for `*-u-boot.dtsi`, `dts/upstream/src/arm/st/` for everything else |
| Linux | `arch/arm/boot/dts/st/` |

Each project carries its own SoC `.dtsi` files, so a board keeps one set of files per stage. Each set goes into
a file of the board layer:

| File in the board layer | Line |
|---|---|
| `recipes-bsp/trusted-firmware-a/trusted-firmware-a_%.bbappend` | `SRC_URI:append:myboard = " file://myboard.dts file://myboard-fw-config.dts"` |
| `recipes-security/optee/optee-os%.bbappend` | `SRC_URI:append:myboard = " file://myboard.dts"` |
| `recipes-bsp/u-boot/u-boot_%.bbappend` | `SRC_URI:append:myboard = " file://myboard-u-boot.dtsi"` |
| `recipes-kernel/linux/myboard-dt.inc` | `SRC_URI:append:myboard = " file://myboard.dts"` |

Each bbappend also adds its `files/` directory to the search path:

```
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
```

For the kernel, scope that line to the machine (`FILESEXTRAPATHS:prepend:myboard := ...`). kernel-yocto checksums
every directory in the search path, so an unscoped entry changes the kernel's task signatures for every machine,
and `yocto-check-layer` reports it.

### One Linux device tree for U-Boot and Linux

U-Boot builds Linux's device trees (`dts/upstream`), so a board's Linux tree serves both. To share it:

1. Put a `.inc` file next to the tree. It sets `FILESEXTRAPATHS` and `SRC_URI` for the tree.
2. Require that file from both the `linux-yocto%.bbappend` and the `u-boot_%.bbappend`:

   ```
   require recipes-kernel/linux/myboard-dt.inc
   ```

bitbake finds the file through `BBPATH`, so neither bbappend needs a `../` path. [meta-stm32mp1-bsp]'s
`recipes-kernel/linux/kit-device-trees.inc` is an example.

## OP-TEE

### One bbappend for both OP-TEE recipes

Name a board's OP-TEE bbappend `optee-os%.bbappend`, as this layer does. bitbake matches a bbappend on the part of
its name before the `%`, so this name applies to `optee-os` and to `optee-os-tadevkit`.

`optee-os-tadevkit` builds the same OP-TEE as `optee-os`, for the development kit that trusted applications and
`optee-test` build against. Both recipes need the same settings.

### DRAM size and crypto drivers

For the boards it knows, OP-TEE takes the DRAM size and the crypto drivers from the device tree name
(`core/arch/arm/plat-stm32mp1/conf.mk`). A board with another name sets them itself in its `optee-os%.bbappend`:

```
EXTRA_OEMAKE:append:myboard = " CFG_DRAM_SIZE=0x20000000"
```

Some boards need more:

- On the MP15, also set `CFG_TZDRAM_START`, for example `0xde000000` with 512 MB.
- On parts without crypto (the A and D variants), add `" CFG_STM32_CRYP=n CFG_STM32_SAES=n"`.
- On the MP15, OP-TEE also chooses the hardware unique key from the fuses by device tree name. Another board adds
  `" CFG_STM32MP15_HUK=y CFG_STM32_HUK_FROM_DT=y"`. OP-TEE then looks for a `huk-otp` nvmem cell under `&bsec` in
  its device tree, so the board's OP-TEE tree declares one, as ST's kit trees do.

### Firmware TPM

meta-arm's `optee-ftpm` builds Microsoft's TPM 2.0 reference implementation into OP-TEE as a trusted application.
To get it:

1. Put `optee-ftpm` into the machine's `MACHINE_FEATURES`.
2. Set `COMPATIBLE_MACHINE:pn-optee-ftpm = "stm32mp1"` in local.conf, the distro or the machine configuration,
   because meta-arm marks the recipe incompatible with every machine except its QEMU and genericarm64 machines.
3. Add `optee-client` to the image. The TPM keeps its state in OP-TEE's secure storage, which `tee-supplicant`
   serves from the root file system.

The kernel fragment already has the Linux driver as a module (`CONFIG_TCG_FTPM_TEE=m`). It binds only when OP-TEE
has the TPM.

The TPM makes OP-TEE, and with it the FIP, larger. The FIP still has to fit the `fip` partition, which is 4 MB.

### Test suite and examples

This layer makes meta-arm's `optee-test` (`xtest`) buildable for STM32MP1 machines. meta-arm marks
`optee-examples` incompatible, and this layer leaves it so. To build it, set
`COMPATIBLE_MACHINE:pn-optee-examples = "stm32mp1"`.

## The watchdog

On the STM32MP13 and the STM32MP15, TF-A's BL2 starts IWDG1 when TF-A's device tree enables `iwdg1`. TF-A's
trees for the STM32MP135F-DK and for ST's STM32MP15 kits enable it with a 32 s timeout. OP-TEE then
owns the watchdog and lets the normal world feed it through an SMC. U-Boot and Linux can feed it only when their
device tree has an enabled `arm,smc-wdt` node. If nothing feeds it, OP-TEE panics with `Watchdog` when the timeout
expires.

In Linux 7.2 the node is `arm_wdt` in `stm32mp131.dtsi`. It is disabled there, and `stm32mp135f-dk.dts` enables
it. Among the STM32MP15 trees, only `stm32mp157f-dk2-scmi.dtsi` has the node.

A board on either SoC needs three checks:

1. Check whether TF-A's device tree enables the `iwdg1` node. That decides whether the watchdog runs.
2. Check that the Linux device tree has an `arm,smc-wdt` node with `status = "okay"`.
3. Check that the kernel configuration has `CONFIG_ARM_SMC_WATCHDOG=y`.

`multi_v7_defconfig` has no driver for this watchdog, so a board that enables `iwdg1` adds
`CONFIG_ARM_SMC_WATCHDOG=y` to its own kernel fragment. This layer leaves that to the board, because not every
board's TF-A tree enables `iwdg1`. [meta-stm32mp1-bsp] does it for its kits.

### Linux 6.18

Linux 6.18's device trees for the STM32MP13 do not have the node. U-Boot's own copy of upstream's trees does, so
U-Boot feeds the watchdog until it starts Linux. Linux then has nothing to feed, and the board resets about 30 s
after U-Boot starts Linux.

A board on 6.18 declares the node in its Linux device tree. Write it as a whole node, as below. A reference to
`arm_wdt` does not build, because 6.18's trees have no such label. The whole node also builds against newer
trees, where it merges with their node. Those trees declare the node disabled, so keep the `status` line:

```dts
/ {
	watchdog {
		compatible = "arm,smc-wdt";
		arm,smc-id = <0xbc000000>;
		timeout-sec = <32>;
		status = "okay";
	};
};
```

### Feeding it

The kernel feeds the watchdog until something opens `/dev/watchdog` (`WATCHDOG_HANDLE_BOOT_ENABLED`). Feeding it
from userspace is the product's choice: the watchdog daemon with sysvinit, or `RuntimeWatchdogSec` with systemd.

## U-Boot

U-Boot builds `stm32mp13_defconfig` or `stm32mp15_defconfig`, with this layer's `stm32mp13.cfg` or
`stm32mp15.cfg` on top. Each fragment adds the options that the other SoC's defconfig already has for the same
peripherals:

| Fragment | Adds |
|---|---|
| `stm32mp13.cfg` | The Ethernet MAC, QSPI with SPI NOR and SPI NAND, the FMC2 NAND controller, SPI, the environment on SPI NOR or in UBI, and `dfu` |
| `stm32mp15.cfg` | PWM and the USB host's OHCI |

On the MP13, U-Boot picks the environment's location by boot device, so SD and eMMC keep their environment where
it was.

Two things stay off, as in `stm32mp13_defconfig`. A board or product fragment can add them:

- The display needs `CONFIG_VIDEO`, `VIDEO_STM32`, `SIMPLE_PANEL`, `VIDEO_STM32_MAX_XRES`/`YRES` for the panel,
  and `SPLASH_SCREEN`. These drivers match the STM32MP135F-DK's LTDC and panel.
- The IWDG driver is `WDT_STM32MP`. With it, U-Boot feeds an IWDG that is already running, but it does not start
  one.

### Why BL33 is `u-boot.bin`

This layer puts `u-boot.bin`, which has U-Boot's device tree appended, into the FIP. TF-A's documentation uses
`u-boot-nodtb.bin` as BL33, which does not boot in this chain.

With OP-TEE as the AArch32 secure monitor (`AARCH32_SP=optee`), TF-A starts OP-TEE with `r2 = 0`, and OP-TEE
passes that on. U-Boot therefore never gets the address of the HW_CONFIG device tree and falls back to the one at
its `_end`. With `u-boot-nodtb.bin` there is none, and U-Boot stops before its console comes up.

## Display

The STM32MP13 has no GPU. Its machines therefore set `use-pixman` for `weston-init`, and weston renders with
pixman instead of software GL.

## Known limitations

### wrynose is not supported

This layer does not support wrynose (Yocto 6.0 LTS). Its U-Boot 2026.01 names SCMI clocks `scmi-N` until first use
(U-Boot commit fdb1bffe282). The MP13 RCC driver then cannot find the parent clocks that OP-TEE provides, UART4
gets no clock rate, and U-Boot stops while probing the serial port.

Upstream fixed this in 7795c5ec6a6 and 213f927a592, first released in v2026.04. blacksail has U-Boot 2026.07.

### One boot chain

This layer builds one boot chain: TF-A BL2, OP-TEE, then U-Boot.
[Further configuration](further-configuration.md#other-boot-chains) describes the alternatives upstream offers.

[meta-stm32mp1-bsp]: https://github.com/arifbalik/meta-stm32mp1-bsp
