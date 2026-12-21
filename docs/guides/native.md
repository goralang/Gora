# 原生后端试用 · v1.3.0

下载 [v1.3.0](https://github.com/goralang/Gora/releases/tag/v1.3.0) 对应平台的归档，校验后解压。在 Linux、macOS 或 Windows 上，实验性原生后端可以用系统 C++17 编译器构建命令行工具，无需安装 Go。

## 构建类型索引工具

在解压目录运行，先确认输出路径可以覆盖。源码用户请先[从源码构建](../../README.md#从源码构建)，再把示例中的 `./gorac` 换成 `./bin/gorac`。

```sh
./gorac --backend=native check examples/symbols/main.gr
./gorac --backend=native build examples/symbols/main.gr -o symbols-native
./symbols-native examples/positions/model.gr index.txt
cat index.txt
```

工具按声明顺序列出类型与字段。遇到重复声明、语法错误或无效 UTF-8 时，工具返回 1，保留原索引。

```text
Span start end line column
Token text span
Diagnostic code text span
```

也可临时运行，或单独保存源码交给 C++ 编译器。两种方式均输出 `中😀 7` 和 `empty 0`。

```sh
./gorac --backend=native run examples/words.gr
./gorac --backend=native emit examples/words.gr > words.cpp
c++ -std=c++17 -O1 words.cpp -o words-native
./words-native
```

## 用原生编译器连续重建

在同一版本的源码或解压目录中运行。以下 Bash 命令使用同一个 `examples/gorac.gr`。输出目录须可写，重定向会覆盖同名文件。

```sh
./gorac --backend=native build examples/gorac.gr -o stage1
./stage1 --backend=native emit examples/gorac.gr . > N2.cpp
c++ -std=c++17 -O1 N2.cpp -o stage2
./stage2 --backend=native emit examples/gorac.gr . > N3.cpp
cmp N2.cpp N3.cpp
c++ -std=c++17 -O1 N3.cpp -o stage3
./stage3 --backend=native emit examples/gorac.gr . > replay.cpp
cmp N3.cpp replay.cpp
./stage3 --backend=native check examples/symbols/main.gr
```

第一行使用 Go 编写的引导编译器。此后每代都由 Gora 版编译器生成下一代 C++，系统编译器负责链接。最后一个参数 `.` 指向含 `internal/native/` 的可信目录。原生自举只读取 `.gr` 和 `.hpp`。固定的 Unicode 17.0 字符表随包分发，普通构建不需要重建字符表。升版时才以对应版本的 Go 执行 `go generate ./internal/native`。

## 工具链与边界

- Linux 使用支持 C++17 和标准文件系统库的 GCC 或 Clang，macOS 安装 Xcode 命令行工具。默认驱动为 `c++`，可用 `CXX` 指定单个编译器路径。程序运行需要匹配的系统库。
- Windows 在与目标架构一致的 Visual Studio 开发者命令提示符中使用 `cl.exe`，命令如 `gorac.exe --backend=native build examples\words.gr -o words.exe`。手动生成 C++ 时使用 cmd.exe 的字节重定向，再用 `cl /std:c++17 /utf-8 /EHsc /bigobj /O1 N2.cpp /FeStage2.exe /link /STACK:16777216` 构建。
- 两版编译器的 `check` 和 `emit` 都支持 `--backend=native`。仅 Go 版提供 `build` 和 `run`。默认后端保持 Go，也可显式选 `--backend=go`。原生模式暂不生成 HTTP 服务、通道或静态站点程序，报告 [E088](../spec/02-compiler.md#定位与错误码)，不会自动切换工具链。
- 原生程序支持[自举核心](../spec/04-compatibility.md#自举源码可以使用什么)和[工具接口](../spec/01-language.md#工具程序的文件和数据接口v110)。`read_local` 和 `read_tree` 要求可信根目录和构建期间保持不变的输入，逐级匹配大小写，拒绝符号链接。目录遍历排除隐藏项，以文件身份排除私有输入。原始数据合计最多 16 MiB、4096 个文件。
- `data.encode` 编码 JSON，`data.decode_string` 解码单个 JSON 字符串。`data.render_html` 仅接收可信模板，支持 HTML 文本、常用带引号的属性、完整 URL、路径与查询参数、条件和单层列表。脚本、样式、HTML 注释、动态属性名和无法确认的上下文会被拒绝。需要完整 Go 模板上下文时使用 Go 版编译器。
- [原生运行时](https://github.com/goralang/Gora/tree/main/internal/native)使用写时复制和引用计数。默认发布的 `gorac` 仍包含 Go 运行时，`dev`、服务和发布流程仍依赖 Go。整个工具链的[独立构建验收](../design/bootstrap.md#独立构建验收)尚未完成。

## 复验

在仓库根目录使用 Python 3.9+。原生重建脚本在临时目录中构建三代，清空各代编译器的 PATH，检查 Go 构建信息和运行时标记，并核对诊断、资源限制、类型索引、JSON 与模板。使用 `--out 新目录` 保留各代源码和程序。

```sh
python3 scripts/native_bootstrap.py ./bin/gorac --extensive
```

Linux 和 macOS 可另运行 `python3 scripts/check_native.py ./bin/gorac --full`，覆盖编译器之外的 14 个命令行示例。该项使用 Go 构建独立的前端参考程序。
