#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export XH_PUBLIC_KEY="${XH_PUBLIC_KEY:-$PWD/verify.pub}"
export XH_SOURCE="${XH_SOURCE-https://xiaohei-pet-d7g26tcdx05bcca01-1302845103.tcloudbaseapp.com/xiaohei-test-v1}"
out="${1:?output directory}"
mkdir -p "$out"
key="$(openssl pkey -pubin -in "${XH_PUBLIC_KEY:?path to Ed25519 public PEM}" -outform DER | tail -c32 | openssl base64 -A)"
for target in "${@:2}"; do
   os=${target%-*}; arch=${target#*-}
   flags="-s -w -X main.publicKey=$key -X main.source=${XH_SOURCE:-}"
   if [ "$os" = windows ]; then flags="$flags -H=windowsgui"; fi
   CGO_ENABLED=0 GOOS=$os GOARCH=$arch go build -trimpath -ldflags "$flags" -o "$out/Update-$target" .
done
