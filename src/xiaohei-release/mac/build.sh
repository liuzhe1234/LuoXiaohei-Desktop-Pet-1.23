#!/bin/bash
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
payload="$1"
out="$2"
mkdir -p "$out"
stage="$(mktemp -d "$out/stage.XXXXXXXX")"
app="$stage/安装罗小黑桌宠.app"
contents="$app/Contents"
mkdir -p "$contents/MacOS" "$contents/Resources"
cp "$payload/罗小黑桌宠-macOS.zip" "$contents/Resources/Pet.zip"
cp "$payload/罗小黑桌宠.app/Contents/Resources/Pet.icns" "$contents/Resources/"
cat > "$contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleName</key><string>安装罗小黑桌宠</string>
<key>CFBundleExecutable</key><string>Install</string>
<key>CFBundleIdentifier</key><string>studio.xiaohei.installer</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.24.1</string>
<key>CFBundleVersion</key><string>26</string>
<key>CFBundleIconFile</key><string>Pet</string>
<key>LSMinimumSystemVersion</key><string>12.0</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
for arch in arm64 x86_64; do
 xcrun swiftc -swift-version 5 -O -target "$arch-apple-macos12.0" -framework AppKit "$here/Installer.swift" -o "$out/$arch"
done
lipo -create "$out/arm64" "$out/x86_64" -output "$contents/MacOS/Install"
codesign --force --sign - "$app"
codesign --verify --strict "$app"
lipo -archs "$contents/MacOS/Install"
dmg="$out/Xiaohei-macOS.dmg"
hdiutil create -fs HFS+ -size 172m -format UDZO -volname '安装罗小黑桌宠' -srcfolder "$stage" "$dmg"
hdiutil verify "$dmg"
mount="$(mktemp -d "$out/check.XXXXXXXX")"
hdiutil attach -readonly -nobrowse -mountpoint "$mount" "$dmg"
trap 'hdiutil detach "$mount"' EXIT
codesign --verify --strict "$mount/安装罗小黑桌宠.app"
"$mount/安装罗小黑桌宠.app/Contents/MacOS/Install" --test "$out/finish.png"
shasum -a 256 "$dmg"
