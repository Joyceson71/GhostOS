# GhostFS: storage diagnostics and recovery metadata

GhostOS currently uses ext4 on plain partitions. GhostFS is a lightweight
diagnostic and recovery-inventory utility, not a new filesystem, snapshot
engine, disk repair tool or data backup program.

## Usage

From a source checkout:

    bash tools/ghostctl fs health
    bash tools/ghostctl fs json

After installing the verified ghostctl 0.3.0-1 package, use ghostctl fs.
Diagnostics read filesystem usage, mount layout, block-device capacities and
discard capabilities, ext4 error counters, failed units and TRIM timer state.
Warnings highlight 90% or greater space/inode usage and nonzero ext4 errors.
Missing data is not a successful health check.

## Private recovery inventory

Create a new private directory in your home (do not reuse an existing
directory with different permissions):

    mkdir -m 700 "$HOME/ghostfs-recovery"
    bash tools/ghostctl fs inventory "$HOME/ghostfs-recovery"

The command creates a unique child directory containing storage metadata,
installed package versions, explicitly installed package names, recovery
notes and SHA256SUMS. It prints the resulting path. To verify, pass that
exact absolute child path:

    bash tools/ghostctl fs verify /absolute/path/to/ghostfs-inventory

The verifier rejects unexpected files, symlinks, hard links, non-private
permissions and checksum mismatches. The inventory contains local system
metadata; do not publish it. It does not contain file contents, partition
images, credentials or boot files, and hashes do not authenticate it.
Store a copy separately from the affected disk. Keep independently tested
data and configuration backups. There is no automatic restore command.

## Development laptop baseline

On 2026-12-03, the root is ext4 on NVMe, with about 213 GiB available before
the latest build files, approximately 2% inode usage and zero recorded
ext4 errors. The EFI system partition is FAT. Discard capability is
advertised, but fstrim.timer is disabled. These observations do not
establish SSD health or remaining life. SMART/NVMe controller health
requires authorized device access and separate diagnostics.

## Maintenance and recovery policy

- Review discard support across the entire storage stack before an
  administrator elects to enable periodic fstrim.timer. Do not enable it
  automatically or force discard on an unsupported device.
- Never perform e2fsck repairs on a mounted root filesystem. Back up data,
  use trusted rescue media, identify the correct offline device, and
  review diagnostics before authorizing repair.
- Preserve ext4 and the current partition layout. Native snapshots would
  require a deliberate storage architecture and tested migration; do not
  convert the live root filesystem for this purpose.
- Full recovery still needs tested data backups, boot recovery and
  package-reinstallation procedures. Test in disposable VMs first.

The tool makes no system configuration changes and has no background service.
