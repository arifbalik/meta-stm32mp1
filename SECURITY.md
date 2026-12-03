# Security policy

This policy covers this layer: its bbappends, SoC include files, configuration fragments and image layouts.

## Reporting a vulnerability

Please report vulnerabilities privately, by email to the maintainer: arifbalik <arifbalik@outlook.com>.

Include:

- a description of the issue and its impact,
- the affected files and branch (or commit),
- how to reproduce it.

Do not open a public issue or send a public patch before the maintainer has answered.

## Supported versions

Fixes go to the current stable branch, `blacksail` (Yocto Project 6.1). `master` follows the upstream master
branches for development and is not a supported version.

## Vulnerabilities elsewhere

This layer builds upstream sources. Report a vulnerability in one of them to that project, following its own
security policy:

| Component | Project |
|---|---|
| TF-A | https://www.trustedfirmware.org/projects/tf-a |
| OP-TEE | https://github.com/OP-TEE/optee_os |
| U-Boot | https://source.denx.de/u-boot/u-boot |
| Linux | https://www.kernel.org (security@kernel.org) |
| OpenEmbedded-Core, bitbake | https://www.openembedded.org |
| meta-arm | https://git.yoctoproject.org/meta-arm |

If the issue comes from how this layer configures a component (for example a build flag, a configuration
fragment or an image layout), report it here.

## Security-relevant defaults

This layer keeps upstream's development defaults: nothing is signed or encrypted, the device stays open, and
OP-TEE can write OTP fuses and has its embedded tests enabled. [docs/security.md](docs/security.md) lists the
defaults and explains what a product changes.
