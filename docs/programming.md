# Programming over USB

A PC can program a board over USB even when every boot device on it is empty. This is how an empty eMMC, NOR
or NAND gets its first image, and it also writes an SD card without a card reader. The PC needs only `dfu-util`.

## How it works

1. With the boot switches set to USB, the boot ROM waits for BL2 on the board's USB OTG port.
2. The PC sends a BL2 that was built for USB (`USB_PROGRAMMER`). BL2 takes the FIP from the PC and starts OP-TEE
   and U-Boot from RAM.
3. U-Boot sees that it was started over USB and runs its `stm32prog` command. `stm32prog` takes a flash layout
   from the PC, then the files that the layout names, and writes them to the boot device.

All three stages use DFU, so `dfu-util` talks to each of them.

## What the build deploys

Put `USB_PROGRAMMER` into the machine's `STM32MP_BOOT_DEVICES`, next to the devices the board boots from.
[meta-stm32mp1-bsp]'s kits have it. The build then deploys these files in
`deploy/images/<machine>/trusted-firmware-a/`:

| File | Purpose |
|---|---|
| `tf-a-<TF-A dt>-usb_programmer.stm32` | The BL2 that the boot ROM loads over USB |
| `fip.bin` | The FIP, the same one that goes onto the boot device |
| `flashlayout-<device>.tsv` | One flash layout per boot device. It lists what to write and where |

