# Gora LLVM 工具链

把整个目录解压到可写位置。在该目录打开终端，Windows 请用 Developer PowerShell，把下方的 `./gorac` 换成 `.\gorac.exe`。

```sh
./gorac version
./gorac fmt examples/words.gr
./gorac check examples/site.gr
./gorac ir examples/words.gr
./gorac emit examples/words.gr > words.ll
./gorac build examples/words.gr -o words
./gorac run examples/words.gr
./gorac dev examples/site.gr
```

- 前五条命令只需解压目录。`build`、`run` 和 `dev` 需要 Clang 18 或更新版本、系统 C 运行库与链接器。Linux 安装 Clang、binutils 和 libc 开发文件。macOS 安装 Xcode Command Line Tools 和当前 SDK。Windows 安装 LLVM、对应架构的 MSVC 链接器和 Windows SDK。可用 `CLANG` 指定可执行文件路径。
- `fmt --check` 检测差异，`fmt -w` 原地写入。`--lang=zh` 选择中文源码诊断。`run 文件.gr -- 参数` 传递程序参数。`dev` 仅监听本机，等待启动提示后访问，修改输入自动重建，按 Ctrl+C 停止。
- `internal/llvm` 必须与编译器一同保留。应用程序编译完成后只需系统运行库。`examples/gorac.gr` 是编译器入口，自编译时请把输出放在本目录。
- 离线恢复需要 Python 3.10+、Clang 和上述系统工具。先在可信位置核对归档的 SHA256SUMS，保留一份完整离线副本。在新目录解压，运行 `python3 -I bootstrap/bootstrap.py --evidence evidence`，Windows 可用 `python`。脚本核对源码和引导摘要，重建三代并验证复编结果。如有差异，停止使用该副本，从完整归档重新解压。
