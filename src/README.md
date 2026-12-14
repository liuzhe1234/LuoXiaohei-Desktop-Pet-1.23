# 构建桌宠

以下命令从项目根目录运行。普通用户直接使用根目录的两个安装程序之一。

- `xiaohei-mac` 包含 Swift 与 AppKit 客户端、图集和原始素材。保留目录层级，Windows 会读取其中的图片和共用头文件。
- `xiaohei-release` 包含 Windows 客户端、两端安装向导与 Go 更新助手。
- `update/verify.pub` 是公开验签材料，只能验证更新。签名私钥由发布者另行保管。客户端会拒绝签名不匹配的更新。

## 更新助手

需要 Bash、Go 1.22 或更新版本和 OpenSSL 3。在各自的构建机上执行。更新地址仅用于客户端检查签名更新，可以通过环境变量覆盖。测试独立通道时，使用与测试签名相符的公钥和独立的 HTTPS 地址。

```sh
export XH_HELPERS="$PWD/build/helpers"
bash src/xiaohei-release/update/build.sh "$XH_HELPERS" darwin-arm64 darwin-amd64 windows-amd64
(cd src/xiaohei-release/update && go test ./...)
```

## macOS

需要装有 Xcode 命令行工具的 Mac。构建通用程序、运行自检，再制作磁盘镜像。

```sh
bash src/xiaohei-mac/build.sh "$PWD/build/mac"
"$PWD/build/mac/罗小黑桌宠.app/Contents/MacOS/Xiaohei" --verify
bash src/xiaohei-release/mac/build.sh "$PWD/build/mac" "$PWD/build/dmg"
```

## Windows x64

在有 MinGW-w64 POSIX x64、Python 3、Pillow 和 nlohmann/json 头文件的 Linux 环境中，运行下列命令。XH_INCLUDE 可指向含有 nlohmann 子目录的头文件目录。

```sh
bash src/xiaohei-release/windows/build.sh "$PWD/build/windows"
```

## 版本管理

新版本需要同步修改客户端版本、安装器版本和更新助手的 bundledBuild。先用隔离环境验证安装、升级、重启回执和重复检查。打包发布时使用发布者独立保存的签名私钥，旧用户只接受相同信任来源签发的新版本。仅上传源码不会触发在线更新。请同时保留根目录的两个安装文件，确保项目 ZIP 解压后可以直接安装。
