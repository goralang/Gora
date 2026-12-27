# 安装与使用 LLVM 工具链

## 选择平台

选择系统与处理器都匹配的归档。Linux 和 macOS 使用 `tar.gz`，Windows 使用 `zip`。Apple Silicon、Windows on Arm 与 Linux AArch64 选 `arm64`，Intel 与 AMD 64 位机器选 `amd64`。核对同批 `SHA256SUMS`，在新目录完整解压。便携包可在解压目录直接运行。要在其他目录使用 `gorac`，请先[设置环境变量](#设置环境变量)。

| 平台 | 编译和链接所需环境 |
| --- | --- |
| Linux | 支持 `statx` 的 64 位 Linux、glibc 开发文件、Clang 与 binutils |
| macOS | Xcode Command Line Tools 中的 Apple Clang、系统链接器与 SDK |
| Windows | LLVM 的 `clang.exe`、目标架构的 MSVC 链接器与 Windows SDK，从对应架构的 Developer PowerShell 启动 |

使用支持 LLVM 不透明指针的 Clang。用 `clang --version` 确认工具来源，必要时设置环境变量 `CLANG` 为可执行文件的路径。`version`、`fmt`、`check`、`ir`、`emit` 和 `test --list` 无需启动 Clang。生成应用可在兼容系统上单独运行。编译器应与 `internal/llvm` 一起移动。

## 版本要求与一行安装

仅支持 amd64、arm64。Linux 需要 [statx](https://man7.org/linux/man-pages/man2/statx.2.html)（内核 4.11、glibc 2.28 开始提供），预编译程序还受链接时使用的 glibc 版本约束。用 `ldd --version` 核对本机。上游 [LLVM 15 起默认使用不透明指针](https://llvm.org/docs/OpaquePointers.html)，这是 IR 语法要求，不能据此保证某个旧版 Clang 能链接整套 SDK。从 2.2.0 起，SDK 已内置 [LSP](lsp.md)，离线重建也无需 Python。旧版 2.1.1 包在这两种场景仍需要 Python 3.10+。

核对 [2.9.0 正式包](https://github.com/goralang/Gora/releases/tag/v2.9.0)中的 gorac 可执行文件，两种 Linux 架构用到的最高 glibc 符号版本均为 2.38，两种 macOS 架构的最低部署目标均为 15.0。低于这些要求的主机请在兼容环境重建。Windows 只列实际验收环境，未对更早系统逐版测试。

下表给出 [2.9.0 六平台实际验证环境](https://github.com/goralang/Gora/actions/runs/52071118761)，两列依次为 amd64 和 arm64。安装后可在 SDK 根目录[运行模块示例](#第一个程序)，预期输出 `42`。

| 平台 | amd64 | arm64 |
| --- | --- | --- |
| Linux | Ubuntu 26.04、Clang 21 | Ubuntu 24.04、Clang 18 |
| macOS | 15、Apple Clang 17 | 15、Apple Clang 17 |
| Windows | Server 2025、Clang 20 | Windows 11、Clang 22 |

从[正式发布页](https://github.com/goralang/Gora/releases/latest)下载并校验后，在下载目录执行相应的一行。以下以 2.9.0 和常见架构为例，文件名按实际下载替换。macOS 缺少开发工具时先运行 `xcode-select --install`，Windows 需单独准备 LLVM 和带目标架构工具的 MSVC 开发环境。

| 系统 | 命令 |
| --- | --- |
| Debian / Ubuntu | `sudo apt install clang binutils libc6-dev ./gorac_v2.9.0_linux_amd64.deb` |
| Fedora | `sudo dnf install clang binutils glibc-devel ./gorac_v2.9.0_linux_amd64.rpm` |
| macOS | `sudo installer -pkg ./gorac_v2.9.0_darwin_arm64.pkg -target /` |
| Windows PowerShell | `Start-Process -Wait -FilePath .\gorac_v2.9.0_windows_amd64.exe` |

从 2.9 升级时，按[升级与回退说明](../spec/04-compatibility.md#从-29-升级到-210)保留原项目和编译器。运行[入库排名](../EXAMPLES.md#入库排名)核对稳定排序，再试用[逐层扩大选区](lsp.md#逐层扩大选区)。

从 2.8 升级时，按[升级与回退说明](../spec/04-compatibility.md#从-28-升级到-29)保留旧环境。运行[入库汇总](../EXAMPLES.md#入库汇总)，再在编辑器中查看[构造字段提示](lsp.md#构造字段提示)。

从 2.7 升级时，先保留原 SDK，按[2.8 升级与回退说明](../spec/04-compatibility.md#从-27-升级到-28)验证现有程序。试跑[库存预检](../EXAMPLES.md#库存预检)并在编辑器中[重命名循环变量](lsp.md#局部变量)。

从 2.6 升级时，按[2.7 升级与回退说明](../spec/04-compatibility.md#从-26-升级到-27)保留旧版。再用[按行采样](../EXAMPLES.md#按行采样)核对命令行、HTTP 和测试。

从 2.4 升级时，保留完整旧 SDK，按[2.5 升级与回退说明](../spec/04-compatibility.md#从-24-升级到-25)核对检查、测试和编辑器设置。

从 2.3 升级时，先将 2.4 便携包解压到独立目录，按[升级与回退说明](../spec/04-compatibility.md#从-23-升级到-24)验证现有项目。仍使用 2.2 的项目请同时核对 [2.3 的兼容性变化](../spec/04-compatibility.md#从-22-升级到-23)。

## 系统安装包

从 2.2.1 起，系统安装包会配置命令入口。安装或卸载后请重新打开终端和 VS Code。便携归档不修改 PATH。按系统和 CPU 选择同一版本的一个文件，先核对同批 `SHA256SUMS`。安装包不含 Clang 或平台 SDK，未做系统代码签名或 macOS 公证。开发包和候选包建议在隔离环境中试用。

| 平台 | 安装 | SDK 目录与卸载 |
| --- | --- | --- |
| Debian、Ubuntu | `sudo apt install ./文件名.deb` | `/usr/lib/gora`，用 `sudo apt remove gorac` 卸载 |
| Fedora 等 RPM 系统 | `sudo dnf install ./文件名.rpm` | `/usr/lib/gora`，用 `sudo dnf remove gorac` 卸载 |
| macOS | 打开 `.pkg`，按系统安装器提示操作 | `/usr/local/lib/gora`，2.2.1 起用 `sudo /usr/local/libexec/gora-uninstall` 卸载。更早版本按其包内说明处理 |
| Windows | 打开安装程序 `.exe`，按当前用户安装 | 默认在 `%LOCALAPPDATA%\Programs\Gora`，可在“已安装的应用”中卸载 |

- **Linux**　DEB 和 RPM 在 `/usr/bin` 创建 `gorac` 链接，卸载时包管理器同时删除链接。无需修改个人 shell 配置。
- **macOS**　PKG 创建 `/usr/local/bin/gorac` 和 `/etc/paths.d/gora`。使用 `path_helper` 的新登录终端可找到命令。卸载工具按安装清单清理 SDK、原始链接和未改动的路径文件，保留额外文件。不要只执行 `pkgutil --forget`，它只注销安装收据。
- **Windows**　EXE 将实际安装目录追加到当前用户的 `Path`。已存在的等价条目不重复添加，卸载时仅移除安装器写入的条目。先前手动添加的路径需要自行维护。含 `;` 或 `%` 的路径无法安全追加，请改用其他目录。若旧程序排在前面，用 `Get-Command gorac -All` 检查顺序。

若要跟随下文修改示例或重建编译器，先把整个 SDK 复制到可写的新目录，保留 `internal/llvm`，避免覆盖包管理器维护的文件。

## 设置环境变量

在 SDK 目录以外运行 `gorac version`。如果能看到预期版本和平台，就可以跳过 PATH 设置。将包含 `gorac` 或 `gorac.exe` 的目录加入 `PATH`，保留可执行文件旁的 `internal/llvm`。

### Linux 和 macOS

系统包通常已可直接使用。找不到命令时，先确认 `/usr/bin`（Linux）或 `/usr/local/bin`（macOS）在 `PATH` 中。便携包假设解压到 `$HOME/opt/gora`，按实际目录修改第一行。源码构建可改用仓库内 `dist/sdk` 的绝对路径。

```sh
export PATH="$HOME/opt/gora:$PATH"
command -v gorac
gorac version
```

`export` 只影响当前终端和从它启动的进程。要长期生效，将第一行加入 Bash 的 `~/.bashrc` 或 Zsh 的 `~/.zshrc`，重新打开终端。若使用 Bash 登录 shell，在登录配置中加载 `~/.bashrc`。切换版本时替换旧行，避免重复追加。

### Windows PowerShell

使用 2.2.1 及以上版本的系统安装包通常可跳过此步。以下命令以安装程序的默认目录为例。便携包或自定义安装请把 `$sdk` 改成实际目录。编译程序时请在与目标架构匹配的 Developer PowerShell 中运行。

```powershell
$sdk = Join-Path $env:LOCALAPPDATA 'Programs\Gora'
$env:Path = "$sdk;$env:Path"
Get-Command gorac -All
gorac version
```

要长期生效，在开始菜单搜索“编辑帐户的环境变量”，编辑用户变量 `Path`，新建一项，填入在 PowerShell 中执行 `$sdk` 后显示的完整目录。保留其他条目，关闭并重新打开终端。若仍找到旧版，按 `Get-Command gorac -All` 的结果检查重复路径。

### 可选设置

| 变量 | 何时设置 |
| --- | --- |
| `CLANG` | 默认从 `PATH` 查找 `clang` 或 `clang.exe`。要固定版本，填可执行文件的绝对路径，省略编译参数。仍需系统链接器与平台开发文件 |
| `GORA_CACHE_DIR` | 更改[工作区增量缓存](projects.md#并行执行与增量编译)的位置。使用当前用户专用的绝对路径，父目录须存在。此变量不改变 Git 依赖的存放位置 |
| `GORA_HTTP_CONNECTIONS`、`GORA_HTTP_SHUTDOWN_MS`、`GORA_HTTP_STATS` | 在启动[HTTP 服务](http.md#连接上限和过载响应)的进程中设置。默认同时处理 12 个连接、停服等待 5000 毫秒、关闭统计 |

例如，以下设置只在当前终端及其子进程中生效。按需选择，先确认 Clang 路径存在。

```sh
export CLANG="/usr/bin/clang"
export GORA_CACHE_DIR="$HOME/.gorac-work"
```

```powershell
$env:CLANG = 'C:\Program Files\LLVM\bin\clang.exe'
$env:GORA_CACHE_DIR = Join-Path $env:LOCALAPPDATA 'gorac-work'
```

恢复默认值可用 `unset CLANG GORA_CACHE_DIR`，PowerShell 用 `Remove-Item Env:CLANG, Env:GORA_CACHE_DIR -ErrorAction SilentlyContinue`。若曾持久化设置，还需移除对应配置并重启终端和编辑器。2.2 的语言服务忽略 `GORA_PYTHON`。

### 验证编译与运行

在可写目录中执行以下命令，确保 `demo` 尚不存在。`gorac version` 只验证命令入口，`gorac run` 还会执行编译和链接。

```sh
gorac init demo
cd demo
gorac run
```

看到 `Hello, demo!` 后，在 `demo` 目录运行 `gorac test --cover` 即可[验证测试与覆盖率](projects.md#统计行覆盖率和限制耗时)。使用 VS Code 时请另行[下载和安装插件](lsp.md#连接-vs-code)。若终端能运行而编辑器找不到命令，重启编辑器或设置 `gora.compilerPath`。

## 编译和链接排错

| 现象 | 检查与修复 |
| --- | --- |
| `GLIBC_… not found` | 预编译文件需要更新的系统库。用兼容环境或在目标系统按[包内种子重建步骤](#自举编译器)操作 |
| 找不到 `runtime.ll` 或 `values.ll` | 还原完整 SDK，保留与 gorac 同级的 `internal/llvm`。避免混用版本 |
| `ptr type` 或 `expected type` | 运行 `clang --version`，用 `CLANG` 选择兼容的 Clang，避免旧版工具抢先匹配 |
| `Clang link failed`、缺 `crt1.o`、`link.exe` 或系统库 | 先读前一条链接器错误。Linux 补开发包，macOS 核对 `xcrun --show-sdk-path`，Windows 改用相同架构的 Developer PowerShell |
| E077、E078 | 从入口目录核对导入路径、大小写和权限，不能越出根目录或经过符号链接 |

## 第一个程序

回到解压后的 SDK 根目录，或进入系统安装目录的可写副本。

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

`examples/gorac.gr` 是当前编译器的源码入口。在可写的完整 SDK 副本根目录运行 `./gorac build examples/gorac.gr -o local`。保留同目录下的 `internal/llvm`，供新编译器找到运行时。Windows 用 `-o local.exe`。

从 2.2 起，可以从便携包离线重建编译器。先用可信的 `SHA256SUMS` 核对归档，再在可写的空目录解压。使用包内 `bootstrap/host.c` 和 `bootstrap/seed.ll` 冷启动，只需上述平台开发工具。无需预装 gorac、Git 或 Python。请勿在系统安装目录直接操作。2.1.1 正式包请按该包自带的说明操作。

下面的命令直接调用 `clang`。如果只设置了 `CLANG`，请将命令开头的 `clang` 换为 `"$CLANG"`，在 PowerShell 中换为 `& $env:CLANG`。Linux 或 macOS 在解压目录执行以下命令。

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
