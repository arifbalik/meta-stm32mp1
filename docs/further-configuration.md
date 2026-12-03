# Further configuration

The [README](../README.md#machine-configuration) lists the variables that every machine sets. The features below
need more than that: configuration in a board layer or a product layer. The last two sections list what no
configuration can add.

## Optional features

Upstream TF-A, OP-TEE, U-Boot and Linux can do more than this layer turns on. For every feature in this section
the code is upstream, and this layer builds it unchanged. What is missing belongs to a board or to a product: a
key, a partition layout, a firmware file or a build flag.

Each entry says what the feature is, why this layer leaves it out, and what you add in your own layer to use it.

### Secure boot on a closed device

On a closed device, the boot ROM starts only a BL2 that was signed with the product's root key, and BL2 starts
only a FIP that was signed with the same key.

This layer builds the signed FIP:

```
STM32MP_TRUSTED_BOARD_BOOT = "1"
STM32MP_ROT_KEY = "/path/to/rot_key.pem"
```

Three steps are left to the product:

1. Sign BL2. This layer has no recipes of its own, so it does not build a signing tool.
   [Security](security.md#signing-bl2) lists the tools.
2. Write the public key hash to OTP. On the STM32MP13 it is the hash of the table of public key hashes in BL2's
   header.
3. Close the device.

The last two are fuse writes that cannot be undone, so they belong in a factory step and not in a build.
[Security](security.md#the-order-for-a-product) has the commands and their order.

### FIP encryption

TF-A can encrypt OP-TEE in the FIP, on the STM32MP13 only. This layer has no variable for it, because the key
would go through the build's configuration and its logs. A product decides where the key comes from.

To use it, add TF-A's flags next to trusted boot, and write the same key to OTP:

```
STM32MP_TRUSTED_BOARD_BOOT = "1"
EXTRA_OEMAKE:append:pn-trusted-firmware-a = " DECRYPTION_SUPPORT=aes_gcm ENCRYPT_BL32=1"
EXTRA_OEMAKE:append:pn-trusted-firmware-a = " ENC_KEY=<key> ENC_NONCE=<nonce>"
```

[Security](security.md#fip-encryption) explains the flags, the key and the limits.

### A signed kernel

Trusted boot ends at U-Boot. U-Boot reads `extlinux.conf`, the kernel and the kernel's device tree from the root
file system and starts them without a check.

Upstream has the pieces for a checked kernel:

| Piece | Where it is |
|---|---|
| A FIT image that holds the kernel and its device tree, signed | OpenEmbedded-Core's `linux-yocto-fitimage` recipe and `kernel-fit-image` class |
| The public key in U-Boot's device tree | OpenEmbedded-Core's `uboot-sign` class, with `UBOOT_SIGN_ENABLE` |
| The check in U-Boot | `CONFIG_FIT_SIGNATURE`. ST's defconfigs have `CONFIG_FIT` only |

U-Boot's device tree is in the FIP, so with trusted boot the root key's signature also covers a public key in it.
A configuration starts like this:

```
# local.conf or the distro
KERNEL_CLASSES += "kernel-fit-extra-artifacts"
UBOOT_SIGN_ENABLE = "1"
UBOOT_SIGN_KEYDIR = "/path/to/keys"
UBOOT_SIGN_KEYNAME = "kernel"
UBOOT_ENTRYPOINT = "0xc0008000"
IMAGE_INSTALL:append = " linux-yocto-fitimage"
UBOOT_EXTLINUX_KERNEL_IMAGE = "../fitImage"
UBOOT_EXTLINUX_FDT = ""
UBOOT_EXTLINUX_FDTDIR = ""
```

```
# a U-Boot fragment in your layer
CONFIG_FIT_SIGNATURE=y
```

OpenEmbedded-Core's default load address for the kernel in the FIT image is 0x20008000, which is not in the
STM32MP1's DDR. `UBOOT_ENTRYPOINT` sets an address in DDR, below the FIT image that U-Boot loads at
`kernel_addr_r` (0xC2000000). `UBOOT_LOADADDRESS` takes the same value.

The two empty `FDT` variables keep a separate device tree out of `extlinux.conf`. With one, U-Boot loads that
file from the root file system and passes it to the kernel without a check, in place of the signed one in the
FIT image. This layer's machine configuration sets `UBOOT_EXTLINUX_FDT`.

The build signs with `kernel.key` and `kernel.crt` in `UBOOT_SIGN_KEYDIR`, and it does not create them. Make them
once:

```
openssl genrsa -F4 -out /path/to/keys/kernel.key 2048
openssl req -batch -new -x509 -key /path/to/keys/kernel.key -out /path/to/keys/kernel.crt
```

For a development build, `FIT_GENERATE_KEYS = "1"` makes OpenEmbedded-Core create them.

With this, the build makes a signed FIT image and a U-Boot that can check it. Whether the check protects anything
depends on two more things. Both are product choices, so this layer leaves the feature out:

- U-Boot has to boot the FIT image and nothing else. `extlinux.conf` names the image through
  `UBOOT_EXTLINUX_KERNEL_IMAGE`, but nothing checks `extlinux.conf` itself, and U-Boot still has `bootz` for a plain
  kernel. A product removes the unchecked paths, fixes the boot command and takes away the console prompt.
- U-Boot reads its environment from the `u-boot-env` partition without a check, and the environment can change the
  boot command. A product builds U-Boot without a stored environment (`CONFIG_ENV_IS_NOWHERE` alone).

A signed kernel also leaves the root file system unchecked. Checking it takes dm-verity, or an initramfs inside the
FIT image.

### Secure storage in the eMMC's RPMB

OP-TEE can keep its secure storage in the eMMC's RPMB area, where old contents cannot be put back. Booting from
eMMC does not need it, and the default storage works without it.

To use it, build OP-TEE with the RPMB file system and give it the eMMC's number in Linux:

```
# recipes-security/optee/optee-os%.bbappend in your layer
EXTRA_OEMAKE:append = " CFG_RPMB_FS=y CFG_RPMB_FS_DEV_ID=1"
```

meta-arm builds `tee-supplicant` with RPMB emulation on, so the RPMB it gives OP-TEE is in memory and not in the
eMMC. Turn the emulation off in your distro or in `local.conf`:

```
EXTRA_OECMAKE:append:pn-optee-client = " -DRPMB_EMU=OFF"
```

This layer leaves it out for three reasons:

- It depends on the board. Not every board has an eMMC, and the eMMC's number differs between boards.
- The RPMB needs a key, and an eMMC takes its key once. OP-TEE writes the key only when it is built with
  `CFG_RPMB_WRITE_KEY=y`, and that write is as final as a fuse write. A layer that turned it on would program
  every eMMC it boots on.
- The key comes from the hardware unique key, so the device has to have its final one first.

[Security](security.md#rpmb) has the details.

### A/B update of the FIP

TF-A can keep two copies of the FIP and choose between them at boot (`PSA_FWU_SUPPORT=1`). It reads the choice
from the FWU metadata in the partitions `metadata1` and `metadata2` and finds the copies by their partition GUID.
U-Boot's FWU multi-bank support writes the metadata when it installs an update.

TF-A BL2 does the fallback to the other copy. While the metadata marks the new copy as not yet accepted, BL2
counts its boots in a TAMP backup register. After three of them, it starts the other copy. U-Boot counts trial
boots as well (`CONFIG_FWU_TRIAL_STATE_CNT`), but only BL2 catches a FIP whose OP-TEE or U-Boot does not start.

BL2 panics when neither metadata partition holds valid metadata. The board then resets and panics again, in a
loop, so the image has to carry the metadata from the start. This layer's image layouts have one `fip` partition,
because an update scheme is a product's choice. To use the feature on an SD card or an eMMC:

1. Pick a fixed UUID for each of the two FIP partitions, and one more for the metadata's location field, which
   TF-A and U-Boot do not read. `uuidgen` makes them.
2. Make the metadata with U-Boot's `mkfwumdata`. TF-A reads only version 2 of the metadata, and it expects two
   banks of one image each. `NR_OF_FW_BANKS` and `NR_OF_IMAGES_IN_FW_BANK` in TF-A's `plat/st/common/common.mk`
   set those numbers. The image type is TF-A's FIP type GUID, and `-g` stores the UUIDs in the byte order of the
   GPT:

   ```
   mkfwumdata -g -v 2 -b 2 -i 1 \
       <location uuid>,19d5df83-11b0-457b-be2c-7559c13142a5,<fip-a uuid>,<fip-b uuid> fwu-mdata.bin
   ```

   OpenEmbedded-Core's `u-boot-tools` does not install `mkfwumdata`. A U-Boot build with
   `CONFIG_TOOLS_MKFWUMDATA=y` in a fragment builds it in its `tools` directory, and `CONFIG_TOOLS_FWUMDATA=y`
   adds `fwumdata`. Setting `CONFIG_FWU_MULTI_BANK_UPDATE` in a fragment does not turn them on: the build merges
   the fragment into a configuration made from the defconfig, where they are already off. Deploy `fwu-mdata.bin` from a
   recipe of your own, and add that recipe's `do_deploy` to the image's `do_image_wic[depends]`, so that wic finds
   the file in the image deploy directory.
3. Copy `files/wic/stm32mp1-sdcard.wks.in` into your layer and set `WKS_FILE` to the copy. Replace its `fip` line,
   which follows `fsbl1` and `fsbl2`, with the four lines below. Keep them in that place, because TF-A reads only
   the first six entries of the GPT. U-Boot finds the metadata partitions by their type GUID, and the metadata
   names the FIP partitions by the UUIDs from step 1:

   ```
   part --source rawcopy --sourceparams="file=fwu-mdata.bin" --part-name metadata1 --part-type 8a7a84a0-8387-40f6-ab41-a8b9a5a60d23 --fixed-size 256K
   part --source rawcopy --sourceparams="file=fwu-mdata.bin" --part-name metadata2 --part-type 8a7a84a0-8387-40f6-ab41-a8b9a5a60d23 --fixed-size 256K
   part --source rawcopy --sourceparams="file=trusted-firmware-a/fip.bin" --part-name fip-a --part-type 19d5df83-11b0-457b-be2c-7559c13142a5 --uuid <fip-a uuid> --fixed-size 4M
   part --source rawcopy --sourceparams="file=trusted-firmware-a/fip.bin" --part-name fip-b --part-type 19d5df83-11b0-457b-be2c-7559c13142a5 --uuid <fip-b uuid> --fixed-size 4M
   ```

4. Build TF-A with the flag. TF-A turns it off again in the USB and UART programmer BL2s.

   ```
   EXTRA_OEMAKE:append:pn-trusted-firmware-a = " PSA_FWU_SUPPORT=1"
   ```

5. Turn on U-Boot's FWU support in a fragment. `CONFIG_FWU_MULTI_BANK_UPDATE` depends on
   `CONFIG_EFI_CAPSULE_ON_DISK`, which ST's defconfigs leave off. Without it, Kconfig drops the FWU option without
   a message. U-Boot installs an update from a UEFI capsule, and its `doc/develop/uefi/fwu_updates.rst` lists the
   capsule options.

   ```
   CONFIG_EFI_CAPSULE_ON_DISK=y
   CONFIG_FWU_MULTI_BANK_UPDATE=y
   CONFIG_FWU_MDATA_GPT_BLK=y
   CONFIG_FWU_MDATA_V2=y
   CONFIG_FWU_NUM_BANKS=2
   CONFIG_FWU_NUM_IMAGES_PER_BANK=1
   ```

6. Give U-Boot's device tree a `fwu-mdata` node that names the storage with the metadata. U-Boot already has the
   node for the STM32MP157C-DK2 and STM32MP157C-EV1, pointing at the SD card. Other boards need it in their U-Boot
   device tree, and so does metadata on the eMMC:

   ```
   / {
       fwu-mdata {
           compatible = "u-boot,fwu-mdata-gpt";
           fwu-mdata-store = <&sdmmc1>;
       };
   };
   ```

On the STM32MP13, U-Boot does not build with `CONFIG_FWU_MULTI_BANK_UPDATE`. Its ST code reads from a TAMP
register the bank that BL2 booted, and it names the FIP by its image type GUID. U-Boot defines neither the register
nor the GUID for the STM32MP13. There, leave out steps 5 and 6 and let an update agent in Linux change the
metadata, for example with U-Boot's `fwumdata` tool. The tools from step 2 still build with only the two
`CONFIG_TOOLS_` options.

### U-Boot's environment in NAND

When U-Boot starts from NAND, it keeps its environment in the UBI volumes `uboot_config` and `uboot_config_r`.
This layer's UBI image has only the volume `boot`, so U-Boot runs with its built-in environment and `saveenv`
fails. Booting works without the two volumes (see [programming](programming.md#nand-a-root-file-system-in-ubi)).

OpenEmbedded-Core's `ubi` image type makes an image with one volume. To get all three, write an image class of
your own that builds the UBI image from a `ubinize` configuration with three volumes.

### Programming over UART

The boot ROM can load BL2 over UART as well as over USB. TF-A builds a BL2 for it when `STM32MP_BOOT_DEVICES` has
`UART_PROGRAMMER`, and U-Boot's `stm32prog` command works over UART too. The boot ROM listens on a fixed set of
serial ports, taken from USART2, USART3, UART4, UART5, USART6, UART7 and UART8. ST's wiki page "STM32 MPU ROM code
overview" lists the set and the pins for each SoC.

This layer's flash layouts name the USB BL2, and `dfu-util` speaks USB only. To use UART, add a flash layout
whose first partition line (Id `0x01`) names `tf-a-<TF-A dt>-uart_programmer.stm32`. Program the board with a PC
tool that speaks ST's UART protocol, such as STM32CubeProgrammer. [Programming](programming.md#the-flash-layout-format)
describes the layout.

### The STM32MP157's GPU

Linux has the etnaviv driver for the SoC's Vivante GPU, and this layer builds it as a module. User space needs
mesa's etnaviv driver, which OpenEmbedded-Core leaves off by default. Graphics drivers are a distro's choice, so
this layer does not change mesa.

To use the GPU, turn the driver on in your distro or in `local.conf`:

```
PACKAGECONFIG:append:pn-mesa = " etnaviv"
```

### Cortex-M4 firmware on the STM32MP15

The STM32MP15 has a Cortex-M4 next to its Cortex-A7 cores. Linux can load firmware into it and start it
(`STM32_RPROC`, which this layer builds in):

```bash
cp firmware.elf /lib/firmware/
echo firmware.elf > /sys/class/remoteproc/remoteproc0/firmware
echo start > /sys/class/remoteproc/remoteproc0/state
```

The firmware itself is a product's, so this layer has no recipe for one. Add a recipe that installs your
firmware into `/lib/firmware`.

OP-TEE has code to load the firmware instead and check its signature first. The option is
`CFG_STM32MP_REMOTEPROC`, off by default. The Linux that this layer builds has no driver that asks OP-TEE to do
this: its STM32 remoteproc driver loads the firmware itself.

With the option on, OP-TEE's `conf.mk` adds its remoteproc early TA to `CFG_IN_TREE_EARLY_TAS`. When that variable
is set, meta-arm passes it on the make command line. An image that sets the variable, for example for trusted keys,
must therefore add `remoteproc/80a4c275-0a47-4905-8285-1486a9771a08` to it as well.

### More TF-A options

TF-A has more build options, which this layer leaves at their defaults. Set one from the machine file or from
`local.conf`:

```
EXTRA_OEMAKE:append:pn-trusted-firmware-a = " STM32MP_UART_BAUDRATE=921600"
```

| Option | Effect |
|---|---|
| `STM32MP_EMMC_BOOT` | BL2 reads the FIP at 256 KiB into the eMMC boot partition it started from, and reads the user area's `fip` partition only when there is no FIP there. This layer's eMMC layout has the FIP in the user area only |
| `STM32_TF_VERSION` | BL2's version number. On a closed STM32MP15, BL2 sets as many bits of a monotonic counter in OTP, a write that cannot be undone, and the boot ROM then refuses a BL2 with a lower number |
| `STM32MP_UART_BAUDRATE` | The baud rate of TF-A's console and of its UART programmer. The default is 115200. OP-TEE, U-Boot and Linux stay at 115200 |

## Not upstream

This layer cannot offer these two, because upstream does not have them:

- Boards with the STPMIC1L need drivers that upstream lacks. TF-A supports this PMIC (`STM32MP_STPMIC1L=1`), but
  OP-TEE, U-Boot and Linux have no driver for it. On the STM32MP13, OP-TEE is the stage that runs the PMIC.
- The low-power modes Stop and Standby are missing. OP-TEE's PSCI for the STM32MP1 has neither `CPU_SUSPEND` nor
  `SYSTEM_SUSPEND`, so Linux has suspend-to-idle only (`echo freeze > /sys/power/state`).

## Other boot chains

This layer builds one chain: TF-A BL2, OP-TEE, then U-Boot. Upstream has two more. Either one would be a second
boot chain per machine for this layer to build and test.

### U-Boot SPL as the first stage

This is the "basic" boot of `stm32mp15_basic_defconfig` and the DH Electronics `*_basic` defconfigs. U-Boot SPL
takes the place of TF-A BL2. ST's `stm32mp15_basic_defconfig` starts no OP-TEE, while some vendor defconfigs let
U-Boot start one from a FIT image (`CONFIG_BOOTM_OPTEE`). The chain is not MP15 only: U-Boot's
`stm32mp13_dhcor_defconfig` uses it on the STM32MP13. U-Boot's documentation for ST's boards calls this boot "not
supported/promoted by ST".

Some vendor SoMs are upstream only in this form. To use this layer, they would need TF-A and OP-TEE device trees
from their board layer.

### TF-A with SP_min as BL32

SP_min is TF-A's own small secure monitor, and it takes the place of OP-TEE (`AARCH32_SP=sp_min`). It is MP15
only, because TF-A rejects it on the MP13. TF-A's documentation gives it "very limited support".
