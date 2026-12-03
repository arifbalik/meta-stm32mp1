# Security

This page explains how the boot chain can be authenticated and encrypted, what the OTP fuses do, where OP-TEE
keeps its secrets, and which development defaults this layer keeps from upstream. To report a vulnerability, see
the [README](../README.md#security).

The default build is a development build. Nothing is signed or encrypted, the device stays open, and OP-TEE runs
with its debug options. Every protection on this page is something a product turns on.

## Overview

| Protection | What it gives | State in this layer |
|---|---|---|
| [Trusted boot](#trusted-boot) | BL2 refuses a FIP in which OP-TEE, U-Boot or a device tree was changed | One variable |
| [A signed kernel](#a-signed-kernel) | U-Boot refuses a kernel or kernel device tree that was changed | One variable |
| [A root key in OTP](#what-a-product-adds) | BL2 refuses a FIP that was signed with another key | Not set up. It writes fuses, and on the STM32MP13 it needs a signed BL2 first |
| [A signed BL2 on a closed device](#what-a-product-adds) | The boot ROM refuses a BL2 that was not signed with the root key | Not set up. It writes fuses and needs a signing tool |
| [FIP encryption](#fip-encryption) | OP-TEE cannot be read out of the FIP | TF-A flags, STM32MP13 C and F parts only |
| [Secure storage](#secure-storage) | OP-TEE stores data for trusted applications | Works. Its key is secret only on a closed device |

## Trusted boot

### Who checks what

The boot chain has four places where one stage can check the next one before it starts it:

| What is checked | Who checks it | State in this layer |
|---|---|---|
| TF-A BL2 | The boot ROM | Not set up |
| The FIP, which holds OP-TEE, U-Boot and U-Boot's device tree | BL2 | `STM32MP_TRUSTED_BOARD_BOOT` |
| The kernel and its device tree | U-Boot | `STM32MP_SIGNED_FIT` ([A signed kernel](#a-signed-kernel)) |
| The root file system | Linux | Not set up ([dm-verity](further-configuration.md#a-checked-root-file-system)) |

This section is about the second row. Turn it on with one line:

```
STM32MP_TRUSTED_BOARD_BOOT = "1"
```

This layer then builds TF-A with `TRUSTED_BOARD_BOOT=1 GENERATE_COT=1`. The first flag puts the verification code
into BL2. The second makes the build sign the FIP.

### What the build does

1. TF-A's `cert_create` tool hashes every image that goes into the FIP, with SHA-256.
2. It writes the hashes into X.509 certificates and signs the certificates with ECDSA. TF-A fixes SHA-256 and
   ECDSA on this platform, and the keys that the build makes itself are P-256 keys.
3. `fiptool` packs the images and the certificates into `fip.bin`.

Signing does not change the images. A signed FIP is the unsigned FIP with six certificates added.

### The certificates

The six certificates form a chain that starts at one key, the root key:

| Certificate | Signed with | Contents |
|---|---|---|
| `trusted_key.crt` | The root key | The public keys of the trusted world and the non-trusted world |
| `stm32mp_cfg_cert.crt` | The root key | The hashes of U-Boot's device tree and of TF-A's firmware configuration |
| `tos_fw_key.crt` | The trusted world key | The public key for OP-TEE's hashes |
| `tos_fw_content.crt` | The key from `tos_fw_key.crt` | The hashes of OP-TEE's images |
| `nt_fw_key.crt` | The non-trusted world key | The public key for U-Boot's hash |
| `nt_fw_content.crt` | The key from `nt_fw_key.crt` | The hash of U-Boot |

Only the root key has to be kept. TF-A makes the other four keys new in every build, and the root key vouches for
them through the certificates.

### What BL2 does at boot

1. BL2 reads the two certificates that the root key signed. Each one carries the root public key, and BL2 checks
   the signature with it.
2. On the STM32MP15, BL2 compares the hash of that root public key with the hash in OTP. On the STM32MP13 it
   compares it with a key hash from BL2's own STM32 header, see [Signing BL2](#signing-bl2). On an open device
   with an empty OTP it skips the OTP check, see [on an open device](#on-an-open-device).
3. For every image, BL2 follows the chain down to the certificate with the image's hash. Then it hashes the image
   and compares.
4. If a signature or a hash does not match, BL2 prints "BL2: Failed to load image id <n> (-80)" and stops. An
   image that failed never runs. Later the watchdog that BL2 started resets the board. On ST's kits it runs out
   about 32 seconds after BL2 started, not after the refusal. A board whose TF-A device tree enables no watchdog
   stays stopped.

There is only one `fip` partition. A refused FIP has to be replaced from outside the board, with a card reader
or [over USB](programming.md).

Trusted boot adds about 17 KB to BL2, which still fits in SYSRAM.

On the STM32MP13, BL2 uses the SoC's PKA (public key accelerator) for the signatures and its HASH block for the
hashes. On the STM32MP15 it calls the boot ROM's ECDSA code for the signatures.

BL2 checks signatures only on parts with secure boot, which are the C and F parts such as the STM32MP135F and the
STM32MP157C. On an open A or D part it checks the hashes and accepts every signature.

### The root key

`STM32MP_ROT_KEY` is the path of the root private key, an ECDSA P-256 key in an unencrypted PEM file. On the
STM32MP13, BL2 also accepts a brainpoolP256t1 key. A key on another curve builds, but BL2 refuses it at boot.
OpenSSL makes a key for the STM32MP15, and for trying trusted boot on an open device:

```bash
openssl ecparam -name prime256v1 -genkey -noout -out rot_key.pem
```

```
STM32MP_ROT_KEY = "/path/to/rot_key.pem"
```

On an STM32MP13 product, the root key is one of the eight keys that sign BL2, see [Signing BL2](#signing-bl2).

The file must be readable inside the build environment. In a container build, give the path inside the
container.

A wrong path does not stop the build. When `cert_create` cannot open the file, it makes a new root key, signs the
FIP with it and prints "Creating new key for 'Root Of Trust key'" in TF-A's `log.do_compile`. That FIP boots on an
open device, and every device with your key's hash in OTP refuses it. After each product build, check that the
line is not in the log.

bitbake does not notice when the file's contents change. After you replace the key under the same path, rebuild
TF-A with `bitbake -c cleansstate trusted-firmware-a`.

Whoever has the file can sign a FIP that your devices accept, so keep it out of the repository. `cert_create`
has a `pkcs11:` URI form for a key in a hardware token, but it needs OpenSSL's ENGINE API. The OpenSSL 4 of this
build has no ENGINE API, so a `pkcs11:` URI makes the build fail.

Without the variable, TF-A makes a new root key in every build and does not keep it. That is enough to try
trusted boot on an open device. A product needs a fixed key, because the key's hash goes into OTP.

### On an open device

A new device is open, and its OTP holds no root key hash. BL2 then prints "ROTPK is not deployed on platform.
Skipping ROTPK verification." and accepts whatever root key the FIP brings along.

| Change to the FIP | Result |
|---|---|
| An image is changed and the certificates are left alone | Refused |
| An image is replaced and the whole FIP is signed again with another root key | Accepted |

So on an open device, trusted boot gives integrity but not authenticity. It catches a damaged or half-written
FIP. It does not stop someone who can write the storage device.

### What a product adds

Three more steps tie a device to the root key. Each one writes [OTP fuses](#otp-fuses) and cannot be undone, and
this layer does none of them.

1. Write the root key hash to OTP words 24 to 31. From then on, BL2 refuses a FIP with any other root key.
2. Sign BL2 with the same root key. The boot ROM checks the signature in BL2's STM32 header against the same OTP
   words.
3. Close the device. An open device still starts an unsigned BL2. A closed device starts only a BL2 with a valid
   signature.

On the STM32MP13, steps 1 and 2 go the other way round. As soon as words 24 to 31 are written, a BL2 built with
trusted boot hashes the key table in its own STM32 header and compares the result with them, on an open device
too. An unsigned BL2 has no key table, so from then on it refuses every FIP. Sign the BL2 of every boot device and
the BL2 for USB programming, start each signed BL2 on the board, and only then write words 24 to 31.

If a signed BL2 is missing after the words are written, an open STM32MP13 still starts a BL2 and a FIP built
without trusted boot. That is the way back.

The two SoC families keep different hashes in words 24 to 31:

| SoC | Contents of words 24 to 31 |
|---|---|
| STM32MP15 | The SHA-256 hash of the root public key |
| STM32MP13 | The SHA-256 hash of a table of eight public key hashes. The table itself is in BL2's STM32 header |

A closed device also needs trusted boot in the build. Without it, BL2 stops with "Secure chip:
TRUSTED_BOARD_BOOT must be enabled".

Only C and F parts have secure boot. ST's documentation warns that closing an A or D part makes it unusable. ST
describes the three steps in its
[secure boot documentation](https://wiki.st.com/stm32mpu/wiki/STM32_MPU_ROM_code_secure_boot).

[Writing a key](#writing-a-key) and [Closing the device](#closing-the-device) have the commands, and
[The order for a product](#the-order-for-a-product) puts them in sequence.

### Signing BL2

TF-A's build and U-Boot's `mkimage` write BL2's STM32 header without a signature. Two tools add one:

| Tool | STM32MP15 | STM32MP13 |
|---|---|---|
| ST's `STM32MP_SigningTool_CLI`, part of STM32CubeProgrammer. Closed source, free to download | Yes | Yes |
| [stm32mp-sign-tool](https://github.com/embetrix/stm32mp-sign-tool), open source (GPL-3.0) | Yes | No |

Both take the unsigned `tf-a-<TF-A dt>-<device>.stm32` from the deploy directory and the root private key, and
write a signed file. Sign the BL2 of every boot device, the USB one included.

On the STM32MP13, BL2's header carries a table of eight public key hashes, and BL2 is signed with one of the
eight keys. BL2 takes that key's hash as the root key of the FIP. `STM32MP_ROT_KEY` therefore has to be the key
that signs BL2.

The eight keys come from ST's `STM32MP_KeyGen_CLI`, which writes each private key encrypted with a password.
`cert_create` cannot ask for a password. Write out the key that signs BL2 without a password, and point
`STM32MP_ROT_KEY` at the result. For key 0:

```bash
openssl pkey -in privateKey00.pem -out rot_key.pem
```

### What trusted boot does not cover

- U-Boot starts Linux without a check. It loads `extlinux.conf`, the kernel and the kernel's device tree from
  the root file system as they are, unless the build has [a signed kernel](#a-signed-kernel).
- U-Boot reads its environment from the `u-boot-env` partition without a check, and the environment decides what
  U-Boot boots. With a signed kernel, U-Boot keeps no environment.
- BL2 accepts an older FIP that was signed with the same key. TF-A builds the certificates with a rollback
  counter of 0 on this platform.

## A signed kernel

Trusted boot ends at U-Boot. A signed kernel takes the check one stage further: U-Boot starts the kernel only
if its FIT image carries a valid signature. Turn it on together with trusted boot:

```
STM32MP_TRUSTED_BOARD_BOOT = "1"
STM32MP_SIGNED_FIT = "1"
```

The public key that checks the kernel sits in U-Boot's device tree, inside the FIP. Trusted boot protects it:
BL2 refuses a FIP whose U-Boot or device tree was changed. Without trusted boot, anyone who can write the FIP can
put in a U-Boot that boots anything, so the build warns.

### What the build does

1. `linux-yocto-fitimage` puts the kernel (`zImage`) and its device tree into one FIT image, `/boot/fitImage` in
   the root file system. Each of the two images gets a SHA-256 hash.
2. The FIT image has one configuration, which names the kernel and the device tree. The build signs the
   configuration with RSA-2048, so the signature covers both hashes at once.
3. OpenEmbedded-Core's `uboot-sign` class adds the public key to U-Boot's device tree, under `/signature`, and
   marks it `required = "conf"`. U-Boot then refuses any configuration that this key did not sign.
4. U-Boot is built with `CONFIG_FIT_SIGNATURE` and with every other way to start a kernel turned off. See
   [What U-Boot loses](#what-u-boot-loses).
5. TF-A packs this U-Boot and its device tree into the FIP. With trusted boot, the FIP's certificates now cover
   the public key as well.

### What U-Boot does at boot

U-Boot has a fixed boot command. Nothing stored on the SD card or eMMC can change it.

1. If the board started over USB or UART, U-Boot starts `stm32prog`, the same as ST's boot command does.
   [Programming over USB](programming.md) works as before.
2. Otherwise, it finds the partition named `rootfs` on the SD card or eMMC it booted from.
3. It loads `/boot/fitImage` from that partition to 0xC4400000.
4. It sets the kernel's command line to `root=PARTLABEL=rootfs rootwait rw`. The kernel takes its console from the
   device tree (`stdout-path`).
5. `bootm` checks the signature of the default configuration with the key in U-Boot's device tree, then checks
   the hashes of the kernel and the device tree. If any check fails, U-Boot prints the error and stops at its
   prompt.
6. If every check passes, U-Boot copies the kernel to 0xC2000000 and starts it with the signed device tree.

### The key

The build signs with `<name>.key` and `<name>.crt` in `UBOOT_SIGN_KEYDIR`, where `<name>` is
`UBOOT_SIGN_KEYNAME`. With this layer's defaults, the build makes the keys itself the first time and keeps them
in `fit-keys/` in the build directory (`fit.key`, `fit.crt`). It warns each time it parses, because a key made by
the build is not a product key.

For a product, make the key once and keep it outside the build directory:

```
openssl genrsa -F4 -out /path/to/keys/kernel.key 2048
openssl req -batch -new -x509 -key /path/to/keys/kernel.key -out /path/to/keys/kernel.crt
```

Then point the build at it:

```
UBOOT_SIGN_KEYDIR = "/path/to/keys"
UBOOT_SIGN_KEYNAME = "kernel"
FIT_GENERATE_KEYS = "0"
```

This key never goes into OTP. It lives in U-Boot's device tree, so a new key means a new FIP.

### What U-Boot loses

A signed kernel only protects anything if U-Boot has no way left to boot an unsigned one. The U-Boot fragment
`stm32mp1-signed-fit.cfg` removes these ways:

| Removed | Why |
|---|---|
| The stored environment | U-Boot no longer reads `u-boot-env`, so nobody can change its boot command there. `fw_setenv` still writes the partition, and U-Boot ignores it |
| `extlinux.conf` | Nothing in the root file system tells U-Boot what to boot |
| `bootz` and legacy `uImage` | Both start a kernel without a signature |
| UEFI (`bootefi`) | The kernel is also an EFI application, and UEFI would start it unchecked |

Turning off `bootz` and legacy images also turns off `CONFIG_DISTRO_DEFAULTS`, which selects both. ST's
`bootcmd_stm32mp` comes with it, so the fixed boot command above does that job.

The fixed boot command only looks at the SD card or eMMC. A board with its root file system in NAND or on NOR
sets its own `CONFIG_BOOTCOMMAND` in a U-Boot fragment of its own.

### What a signed kernel does not cover

- The serial console stays open. Anyone with access to it can stop the countdown and type commands, and U-Boot
  falls back to its prompt when a check fails. A product turns this off, for example with `CONFIG_BOOTDELAY=-2`,
  which boots at once and does not listen for a key.
- The root file system is not checked. [dm-verity](further-configuration.md#a-checked-root-file-system) adds that.
- U-Boot accepts an older FIT image that was signed with the same key.
- `stm32prog` stays, so a board in USB or UART boot mode can still be written. What it writes still has to pass
  every check at the next boot.

## FIP encryption

Trusted boot leaves OP-TEE readable in the FIP. Encryption hides it, together with the trusted applications
that are built into it. Anyone who reads the storage device or an update file then sees only ciphertext.

TF-A has this for the STM32MP13 only. On the STM32MP15 the build stops with "DECRYPTION_SUPPORT not supported on
STM32MP15". Encryption also needs [trusted boot](#trusted-boot).

BL2 decrypts with the SoC's SAES block, which only the C and F parts have. On an A or D part, BL2 prints "File
decryption failed" and does not load the FIP.

### What is encrypted

Only OP-TEE's two images, `tee-header_v2.bin` and `tee-pager_v2.bin`, are encrypted. U-Boot, the device trees and
the certificates stay readable.

### Turning it on

This layer has no variable for encryption. Add TF-A's flags yourself, next to trusted boot:

```
STM32MP_TRUSTED_BOARD_BOOT = "1"
EXTRA_OEMAKE:append:pn-trusted-firmware-a = " DECRYPTION_SUPPORT=aes_gcm ENCRYPT_BL32=1"
EXTRA_OEMAKE:append:pn-trusted-firmware-a = " ENC_KEY=<key> ENC_NONCE=<nonce>"
```

| Flag | Meaning |
|---|---|
| `DECRYPTION_SUPPORT=aes_gcm` | Puts the decryption code into BL2 |
| `ENCRYPT_BL32=1` | Makes the build encrypt OP-TEE's images |
| `ENC_KEY` | The AES-256 key: 32 bytes, written as 64 hex digits |
| `ENC_NONCE` | The nonce: 12 bytes, written as 24 hex digits |

### What the build does

1. `cert_create` hashes OP-TEE's images before they are encrypted. The certificates therefore describe the plain
   images.
2. TF-A's `encrypt_fw` tool encrypts each image with AES-256-GCM. It puts a header in front of the result, with
   the nonce and the GCM authentication tag.
3. `fiptool` packs the encrypted images into the FIP in place of the plain ones.

### What BL2 does at boot

1. BL2 loads an encrypted image and reads the nonce and the tag from its header.
2. It reads the key from OTP words 92 to 95, the same words from which the boot ROM derives the key for an
   encrypted BL2.
3. It decrypts the image in the SoC's SAES block and checks the tag. A wrong key or a changed image fails here.
4. It hashes the decrypted image and compares the hash with the certificate, as for every other image.

### The key

The key in the build and the key in the device have to match. The device holds 128 bits, in OTP words 92 to 95.
U-Boot's `stm32key` calls them `EDMK`. The boot ROM derives from them the key that decrypts an encrypted BL2,
and TF-A's BL2 uses them as the FIP key. One fused key therefore serves both, and a product
that also encrypts BL2 with ST's tools uses the same 16 bytes there.

BL2 reads the four words with the most significant byte first, which ST calls Format 1, and uses the resulting
16 bytes twice to fill the 256-bit key.

`ENC_KEY` is therefore the four words written one after the other, twice:

| | Value |
|---|---|
| OTP words 92 to 95 | `0x00112233` `0x44556677` `0x8899aabb` `0xccddeeff` |
| `ENC_KEY` | `00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff` |

Writing the key is a fuse write, and this layer does not do it. [Writing a key](#writing-a-key) has the
commands.

The key words of a new device are zero. A FIP that was encrypted with an all-zero `ENC_KEY` therefore boots on a
new C or F part, which is a way to try encryption without writing a fuse.

### Limits

- The key has 128 bits of strength, not 256, because BL2 uses the same 16 bytes twice.
- All devices that boot the same FIP hold the same key. TF-A has no per-device key on this platform.
- GCM is safe only while a key never meets the same nonce twice. The build uses one nonce for both images, so
  every FIP already reuses a nonce. The reuse reveals the XOR of the short `tee-header_v2.bin` with the start of
  `tee-pager_v2.bin`, and lets anyone with both encrypted images compute GCM's authentication key. A changed
  image is still refused, because BL2 checks its hash against the certificate.
- TF-A's default nonce is a constant. Set a new `ENC_NONCE` for every release, so that releases do not add to
  the leak.
- The key is on TF-A's command line, so bitbake writes it into `log.do_compile` and `run.do_compile`. It is also
  in the signature data of TF-A's `do_compile`, in `${TMPDIR}/stamps` and in the `.siginfo` file in the sstate cache.
  Treat the build directory, the sstate cache and any mirror of it as secret, and the configuration file that
  sets the key too.
- An unlocked key can be read. OP-TEE's device tree for the STM32MP135F-DK lets U-Boot and Linux read and write
  words 92 to 95 until they are locked. `stm32key fuse` locks them when it writes them. OP-TEE decides this
  access once, when it starts, so the key stays readable until the next reset.
- Encryption adds about 4 KB to BL2, on top of trusted boot.

## OTP fuses

**Fuse writes are irreversible.**

### What they are

The SoC has 96 one-time-programmable words of 32 bits, behind a block called BSEC. A fuse bit starts at 0 and can
only ever change to 1.

| Words | Behaviour |
|---|---|
| 0 to 31, the lower words | Bits are programmed one by one. A word can get more bits later |
| 32 to 95, the upper words | Each word is protected by an error correcting code and can be programmed once |

At reset, BSEC copies the fuses into shadow registers, and software normally reads the shadows. A word can also
be locked, which blocks later writes to it.

These words matter for security:

| Words | Contents |
|---|---|
| 0 | The device configuration, with the open or closed state |
| 4 | BL2's rollback counter, on a closed STM32MP15 (TF-A's `STM32_TF_VERSION`) |
| 24 to 31 | The root key hash. `stm32key` calls it `PKH` on the STM32MP15 and `PKHTH` on the STM32MP13 |
| 57 to 59 | The two Ethernet MAC addresses on the STM32MP13. On the STM32MP15, 57 and 58 hold the MAC address and 59 the board ID |
| 60 to 63 | OP-TEE's hardware unique key on ST's STM32MP15 kits |
| 92 to 95 | `EDMK` on the STM32MP13. The boot ROM derives the key for an encrypted BL2 from it, and TF-A uses it as the FIP encryption key |

ST documents all words for the [STM32MP13](https://wiki.st.com/stm32mpu/wiki/STM32MP13_OTP_mapping) and the
[STM32MP15](https://wiki.st.com/stm32mpu/wiki/STM32MP15_OTP_mapping).

### Reading them

Reading is safe. In U-Boot:

```
stm32key read -a        # the key words, their locks and the closed state
fuse read 0 0 1         # word 0 from its shadow register
fuse sense 0 0 1        # word 0 from the fuse itself
```

### Who can write them

OP-TEE owns BSEC once it runs. U-Boot and Linux reach the fuses through a service in OP-TEE, the BSEC PTA. With
upstream's defaults, which this layer keeps, a built image can write fuses from both.

In U-Boot, three commands write fuses:

- `stm32key fuse` writes a key and locks it.
- `stm32key close` closes the device.
- `fuse prog` programs a word.

In Linux, root can write to the fuses' nvmem device, because the kernel's BSEC driver
(`drivers/nvmem/stm32-romem.c`) has a write path.

OP-TEE lets both reach these words:

- All lower words. That includes word 0, which closes the device, and the root key hash.
- The upper words that OP-TEE's device tree opens. On ST's kits these are the MAC addresses and the board ID,
  and on the STM32MP135F-DK also the `EDMK` words 92 to 95 until they are locked.

`fuse override` writes no fuse. It changes only a shadow register, and the change is gone after a reset. A
`fuse sense` of the same word also ends it, because OP-TEE reloads the shadow from the fuse.

### Writing a word

Every command from here to [Turning writes off](#turning-writes-off) is permanent. Read the words first, and
write a word only when you know what the stage that reads it expects.

U-Boot's `fuse prog <bank> <word> <value>...` programs one or more words. Bank 0 is the SoC's OTP. The MAC
addresses make a good example, and their layout differs between the two SoCs:

| SoC | Words | Layout |
|---|---|---|
| STM32MP13 | 57 to 59 | Two addresses, 12 bytes one after the other. Word 58 holds the last two bytes of the first address and the first two bytes of the second |
| STM32MP15 | 57 and 58 | One address. Word 59 is the board ID |

On the STM32MP13, this example writes 12:34:56:78:9a:bc as the first address and 12:34:56:78:9a:bd as the
second, reads the fuses back and locks all three words:

```
fuse prog -y 0 57 0x78563412 0x3412bc9a 0xbd9a7856
fuse sense 0 57 3
fuse prog 0 0x10000039 0x40000000 0x40000000 0x40000000
```

Write the three words in one go. Word 58 is an upper word and takes one write, so writing it commits the bytes
of both addresses that it holds. A word 58 written with only the first address fixes the start of the second
address at 00:00 for good.

On the STM32MP15, this example writes 12:34:56:78:9a:bc to words 57 and 58 and locks both words:

```
fuse prog -y 0 57 0x78563412 0x0000bc9a
fuse sense 0 57 2
fuse prog 0 0x10000039 0x40000000 0x40000000
```

- `-y` skips U-Boot's question. Without it, U-Boot asks before it writes.
- The first byte of the first address is the lowest byte of word 57. The bytes follow in order through the
  words.
- A lock is a write to word 0x10000000 plus the word's number (0x39 is 57). The value 0x40000000 locks the word
  for good.
- In a lower word, a second write adds bits to the first. An upper word takes one write.

ST's kits come with their MAC addresses written and locked.

### Writing a key

U-Boot's `stm32key` knows the key words of each SoC. It takes the key from a file in memory, writes it and locks
every word:

| Key | SoC | Words | Contents of the file |
|---|---|---|---|
| `PKH` | STM32MP15 | 24 to 31 | The SHA-256 hash of the root public key, 32 bytes |
| `PKHTH` | STM32MP13 | 24 to 31 | The SHA-256 hash of the table of eight public key hashes, 32 bytes |
| `EDMK` | STM32MP13 | 92 to 95 | The boot ROM's master key for an encrypted BL2, which is also the FIP encryption key, 16 bytes |

```
stm32key list                           # the keys of this SoC
stm32key select PKHTH
load mmc 0:<partition> ${loadaddr} pkhth.bin
stm32key read ${loadaddr}               # the words that the file would write
stm32key fuse ${loadaddr}               # asks, then writes and locks
stm32key read -a                        # the key words and their locks
```

`stm32key` reads the file four bytes at a time and takes the first byte as the highest byte of the word. BL2
reads the words the same way, so the file holds the hash or the key in its plain byte order.

The file comes from the signing tools:

- For the STM32MP15, both signing tools write the hash file. OpenSSL makes the same 32 bytes from the root key:

  ```bash
  openssl ec -in rot_key.pem -pubout -outform DER | tail -c 64 | openssl dgst -sha256 -binary > pkh.bin
  ```

  The last 64 bytes of the DER file are the public key's X and Y, and the boot ROM hashes exactly those.
- For the STM32MP13, ST's `STM32MP_KeyGen_CLI` makes the eight key pairs and the hash of their table.
- The `EDMK` file is the first 16 bytes of `ENC_KEY`, see [The key](#the-key).

### Closing the device

`stm32key close` writes the closed state to word 0. It refuses when the root key hash is not programmed.

```
stm32key close
```

A closed device starts only a BL2 that the boot ROM accepts, from every boot device and over USB too. If it has
no such BL2, nothing can start it again. Check these three things before you close a device:

1. The root key hash is written, and `stm32key read -a` shows it locked.
2. The device, still open, starts the signed BL2 of every boot device and the one for USB, and BL2 prints
   "Bootrom authentication succeeded". On an open device the boot ROM checks a signed BL2 and reports the
   result, and BL2 prints "failed" when the signature or the hash is wrong.
3. The FIP is built with trusted boot and the same root key.

### From Linux and over USB

Linux shows the fuses as one file, four bytes per word:

```bash
# words 57 to 59, the MAC addresses of an STM32MP13
dd if=/sys/bus/nvmem/devices/stm32-romem0/nvmem bs=4 skip=57 count=3 2>/dev/null | hexdump -C
```

Root can write to the same file at the same offset, and that programs the fuses. A write has to cover whole
words at an offset that is a multiple of four. The kernel writes through OP-TEE and then locks every upper word
that it wrote, for good. On the STM32MP13, a write of word 58 from Linux therefore also ends the second MAC
address.

U-Boot's `stm32prog` has an `@OTP` setting for fuse values over USB, which ST's STM32CubeProgrammer uses. It
needs ST's NVMEM trusted application in OP-TEE, which upstream OP-TEE does not have. With this layer, U-Boot on
the STM32MP13 still lists the `@OTP` setting, because it ignores the failure to open the trusted application. A
request through it then stalls. On the STM32MP15 a request through it fails. Over USB, no fuse can be written
on either SoC.

### The order for a product

1. Make the root key, or the eight keys for the STM32MP13.
2. Build with `STM32MP_TRUSTED_BOARD_BOOT` and `STM32MP_ROT_KEY`, and [sign BL2](#signing-bl2). Sign the BL2 of
   every boot device and the BL2 for USB programming.
3. On the STM32MP13, write the signed BL2s and the FIP to the open device, and check that each signed BL2 starts
   and loads the FIP. From step 4 on, an STM32MP13 BL2 built with trusted boot but not signed refuses every FIP.
4. Write the root key hash with `stm32key fuse`.
5. Start the signed BL2 of every boot device and the one for USB on the open device, and look for "Bootrom
   authentication succeeded".
6. For [FIP encryption](#fip-encryption), write `EDMK`.
7. On the STM32MP15, write and lock the hardware unique key, see [The key behind it](#the-key-behind-it).
8. Close the device with `stm32key close`.
9. Ship an image whose OP-TEE has [fuse writes off](#turning-writes-off).

### Turning writes off

Build OP-TEE with `CFG_STM32_BSEC_WRITE=n`. OP-TEE then refuses every request to program or lock a fuse,
whether it comes from U-Boot or from Linux. Shadow registers can still be changed.

BL2 runs before OP-TEE and writes BSEC directly, so the option does not cover it. On a closed STM32MP15, BL2
programs word 4, the rollback counter, whenever `STM32_TF_VERSION` is higher than the fused value.

Set the option in your own layer, as described under [OP-TEE's defaults](#op-tees-defaults). A product that
writes its fuses in the factory uses a separate build for that, and ships the build with writes off.

## Secure storage

OP-TEE stores data for trusted applications. The firmware TPM, for example, keeps its state there.

### Where the data goes

By default OP-TEE encrypts and authenticates each object, then hands it to Linux, where `tee-supplicant` writes
it to `/var/lib/tee` on the root file system (OP-TEE's `CFG_REE_FS`).

Linux can neither read nor change an object. It can delete one, and it can put back an older copy, because the
files alone do not tell OP-TEE that something newer existed.

### The key behind it

OP-TEE derives every storage key from one hardware unique key (HUK). Where the HUK comes from depends on the
part:

| Part | HUK in OP-TEE 4.10 |
|---|---|
| STM32MP13, C and F parts | A root key that ST programs into every part. It is wired to the SoC's SAES block, and no software can read it. OP-TEE's SAES driver has the block derive each storage key from it |
| STM32MP13, A and D parts | These parts have no SAES block. OP-TEE falls back to an all-zero HUK, which `CFG_INSECURE=y` allows. OP-TEE does not check the part number, so the board's OP-TEE device tree must leave `saes` disabled |
| STM32MP15, ST's kits | OTP words 60 to 63, as they are. They are empty on a new part, so a product writes and locks them |

So the STM32MP135F and the STM32MP135C have a real HUK without any setup.

On the STM32MP15, the HUK is a fuse write to words 60 to 63, followed by a lock. OP-TEE's device trees for ST's
kits keep these words to the secure world, so U-Boot and Linux cannot write them. A product runs a factory build
of OP-TEE whose device tree opens them, with `st,non-secure-otp-provisioning` on the `huk-otp` node. With that
build running, it writes and locks the words [like any other word](#writing-a-word).

A HUK keeps the storage secret only on a closed device. On an open device, anyone can start their own OP-TEE,
and that OP-TEE gets the same keys from the SAES block or reads the same OTP words. On the STM32MP13, OP-TEE's
default build also opens debug access on an open device, see [OP-TEE's defaults](#op-tees-defaults).

### RPMB

An eMMC has an area apart from the user area and the boot partitions: the RPMB (replay protected memory block).
The eMMC accepts a write to it only with a valid authentication code, made with a key that is programmed into
the eMMC once. It also counts the writes, so old contents cannot be put back.

Booting from eMMC does not use the RPMB. The boot ROM, TF-A, U-Boot and Linux never read it, so an eMMC image
needs no RPMB setting.

OP-TEE can use the RPMB as secure storage, which closes the rollback gap of the default storage. This layer does
not set it up, and [further configuration](further-configuration.md#secure-storage-in-the-emmcs-rpmb) says why. It
takes three things:

1. OP-TEE built with `CFG_RPMB_FS=y`, and `CFG_RPMB_FS_DEV_ID` set to the eMMC's number in Linux, the N of
   `mmcblkN`.
2. The RPMB key in the eMMC. OP-TEE derives it from the HUK and the eMMC's CID, and writes it only when built
   with `CFG_RPMB_WRITE_KEY=y`. OP-TEE's configuration warns against that option in a product build, because it
   lets OP-TEE give out the key. It is for a factory build.
3. A path from OP-TEE to the eMMC through Linux. `tee-supplicant` can provide it, but meta-arm builds it with
   optee_client's default `RPMB_EMU=ON`. That `tee-supplicant` emulates an RPMB in its own memory and never
   opens `/dev/mmcblkNrpmb`. A real RPMB needs a `tee-supplicant` built without the emulation:

   ```
   EXTRA_OECMAKE:append:pn-optee-client = " -DRPMB_EMU=OFF"
   ```

   The kernel can also do it with `CONFIG_RPMB`, which this layer's configuration does not set. On that route
   OP-TEE finds the RPMB itself and ignores `CFG_RPMB_FS_DEV_ID`. A build with `CFG_RPMB_WRITE_KEY=y` always goes
   through `tee-supplicant`.

The RPMB key can be programmed only once, and OP-TEE derives it from the HUK. Program it after the device has
its final HUK and is closed. A device whose HUK changes afterwards can no longer write its RPMB. With an all-zero
HUK, anyone who reads the eMMC's CID can compute the key.

With both `CFG_REE_FS` and `CFG_RPMB_FS` on, a trusted application gets the Linux file system by default and the
RPMB when it asks for it (`TEE_STORAGE_PRIVATE_RPMB`). With `CFG_REE_FS=n`, everything goes to the RPMB.

`CFG_RPMB_FS=y` also turns on `CFG_REE_FS_INTEGRITY_RPMB` by default. The Linux file system storage then keeps
the hash of its directory in the RPMB, which closes its rollback gap. It also makes all of that storage, the
firmware TPM's included, depend on a working RPMB.

## OP-TEE's defaults

This layer builds OP-TEE with upstream's defaults for the STM32MP1, which are made for development:

| Option | Default | Effect |
|---|---|---|
| `CFG_INSECURE` | `y` | Allows the all-zero HUK on parts without one, and the Linux file system storage without a rollback counter. OP-TEE prints "WARNING: This OP-TEE configuration might be insecure!" at boot |
| `CFG_TEE_CORE_DEBUG` | `y` on the STM32MP13, `n` on the STM32MP15, where OP-TEE uses its pager | Assertions and debug checks in OP-TEE's core |
| `CFG_STM32_DEBUG_ACCESS` | Follows `CFG_TEE_CORE_DEBUG` | On a device that is not closed and already allows some debug access, OP-TEE opens all of it, including to the secure world |
| `CFG_ENABLE_EMBEDDED_TESTS` | `y` | Test services inside OP-TEE's core, which `xtest` uses |
| `CFG_WITH_STATS` | `y` | A service that reports OP-TEE's memory statistics to Linux |
| `CFG_STM32_BSEC_WRITE` | `y` | Fuse writes from U-Boot and Linux, see [OTP fuses](#otp-fuses) |
| `CFG_CORE_ASLR` | `n` | OP-TEE's core always loads at the same address |

A product reviews each of them. To change one, add a bbappend to your own layer:

```
# recipes-security/optee/optee-os%.bbappend
EXTRA_OEMAKE:append = " CFG_STM32_BSEC_WRITE=n CFG_TEE_CORE_DEBUG=n CFG_ENABLE_EMBEDDED_TESTS=n"
```

`CFG_INSECURE=n` takes more than the flag:

- The STM32MP1 has no rollback counter for the Linux file system storage. Without `CFG_INSECURE`, OP-TEE refuses
  to open that storage unless it keeps its hash in the RPMB (`CFG_REE_FS_INTEGRITY_RPMB`).
- On the STM32MP13, OP-TEE 4.10 has no `tee_otp_get_hw_unique_key()` other than the all-zero one that
  `CFG_INSECURE=y` builds, and its SAES driver calls it as a fallback. The build then needs one from your own
  layer.

The `%` in the name makes the bbappend apply to `optee-os` and to `optee-os-tadevkit`, so that trusted
applications are built against the same configuration.
