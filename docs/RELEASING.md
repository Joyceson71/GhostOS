# GhostOS releases

## Recover the existing 0.5.1 alpha download

The signed SHA256PARTS manifest identifies the original part-00 by SHA-256
`533595fe4a6a3c02123ef4be9a32b1c9bd294cacd0ef3357f55e578e12adb40d`.
Use the original release directory on the signing machine. From that directory:

```bash
printf '%s  %s\n' 533595fe4a6a3c02123ef4be9a32b1c9bd294cacd0ef3357f55e578e12adb40d ghostos-0.5.1-alpha-x86_64.iso.part-00 | sha256sum -c - &&
gh release upload v0.5.1-alpha ghostos-0.5.1-alpha-x86_64.iso.part-00 -R Joyceson71/GhostOS
```

Download both parts into a fresh directory and perform the signature,
parts and reconstructed-image checks below. If only the original ISO survives,
verify its signed SHA256SUMS and split it with `split -b 1900M -d -a 2`
using the original filename followed by `.part-` as the output prefix.
A fresh rolling build needs its own version and tag.

## Build a new candidate

Run `scripts/check-build-host.sh` first. It verifies build tools, source-consistent packages, signatures and repository aliases without installing software or importing keys. On the authorized signing machine, run `scripts/check-build-host.sh --signer` to check key availability and unsigned input consistency. After the build, run `scripts/check-build-host.sh --runtime` to check QEMU, firmware and candidate identity. None of these checks creates signatures, launches a VM or establishes runtime acceptance.

1. On a native x86_64 Arch host, initialize the pinned installer packaging with
   `git submodule update --init pkgbuilds/calamares`. Review the three existing PKGBUILDs (calamares, ghostctl, ghostos-memory),
   install their build dependencies and run `makepkg` in each package directory
   as a regular user. Place the resulting packages in `repo/x86_64/`. Add the exact verified GhostKernel candidate described in GHOSTKERNEL.md as a fourth input; retain the stock linux package from Arch mirrors.
   Run `python scripts/check-unsigned-iso-inputs.py` before signing. It checks the four package versions, architecture, Calamares recipe hash, core/memory payload consistency, and pinned GhostKernel digest. This is an unsigned consistency check, not proof of provenance or a replacement for signature verification.
2. Use the project signing machine and the fingerprint in SIGNING-KEYS.md.
   Run `scripts/sign-packages.sh FINGERPRINT` on fresh package artifacts.
   Use a fresh unsigned ISO repository directory: existing signatures and
   database artifacts are refused. The script embeds package signatures,
   verifies against the committed project public key, and checks source
   inventory, including byte equality of the short database aliases used by pacman. The signer now runs the unsigned input consistency check before creating any signatures; full release validation repeats it. The private key must remain on the authorized signing machine;
   a missing key is a hard blocker, not a reason to disable verification.
   The builder's pacman keyring must trust this verified project key.
   Install archiso, GnuPG, jq, Lua, GRUB, libarchive, libisoburn, squashfs-tools, Python with PyYAML and Pillow, and QEMU with OVMF.
3. Update the archiso profile version, label and live release identity for the
   candidate. Run the explicit profile sync, review the resulting changes, and commit the prepared profile. Run `scripts/prepare-release.sh`
   for read-only validation, then `scripts/build-iso.sh`. The build records its
   source commit, image digest, exact resolved package inventory, builder versions and local signed-package hashes in out/. Packages still come from rolling mirrors: this is traceability, not bit-for-bit reproducibility.
4. Run `scripts/test-iso.sh bios --release`, `scripts/test-iso.sh uefi --release`, then test the
   installer on each disposable virtual disk and boot with `scripts/test-iso.sh installed-uefi --release` and `scripts/test-iso.sh installed-bios --release`. Release mode requires the ISO checksum, source commit and build provenance, hashes the image, and isolates the BIOS/UEFI disks and UEFI variable store by candidate identity. Legacy VM mode is for development only. Use only disposable disks. Create and complete the candidate-bound evidence report below.

## Candidate evidence

From the root of the clean build checkout:

```bash
ROOT="$PWD"
source scripts/release-profile.sh
python scripts/release-evidence.py template "out/$ISO" "testing/release-evidence/$ISO.json"
```

Complete each test only after observing success on that exact ISO. Record
specific commands, logs and screenshots in the evidence descriptions. A pending,
failed, missing or mismatched report blocks release preparation. This report is
a maintainer attestation, not a substitute for running the tests.

The alpha installer currently supports ordinary ext4 partitions only. LUKS,
LVM and manual partitioning are disabled pending end-to-end support. Do not
attempt dual-boot or installation on real disks until the install path is
validated.

## Stage a GitHub draft

From the clean build checkout, run `scripts/release.sh prepare`. It writes
signed manifests, numbered parts, build provenance, runtime report, the public key and download instructions in
releases/VERSION/. Push the build commit and its annotated vVERSION tag to the
project repository. Run `scripts/release.sh upload` with an authenticated
GitHub CLI. An interrupted upload can be resumed with that same command and
the same release directory. Review any conflicting asset on the draft before
retrying. The command checks remote asset names, sizes, state and SHA-256. Upload also rechecks all required runtime gates in the authenticated staged report.

Before publishing, download the draft assets to an empty directory using
`gh release download vVERSION -R Joyceson71/GhostOS`. Follow
DOWNLOAD-INSTRUCTIONS.txt to authenticate all three manifests, verify each part
and reconstruct the ISO. Publish the draft after completing the candidate's
runtime checks.

### Offline signing handoff inventory

From the clean reviewed build checkout, export the four-package inventory
to a private directory outside the tracked source tree:

    python3 -B scripts/ghostos-signing-handoff.py > /path/to/handoff.json

Transfer the four packages and manifest to the authorized signing machine
over a trusted channel. Check out the exact reviewed source commit from
the manifest, put the four packages in repo/x86_64, and run:

    python3 -B scripts/ghostos-signing-handoff.py --verify /path/to/handoff.json

The manifest binds the exact package filenames, byte lengths, SHA-256
digests, source commit and current authorized key fingerprint. It is
unsigned and is not an authenticity claim; independently authenticate
the reviewed commit and expected digests before signing. This check
does not replace the project signature or signed repository checks.
Never transfer private signing keys or bypass the trust policy.

### Candidate CI and asset reconstruction

The manual native-release-validation workflow requires dedicated self-hosted Linux/KVM runners and a pre-provisioned signed repository (GHOSTOS_SIGNED_REPO). It does not provision private signing keys or certify a graphical installation. Source-only checks cannot substitute for the full trust gate. Review clean-tree build inputs before dispatch. Release staging verifies ordered parts with scripts/verify-split-iso.py and includes BUILD-INFO.json and RELEASE-NOTES.md in authenticated metadata. Do not upload until all candidate-bound acceptance evidence passes and publication is authorized.