This layer writes the layouts for the two block devices, as long as `STM32MP_BOOT_DEVICES` has a programmer
(`USB_PROGRAMMER`, or `UART_PROGRAMMER` for [programming over UART](further-configuration.md#programming-over-uart)).
Without one, the build leaves them out, because each layout starts with the programmer's BL2:

| Layout | What it writes |
|---|---|
| `flashlayout-sdmmc.tsv` | The `.wic` image to the SD card (`mmc0`) |
| `flashlayout-emmc.tsv` | BL2 to both eMMC boot partitions, and the `.wic` image to the user area (`mmc1`) |

Both layouts send the same file: the machine's single `.wic` image. `WKS_FILE` sets the partitions of that image,
so an image for an eMMC needs `WKS_FILE = "stm32mp1-emmc.wks.in"`. See [image layouts](image-layouts.md).

After it has written BL2 to an eMMC boot partition, `stm32prog` enables boot from that partition with
`mmc partconf`. It writes `fsbl2` last, so boot partition 2 is the enabled one at the end.

`mmc0` and `mmc1` are U-Boot's device numbers on ST's kits. A board that numbers its devices differently brings
its own layout from its board layer. A layout for NOR or NAND always comes from the board layer in the same way, see
[A layout for NOR or NAND](#a-layout-for-nor-or-nand).

## Writing a board

### What you need

- You have built a machine that has `USB_PROGRAMMER` in `STM32MP_BOOT_DEVICES`.
- The PC has `dfu-util` 0.9 or later.
- A USB cable connects the PC to the board's USB OTG port. The boot ROM listens on that port only.
- The board's serial console runs at 115200 baud. Programming works without it, but each stage reports there.

`dfu-util` needs access to the USB device. Run it as root, or add a udev rule for the boot ROM's ID:

```
# /etc/udev/rules.d/50-stm32-dfu.rules
SUBSYSTEM=="usb", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="df11", TAG+="uaccess"
```

### The steps

Three programs take turns on the same USB port: the boot ROM, BL2, and U-Boot. Each one shows up as the DFU
device `0483:df11`, takes what the next one needs, and hands over.

1. Set the boot pins to 000, which is the position with all boot switches off on ST's kits. The boot ROM then
   waits for BL2 on USB and on UART.
2. Connect the cable and reset the board. `dfu-util -l` lists the boot ROM.
3. Send BL2. The boot ROM loads it into RAM. On the STM32MP13, `dfu-util -e` then ends the download, and the boot
   ROM starts BL2. The STM32MP15's boot ROM starts BL2 when the download is complete, without `-e`.
4. Send the FIP. BL2 loads it into RAM. `dfu-util -e` ends the download, and BL2 starts OP-TEE and U-Boot from
   there. `dfu-util` may end that command with "can't detach". You can ignore that message.
5. U-Boot sees that it was started over USB and runs `stm32prog`. Its alternate setting 0 is now `@FlashLayout`.
   Send the flash layout to it and end with `-e`. U-Boot reads the layout and comes back with one alternate
   setting per partition.
6. Send each file to its partition's setting, in the order of the layout's Id column. U-Boot writes to the boot
   device while it receives, so `dfu-util`'s progress bar is the write's progress.
7. End with `-e`. U-Boot prints "Download done" on the console.
8. Set the boot pins to the device you wrote, and reset the board.

Between two stages the USB device disappears for a moment and comes back. If `dfu-util` reports that it found no
device, wait a second and repeat the command. From version 0.10 on, `-w` makes it wait by itself.

### Example: an SD card

These commands write an SD card on an STM32MP13. Run them in `deploy/images/<machine>/`:

```bash
cd tmp-*/deploy/images/<machine>
# boot ROM: BL2
dfu-util -d 0483:df11 -a 0 -D trusted-firmware-a/tf-a-<TF-A dt>-usb_programmer.stm32
dfu-util -d 0483:df11 -a 0 -e
# BL2: the FIP; -e starts OP-TEE and U-Boot ("can't detach" is fine)
dfu-util -d 0483:df11 -a 0 -D trusted-firmware-a/fip.bin
dfu-util -d 0483:df11 -a 0 -e
# U-Boot: the flash layout
dfu-util -d 0483:df11 -a 0 -D trusted-firmware-a/flashlayout-sdmmc.tsv
dfu-util -d 0483:df11 -a 0 -e
# U-Boot: the files, one alternate setting each
dfu-util -d 0483:df11 -a 0 -D core-image-full-cmdline-<machine>.rootfs.wic
dfu-util -d 0483:df11 -a 0 -e
```

| Option | Meaning |
|---|---|
| `-d 0483:df11` | The USB ID. All three stages use the same one |
| `-a <n>` | The alternate setting, which selects what the file is for |
| `-D <file>` | Download the file to the board |
| `-e` | Detach. It tells the stage that the download is complete |

Writing runs at about 2 MB/s, so a 360 MB image takes about three minutes.

### The alternate settings

The setting numbers of the boot ROM and BL2 depend on the SoC:

| SoC | BL2 | `-e` after BL2 | The FIP |
|---|---|---|---|
| STM32MP13 | 0 | Yes | 0 |
| STM32MP15 | 1, shown as `@FSBL` | No | 3, shown as `@Partition3` |

On both SoCs, `-a 0 -e` after the FIP starts U-Boot.

U-Boot's settings come from the flash layout. After U-Boot has read the layout, `dfu-util -l` lists them:

- U-Boot gives one setting to each line whose IP is not `none`, numbered from 0 in the order of the layout's Id
  column. Lines that U-Boot does not write, such as `PE` and `PED` lines, get a setting too.
- The first two lines of a layout only go to RAM, so they get no setting.
- Each setting has a name like `@fsbl1/0x04/1*4Me`. It holds the name, the Id, the size, and `e` for a line that
  U-Boot writes or `a` for any other.
- Up to three more settings follow at the end: `@virtual`, `@OTP` and `@PMIC`.

### Example: an eMMC

`flashlayout-emmc.tsv` writes three things, so U-Boot offers three settings: 0 and 1 for BL2 in the two boot
partitions, and 2 for the image. Build the image with `WKS_FILE = "stm32mp1-emmc.wks.in"` first. These commands
write the eMMC on an STM32MP15:

```bash
dfu-util -d 0483:df11 -a 1 -D trusted-firmware-a/tf-a-<TF-A dt>-usb_programmer.stm32
dfu-util -d 0483:df11 -a 3 -D trusted-firmware-a/fip.bin
dfu-util -d 0483:df11 -a 0 -e
dfu-util -d 0483:df11 -a 0 -D trusted-firmware-a/flashlayout-emmc.tsv
dfu-util -d 0483:df11 -a 0 -e
dfu-util -d 0483:df11 -a 0 -D trusted-firmware-a/tf-a-<TF-A dt>-emmc.stm32
dfu-util -d 0483:df11 -a 1 -D trusted-firmware-a/tf-a-<TF-A dt>-emmc.stm32
dfu-util -d 0483:df11 -a 2 -D <image>-<machine>.rootfs.wic
dfu-util -d 0483:df11 -a 0 -e
```

### When it does not work

| What you see | Likely cause |
|---|---|
| `dfu-util -l` lists nothing after a reset | The boot pins are not at 000, or the cable is not in the OTG port |
| "Cannot open DFU device" | No permission. Run as root or add the udev rule |
| "No DFU capable USB device available" between two commands | The next stage is not up yet. Repeat the command |
| U-Boot stops with "Bad address" or "Bad size" | A flash layout does not match U-Boot's MTD partitions, see [A layout for NOR or NAND](#a-layout-for-nor-or-nand) |

### Fuses and the PMIC

**Never write to `@OTP` or `@PMIC`.** `@OTP` (Id 0xF2) programs the SoC's one-time-programmable fuses. A fuse
write cannot be undone, and a wrong value can stop the SoC from booting for good. `@PMIC` (0xF4) writes the PMIC's
non-volatile memory. `@virtual` (0xF1) is the protocol's command channel. None of the three is needed to write a
boot device.

## The flash layout format

A flash layout is a text file with one line per partition and tabs between the columns. U-Boot's `stm32prog`
parses it. The parser is in `arch/arm/mach-stm32mp/cmd_stm32prog/` in U-Boot's source.

This is `flashlayout-emmc.tsv` as the build writes it for the STM32MP157F-EV1:

```
#Opt	Id	Name	Type	IP	Offset	Binary
-	0x01	fsbl-boot	Binary	none	0x0	tf-a-stm32mp157f-ev1-usb_programmer.stm32
-	0x03	fip-boot	FIP	none	0x0	fip.bin
P	0x04	fsbl1	Binary	mmc1	boot1	tf-a-stm32mp157f-ev1-emmc.stm32
P	0x05	fsbl2	Binary	mmc1	boot2	tf-a-stm32mp157f-ev1-emmc.stm32
P	0x10	emmc	RawImage	mmc1	0x0	<image>-stm32mp157f-ev1.rootfs.wic
```

The first two lines are what the boot ROM and BL2 load into RAM. The next two write BL2 to the eMMC boot
partitions, and the last one writes the image to the user area.

| Column | Meaning |
|---|---|
| Opt | What U-Boot does with the line, see [the Opt column](#the-opt-column) |
| Id | The phase id, once per file, see [the Id column](#the-id-column) |
| Name | The partition's name |
| Type | What the partition holds, see [the Type column](#the-type-column) |
| IP | The device: `none`, `mmc<n>`, `nor<n>`, `nand<n>` or `spi-nand<n>` |
| Offset | In bytes. `boot1` and `boot2` stand for the eMMC boot partitions |
| Binary | The file to send. U-Boot ignores this column |

In this layer's layouts, `<image>` in the Binary column stands for the image recipe, for example
`core-image-full-cmdline`.

### The Opt column

| Opt | What U-Boot does |
|---|---|
| `-` | U-Boot does not write the line |
| `P` | U-Boot writes the partition |
| `PE` | U-Boot keeps the partition as it is |
| `PED` | U-Boot erases the partition |

### The Id column

- 0x01 and 0x03 are BL2 and the FIP that go to RAM.
- Partitions take Ids up to 0xF0. ST's layouts number the boot partitions from 0x04 and the others from 0x10.
- U-Boot sorts the lines by Id, so their order in the file is free.

### The Type column

The type is one of `Binary`, `Binary(<n>)`, `FIP`, `ENV`, `FWU_MDATA`, `ESP`, `FileSystem`, `RawImage` or `System`.
Two of them change how U-Boot writes:

- `Binary(<n>)` writes <n> copies of BL2 to a flash device.
- On NOR and NAND, `System` is a UBI image. U-Boot leaves out its empty pages and erases the rest of the partition.
- On an SD card or eMMC, `System` marks the partition bootable.

U-Boot skips bad blocks in every write to NOR or NAND.

## A layout for NOR or NAND

NOR and NAND have no partition table. Their partitions are the MTD partitions in the board's U-Boot device tree,
so only the board layer can write the layout.

To add one, put `flashlayout-<device>.tsv` into the `SRC_URI` of the board layer's TF-A bbappend. `<device>` is
`spi_nor`, `spi_nand` or `raw_nand`. A file named with `sdmmc` or `emmc` replaces this layer's own layout of that
name. This layer installs the file next to the others. [meta-stm32mp1-bsp] does this for the STM32MP157F-EV1's NOR
and NAND.

`stm32prog` checks the layout against the MTD partitions of U-Boot's device tree, so the layout must match them:

- The layout lists every partition, in the device tree's order and with the same offsets.
- U-Boot takes a partition's size as the distance to the next line. The last partition runs to the end of the
  device.

If the layout does not match, `stm32prog` stops with "Bad address" or "Bad size".

### Where BL2 looks for the FIP

BL2 for a flash device reads the FIP from a fixed offset. TF-A's defaults are 0x80000 in SPI NOR and 0x200000 in
NAND. If the board's FIP partition is somewhere else, set `STM32MP_FIP_OFFSETS` in the machine file, for example
`"SPI_NOR:0x100000"`.

## Linux on a board that boots from flash

Where U-Boot looks for Linux depends on the device it was started from.

### NAND: a root file system in UBI

When U-Boot was started from NAND or SPI NAND, it looks for Linux in UBI. It mounts the volume `boot` of the MTD
partition `UBI` and reads `/boot/extlinux/extlinux.conf` from there.

To build a root file system for that, add this to `local.conf`:

```
IMAGE_FSTYPES:append = " ubi"
UBOOT_EXTLINUX_ROOT = "ubi.mtd=UBI root=ubi0:boot rootfstype=ubifs"
```

- This layer names the volume `boot` (`UBI_VOLNAME`).
- The machine file sets the NAND's geometry for `mkfs.ubifs` and `ubinize` (`MKUBIFS_ARGS`, `UBINIZE_ARGS`).
- The flash layout writes the `.ubi` image to the `UBI` partition with the type `System`.
- Linux finds the `UBI` partition because U-Boot copies its MTD partitions into Linux's device tree.

The `UBOOT_EXTLINUX_ROOT` line is for NAND only. Build SD card and eMMC images without it.

U-Boot keeps its environment in two more UBI volumes, `uboot_config` and `uboot_config_r`. The image does not
have them, so U-Boot starts with its built-in environment and `saveenv` fails.

### NOR: Linux from another device

On a board that boots from NOR, the NOR holds BL2 and the FIP, and Linux comes from another device. When U-Boot was
started from NOR, it does not look in the flash for Linux. U-Boot's environment for ST's STM32MP15 kits then sets
`boot_targets` to `mmc0`, the SD card. Other boards try the devices of their default `boot_targets` in turn.

[meta-stm32mp1-bsp]: https://github.com/arifbalik/meta-stm32mp1-bsp
