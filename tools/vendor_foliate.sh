#!/bin/sh
# Copy foliate-js at a given commit into avid/web/foliate-js. Review the diff after.
set -eu
commit=${1:?usage: tools/vendor_foliate.sh <commit>}
root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
git clone -q https://github.com/johnfactotum/foliate-js.git "$work/repo"
git -C "$work/repo" checkout -q "$commit"
dest="$root/avid/web/foliate-js"
mkdir -p "$dest/vendor"
for f in view epubcfi progress overlayer text-walker epub comic-book fb2 mobi \
         fixed-layout paginator search footnotes; do
    cp "$work/repo/$f.js" "$dest/"
done
cp "$work/repo/LICENSE" "$dest/"
cp "$work/repo/vendor/zip.js" "$work/repo/vendor/fflate.js" "$dest/vendor/"
# Avid's own fixes, kept as patches so an update keeps them (see VENDOR.md).
for p in "$root"/tools/patches/foliate-*.patch; do
    patch -s -d "$dest" -p1 < "$p"
done
sed -i "s/^- Commit: .*/- Commit: $commit/" "$dest/VENDOR.md"
echo "foliate-js $commit copied to $dest"
