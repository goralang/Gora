# 安装与使用 LLVM 工具链

## 选择平台

选择系统与处理器都匹配的归档。Linux 和 macOS 使用 `tar.gz`，Windows 使用 `zip`。Apple Silicon、Windows on Arm 与 Linux AArch64 选 `arm64`，Intel 与 AMD 64 位机器选 `amd64`。核对同批 `SHA256SUMS`，在新目录完整解压。以下命令在解压目录执行。

| 平台 | 编译和链接所需环境 |
| --- | --- |
| Linux | 支持 `statx` 的 64 位 Linux、glibc 开发文件、Clang 与 binutils |
| macOS | Xcode Command Line Tools 中的 Apple Clang、系统链接器与 SDK |
| Windows | LLVM 的 `clang.exe`、目标架构的 MSVC 链接器与 Windows SDK，从对应架构的 Developer PowerShell 启动 |

使用支持 LLVM 不透明指针的 Clang。用 `clang --version` 确认工具来源，必要时设置环境变量 `CLANG` 为可执行文件的路径。`version`、`fmt`、`check`、`ir`、`emit` 无需启动 Clang。生成应用可在兼容系统上单独运行。编译器应与 `internal/llvm` 一起移动。

## 版本要求与一行安装

仅支持 amd64、arm64。Linux 需要 [statx](https://man7.org/linux/man-pages/man2/statx.2.html)（内核 4.11、glibc 2.28 开始提供），预编译程序还受链接时使用的 glibc 版本约束。用 `ldd --version` 核对本机。上游 [LLVM 15 起默认使用不透明指针](https://llvm.org/docs/OpaquePointers.html)，这是 IR 语法要求，不能据此保证某个旧版 Clang 能链接整套 SDK。主分支的 SDK 已内置 [LSP](lsp.md)，离线重建也无需 Python。已发布的 2.1.1 包在这两种场景仍需要 Python 3.10+。

核对 [2.1.1 正式包](https://github.com/goralang/Gora/releases/tag/v2.1.1)中的 gorac 可执行文件，两种 Linux 架构用到的最高 glibc 符号版本均为 2.34，两种 macOS 架构的最低部署目标均为 15.0。低于这些要求的主机请在兼容环境重建。Windows 只列实际验收环境，未对更早系统逐版测试。

下表给出 [2.1.1 六平台实际验证环境](https://github.com/goralang/Gora/actions/runs/50859367096)，两列依次为 amd64 和 arm64。新环境先试 `gorac run examples/modules.gr`，预期输出 42。

| 平台 | amd64 | arm64 |
| --- | --- | --- |
| Linux | glibc 2.43、Clang 21 | glibc 2.39、Clang 18 |
| macOS | 15、Apple Clang 17 | 15、Apple Clang 17 |
| Windows | Server 2025、Clang 20 | Windows 11、Clang 22 |

从[正式发布页](https://github.com/goralang/Gora/releases/latest)下载并校验后，在下载目录执行相应的一行。以下以 2.1.1 和常见架构为例，文件名按实际下载替换。macOS 缺少开发工具时先运行 `xcode-select --install`，Windows 需单独准备 LLVM 和带目标架构工具的 MSVC 开发环境。

| 系统 | 命令 |
| --- | --- |
| Debian / Ubuntu | `sudo apt install clang binutils libc6-dev ./gorac_v2.1.1_linux_amd64.deb` |
| Fedora | `sudo dnf install clang binutils glibc-devel ./gorac_v2.1.1_linux_amd64.rpm` |
| macOS | `sudo installer -pkg ./gorac_v2.1.1_darwin_arm64.pkg -target /` |
| Windows PowerShell | `Start-Process -Wait -FilePath .\\gorac_v2.1.1_windows_amd64.exe` |

### 编译和链接排错

| 现象 | 检查与修复 |
| --- | --- |
| `GLIBC_… not found` | 预编译文件需要更新的系统库。用兼容环境或在目标系统用归档内的自举脚本重建 |
| 找不到 `runtime.ll` 或 `values.ll` | 还原完整 SDK，保留与 gorac 同级的 `internal/llvm`。避免混用版本 |
| `ptr type` 或 `expected type` | 运行 `clang --version`，用 `CLANG` 选择兼容的 Clang，避免旧版工具抢先匹配 |
| `Clang link failed`、缺 `crt1.o`、`link.exe` 或系统库 | 先读前一条链接器错误。Linux 补开发包，macOS 核对 `xcrun --show-sdk-path`，Windows 改用相同架构的 Developer PowerShell |
| E077、E078 | 从入口目录核对导入路径、大小写和权限，不能越出根目录或经过符号链接 |

## 系统安装包

v2.0.0 仅提供便携归档。从 2.1 起，可选择下列系统安装包。按系统和 CPU 选择同一版本的一个文件，先核对同批 `SHA256SUMS`。安装包不含 Clang 或平台 SDK，未做系统代码签名或 macOS 公证。开发包和候选包建议在隔离环境中试用。

| 平台 | 安装 | SDK 目录与卸载 |
| --- | --- | --- |
| Debian、Ubuntu | `sudo apt install ./文件名.deb` | `/usr/lib/gora`，用 `sudo apt remove gorac` 卸载 |
| Fedora 等 RPM 系统 | `sudo dnf install ./文件名.rpm` | `/usr/lib/gora`，用 `sudo dnf remove gorac` 卸载 |
| macOS | 打开 `.pkg`，按系统安装器提示操作 | `/usr/local/lib/gora`。卸载前用 `pkgutil --files org.goralang.gorac` 核对清单，只移除该包安装的文件和链接，再用 `sudo pkgutil --forget org.goralang.gorac` 注销收据 |
| Windows | 打开安装程序 `.exe`，按当前用户安装 | 默认在 `%LOCALAPPDATA%\Programs\Gora`，可在“已安装的应用”中卸载 |

Linux 和 macOS 分别通过 `/usr/bin/gorac` 和 `/usr/local/bin/gorac` 调用。Windows 在开始菜单打开 Gora SDK 目录，在该目录的 Developer PowerShell 中执行 `.\gorac.exe version`。安装程序不修改 Windows PATH。

先运行 `gorac version`，再在个人工作目录编写程序。若要跟随下文修改示例或重建编译器，先把整个 SDK 复制到可写的新目录，保留 `internal/llvm`，避免覆盖包管理器维护的文件。

## 第一个程序

```sh
./gorac version
./gorac check examples/modules.gr
./gorac ir examples/modules.gr
./gorac emit examples/modules.gr > modules.ll
./gorac build examples/modules.gr -o modules
./modules
./gorac run examples/words.gr
```

`modules` 输出 `42`。`words.gr` 展示跨文件类型和 UTF-8 字节长度。Windows 使用 `.\gorac.exe`，`-o` 后写完整文件名。输出 LLVM 文本时确保重定向保留 UTF-8，旧版 PowerShell 可用 `cmd /c "gorac.exe emit examples/modules.gr > modules.ll"`。

## 服务与站点

```sh
./gorac --lang=zh dev examples/site.gr
```

等待 `serving` 后打开 [http://127.0.0.1:8080/](http://127.0.0.1:8080/)。保存模板或资源会触发重建。按 Ctrl+C 停止，再用 `./gorac build examples/site.gr -o site` 构建。普通 HTTP 服务监听所有网络接口，示例使用 8080 端口。参见[站点指南](site.md)。

## 自举编译器

`examples/gorac.gr` 是当前编译器的源码入口。用 `./gorac build examples/gorac.gr -o local` 构建一份编译器，放在安装目录下供它找到运行时。Windows 用 `-o local.exe`。

**2.2 工具链。** 先用可信的 `SHA256SUMS` 核对归档，再在可写的空目录解压。使用包内 `bootstrap/host.c` 和 `bootstrap/seed.ll` 冷启动，只需上述平台开发工具。无需预装 gorac、Git 或 Python。请勿在系统安装目录直接操作。2.1.1 正式包请按该包自带的说明操作。

Linux 或 macOS 在解压目录执行以下命令。

```sh
clang -std=c11 -O1 -c bootstrap/host.c -o internal/llvm/host.o
clang -Wno-override-module -O1 bootstrap/seed.ll internal/llvm/host.o -o stage0
./stage0 bootstrap
./gorac version
./gorac run examples/modules.gr
```

Windows 在目标架构对应的 Developer PowerShell 中执行。arm64 请将 `x86_64` 换成 `aarch64`。每一步成功后再继续。

```powershell
$target = "--target=x86_64-pc-windows-msvc"
clang $target -D_CRT_SECURE_NO_WARNINGS -std=c11 -O1 -c bootstrap/host.c -o internal/llvm/host.o
clang $target -Wno-override-module -O1 "-Wl,/STACK:16777216" "-Wl,/Brepro" bootstrap/seed.ll internal/llvm/host.o -o stage0.exe
.\stage0.exe bootstrap
.\gorac.exe version
.\gorac.exe run examples/modules.gr
```

`stage0 bootstrap` 从自身所在目录读取编译器源码，生成 IR 并与 `bootstrap/seed.ll` 逐字节比较。一致后才链接并替换同目录下的 `gorac`。最后一条命令应输出 `42`。若出现 `bootstrap IR mismatch`，请重新核对归档并换空目录重试。复编比对无法代替运行种子前的来源校验。

## 当前限制

只支持当前系统和架构，跨系统要在目标环境重新生成 IR 与链接。`dev` 为本机开发服务，不提供无中断部署。HTTP 运行时支持请求内并发，不提供跨请求任务或 TLS。资源预算见[语言规范](../spec/01-language.md)，命令与错误码见[编译器手册](../spec/02-compiler.md)。
