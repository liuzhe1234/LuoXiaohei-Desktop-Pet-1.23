#!/bin/bash
set -eu
cd "$(dirname "$0")"
out="${1:-build}"
bundle="$out/罗小黑桌宠.app"
mkdir -p "$bundle/Contents/MacOS" "$bundle/Contents/Resources" "$out/Pet.iconset"
cp Info.plist "$bundle/Contents/Info.plist"
cp -R Sprites "$bundle/Contents/Resources/"
cp -R Original/dsh-xiaohei "$bundle/Contents/Resources/"
cp NOTICE.md "$bundle/Contents/Resources/"
for size in 16 32 128 256 512; do
  sips -s format png -z "$size" "$size" Sprites/lick-0.png --out "$out/Pet.iconset/icon_${size}x${size}.png" >/dev/null
  double=$((size * 2))
  sips -s format png -z "$double" "$double" Sprites/lick-0.png --out "$out/Pet.iconset/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$out/Pet.iconset" -o "$bundle/Contents/Resources/Pet.icns"
for arch in arm64 x86_64; do
  xcrun swiftc -import-objc-header Sources/Gaze.h -swift-version 5 -O -target "${arch}-apple-macos12.0" -framework AppKit Sources/*.swift -o "$out/Xiaohei-$arch"
done
lipo -create "$out/Xiaohei-arm64" "$out/Xiaohei-x86_64" -output "$bundle/Contents/MacOS/Xiaohei"
"$out/Xiaohei-$(uname -m)" --prepare-thumbnails "$bundle/Contents/Resources/Sprites"
helpers="${XH_HELPERS:?folder with Update-darwin-arm64 and Update-darwin-amd64}"
lipo -create "$helpers/Update-darwin-arm64" "$helpers/Update-darwin-amd64" -output "$bundle/Contents/MacOS/Update"
chmod 755 "$bundle/Contents/MacOS/Update"
codesign --force --sign - "$bundle/Contents/MacOS/Update"
codesign --force --sign - "$bundle"
codesign --verify --strict "$bundle"
ditto -c -k --keepParent "$bundle" "$out/罗小黑桌宠-macOS.zip"
