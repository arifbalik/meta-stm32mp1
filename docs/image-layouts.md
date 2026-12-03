# Image layouts

This layer has two wic layouts in `files/wic/`, one for each block device the STM32MP1 boot ROM boots from. A
machine picks one with `WKS_FILE`.

| Layout | Storage | Boot device |
|---|---|---|
| `stm32mp1-sdcard.wks.in` | SD card | `SDMMC` |
| `stm32mp1-emmc.wks.in` | eMMC | `EMMC` |

Both are GPT, and both boot `/boot/extlinux/extlinux.conf` from the partition named `rootfs`. U-Boot finds it by
its `legacy_boot` attribute, which only `rootfs` has. Linux finds it by its name
(`UBOOT_EXTLINUX_ROOT = "root=PARTLABEL=rootfs"`).

NOR and NAND flash have no wic layout. [NOR and NAND flash](#nor-and-nand-flash) explains how they are written.

## SD card

| Partition | Contents |
|---|---|
| `fsbl1`, `fsbl2` | TF-A BL2 (`tf-a-<TF-A dt>-sdmmc.stm32`), twice. `fsbl1` starts at 17 KiB |
| `fip` | The FIP: OP-TEE, U-Boot and U-Boot's device tree |
| `u-boot-env` | U-Boot's environment |
| `rootfs` | The root file system (ext4, `legacy_boot`) |

The boot ROM finds BL2 by partition name, and falls back to `fsbl2` when `fsbl1` is damaged.

Write the image with a card reader, or [over USB](programming.md) with the card in the board.

## eMMC

An eMMC has a user area and, separate from it, two small boot partitions. The boot ROM reads BL2 from a boot
partition, and everything else is in the user area:

| Area | Contents | Built as |
|---|---|---|
| Boot partitions | TF-A BL2 | `trusted-firmware-a/tf-a-<TF-A dt>-emmc.stm32` |
| User area | `fip` (at 17 KiB), `u-boot-env` and `rootfs` | The `.wic` image |

An eMMC also has an RPMB area. Booting does not use it, and the image has no setting for it. OP-TEE can use it
for secure storage, as [security](security.md#rpmb) describes.

### Writing an empty eMMC

Write it from a PC [over USB](programming.md), with `flashlayout-emmc.tsv`. One pass writes BL2 to both boot
partitions, enables boot from them and writes the image to the user area. The board needs nothing on any other
boot device.

`flashlayout-emmc.tsv` sends the machine's one `.wic` image, whatever its layout. When the machine picks the SD
card layout, build the image with `WKS_FILE = "stm32mp1-emmc.wks.in"`, for example in `local.conf`.

### Updating BL2 from Linux

A board that already runs Linux can write BL2 itself. The `mmc` command comes from mmc-utils, which the images
do not contain. Add it with `IMAGE_INSTALL:append = " mmc-utils"`.

Keep one boot partition with a whole BL2 enabled at all times:

1. Write BL2 to the boot partition that boot is not enabled from.
2. Enable boot from that partition.
3. Write BL2 to the other boot partition.

A power loss at any point then leaves an enabled boot partition with a whole BL2. `mmc extcsd read /dev/mmcblkN`
shows which one is enabled. After a pass over USB it is boot partition 2, which Linux calls `mmcblkNboot1`, so
the commands are:

```bash
echo 0 > /sys/block/mmcblkNboot0/force_ro
echo 0 > /sys/block/mmcblkNboot1/force_ro
dd if=tf-a-<TF-A dt>-emmc.stm32 of=/dev/mmcblkNboot0 conv=fsync
mmc bootpart enable 1 1 /dev/mmcblkN
dd if=tf-a-<TF-A dt>-emmc.stm32 of=/dev/mmcblkNboot1 conv=fsync
```

## How the boot stages find their partitions

This applies to the SD card and the eMMC. Each stage loads the next one:

```mermaid
flowchart LR
    rom([Boot ROM]) --> bl2[TF-A BL2] --> fip --> linux[Linux]
    subgraph fip [FIP]
        direction TB
        optee["OP-TEE (BL32)"] --> uboot["U-Boot (BL33)"]
    end
```

BL2 looks for a partition with TF-A's FIP type GUID (`19d5df83-11b0-457b-be2c-7559c13142a5`) first, and for one
named `fip` second. The `fip` partition has both.

U-Boot keeps its environment at the end of `u-boot-env`, as two redundant copies of 0x2000 bytes. Its device tree
names the partition in `u-boot,mmc-env-partition`. U-Boot's device trees for ST's kits name `u-boot-env`. Its
STM32MP157 trees without SCMI name `fip` instead, so a board built with one of them keeps its environment at the
end of `fip`.

Linux reads and writes the same environment with `fw_printenv` and `fw_setenv`. The U-Boot bbappend installs a
matching `/etc/fw_env.config` for them (package `u-boot-env`). A board that keeps its environment elsewhere ships
its own file as `files/<MACHINE>/fw_env.config` next to its U-Boot bbappend. BitBake searches the machine's
directory before this layer's, so the board's file wins. With a [signed kernel](security.md#a-signed-kernel),
U-Boot keeps no environment at all and ignores this partition.

If an SD card and an eMMC both carry this layout, both have a `u-boot-env` and a `rootfs` partition.
`/dev/disk/by-partlabel/u-boot-env` points at whichever was found last, and `root=PARTLABEL=rootfs` can make Linux
mount the root file system of the other device. U-Boot is not affected, because it only reads the device it was
started from. Do not leave such an SD card in a board that boots from its eMMC.

## NOR and NAND flash

SPI NOR, SPI NAND and parallel NAND have no partition table, so there is no single image file for them, and wic
has no layout. Each part of the boot chain is a file of its own, written to its own offset:

| Part | Where it goes | Who reads it |
|---|---|---|
| BL2 (`tf-a-<TF-A dt>-<device>.stm32`) | The start of the flash | The boot ROM |
| The FIP (`fip.bin`) | A fixed offset that is compiled into BL2 | BL2 |
| The root file system | NAND: a UBI partition. NOR: not in the flash | U-Boot, then Linux |

The offsets come from the MTD partitions in the board's U-Boot device tree. The board layer repeats them in a
flash layout, and the PC writes the flash [over USB](programming.md) by that layout.

For a machine with `SPI_NOR`, `SPI_NAND` or `RAW_NAND` in `STM32MP_BOOT_DEVICES`, the build gives you:

- BL2 for each device, in `trusted-firmware-a/`.
- `fip.bin`, the same FIP as for every other boot device.
- The flash layout, `flashlayout-<device>.tsv`, if the board layer has one.
- The root file system as a UBI image, if `IMAGE_FSTYPES` has `ubi`.

The programming documentation has the details:

- [A layout for NOR or NAND](programming.md#a-layout-for-nor-or-nand) describes how a board adds its flash layout
  and sets the FIP's offset.
- [Linux on a board that boots from flash](programming.md#linux-on-a-board-that-boots-from-flash) describes
  where U-Boot looks for Linux when it starts from NAND or from NOR, and how to build the UBI image for NAND.
