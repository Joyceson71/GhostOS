# Shared by the x86_64 build, VM test and release commands.
declare -A file_permissions=()
source "$ROOT/iso/ghostos/profiledef.sh"
[[ "$iso_version" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$ && "$iso_name" == ghostos ]] || {
    echo "Invalid GhostOS release identity in profiledef.sh" >&2
    exit 1
}
ISO="$iso_name-$iso_version-x86_64.iso"
KEY=EC8BD28334A48E3115C43FF2925C7CC07B4B013E
