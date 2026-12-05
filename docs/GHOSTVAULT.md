# GhostVault

Phase 04: an on-demand GTK3 interface for password-protected encrypted
copies of individual files. Open with Ctrl+Alt+V, search GhostVault in
GhostCommand, or run ghost-vault.

Select Encrypt a copy, choose a regular file (up to 512 MiB), enter a
visible label and confirm a strong password. Choose Decrypt / export to
write a separate plaintext file. Each operation needs the corresponding
password. There is no unlocked mount, stored password or background
service, and nothing automatically deletes or overwrites a source file.
Different files may use different passwords. Keep a secure backup of the
ciphertext and remember the corresponding passphrases.

## Security scope

GnuPG symmetric encryption uses AES-256, iterated salted SHA-256 S2K with
a requested count of 65011712 and GnuPG integrity protection. Decryption
requires a successful exit, DECRYPTION_OKAY and GOODMDC. A fresh temporary
GnuPG home, no-options, no-autostart and no-symkey-cache avoid persistent
GnuPG configuration and agent caching. Passphrases enter through stdin,
not argv, environment variables or logs. Password fields are cleared after
the dialog; Python/GTK memory is not guaranteed to be securely erased.
This is not protection against malware, a compromised OS or an attacker
who can access the live session.

The private vault directory is XDG_DATA_HOME/ghostos/vault (normally
~/.local/share/ghostos/vault), mode 0700; ciphertext files are mode 0600.
Labels, sizes and timestamps remain visible. Use non-sensitive labels.
Originals and exported files are plaintext and remain in place. Exports
are staged privately in the destination directory, then published without
overwriting any existing file after integrity validation; the destination
filesystem must support hard links. Normal failure removes the staged
file. A crash or sudden power loss during export can leave a private
.ghostvault-* plaintext staging file in the selected destination directory;
review and remove such leftovers. No secure deletion is promised. This is
not full-disk encryption or a mounted encrypted filesystem.

The password is requested for every action rather than a timed unlock.
A forgotten password can mean permanent data loss. Test recovery before
relying on the vault and keep offline backups. No personal files are
encrypted by the tests. The format is standard OpenPGP symmetric ciphertext,
not a proprietary GhostOS cryptographic format.

## Validation

Run ghost-vault --check to check backend availability and
python scripts/check-ghost-vault.py for disposable GnuPG round-trip,
wrong-password, corruption, private permissions and no-overwrite tests.
