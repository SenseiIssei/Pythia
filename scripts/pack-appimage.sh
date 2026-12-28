#!/usr/bin/env bash
# Packs the AppImage again after the Tauri build. Linux only, used by .github/workflows/release.yml.
#   scripts/pack-appimage.sh <folder with one .AppImage>
#
# 1. The bundler packs AppRun.wrapped executable by its owner only, so the app does not start for another user,
#    for example in a sandbox. The permissions are opened here.
# 2. The update information tells AppImageUpdate where the newest release is. The .zsync file written next to the
#    AppImage lets it fetch only the changed parts. Both files belong in the release, under these names.
set -euo pipefail

update="gh-releases-zsync|SenseiIssei|Chartaurus|latest|Chartaurus_*_amd64.AppImage.zsync"
packer=https://github.com/linuxdeploy/linuxdeploy-plugin-appimage/releases/download/continuous/linuxdeploy-plugin-appimage-x86_64.AppImage

cd "$1"
shopt -s nullglob
images=("$PWD"/*.AppImage)
[ ${#images[@]} -eq 1 ] || { echo "expected one AppImage in $PWD, found ${#images[@]}" >&2; exit 1; }
image=${images[0]}

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
curl -fsSL --retry 3 -o "$work/pack.AppImage" "$packer"
chmod +x "$work/pack.AppImage" "$image"

(cd "$work" && "$image" --appimage-extract > /dev/null)
app=$work/squashfs-root
chmod -R a+rX "$app"
chmod a+x "$app/AppRun" "$app/AppRun.wrapped"

rm -f "$image" "$image.zsync"
# The packer is an AppImage itself and has to run without FUSE. Only the packer: with this variable set, our own
# AppImage would start the app instead of answering --appimage-updateinformation below.
APPIMAGE_EXTRACT_AND_RUN=1 ARCH=x86_64 LDAI_OUTPUT="$image" LDAI_UPDATE_INFORMATION="$update" "$work/pack.AppImage" --appdir "$app"

# The finished file, not the folder it was made from, has to be right.
rm -rf "$app"
(cd "$work" && "$image" --appimage-extract > /dev/null)
[ "$(stat -c %A "$app/AppRun.wrapped" | cut -c10)" = x ] || { echo "AppRun.wrapped is not executable for everyone" >&2; exit 1; }
[ "$("$image" --appimage-updateinformation)" = "$update" ] || { echo "the update information is missing" >&2; exit 1; }
[ -s "$image.zsync" ] || { echo "the .zsync file is missing" >&2; exit 1; }
[ "$(sed -n 's/^SHA-1: //p' "$image.zsync" | head -1)" = "$(sha1sum "$image" | cut -d' ' -f1)" ] || { echo "the .zsync file belongs to another AppImage" >&2; exit 1; }
