# C++17 原生后端 · 1.x 过渡工具链

`--backend=native` 指 1.x 的 C++17 转译后端。v2.0.0 将移除此路径，已有项目请查阅[迁移指南](../MIGRATING.md)。

按[快速开始](../../README.md#快速开始)下载并解压同版归档。在 Linux、macOS 或 Windows 上，实验性原生后端可以用系统 C++17 编译器构建命令行工具，无需安装 Go。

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

## 原生 HTTP 服务

HTTP 支持从 v1.4.0 候选开始提供，v1.3.0 正式包只能用默认后端运行服务。请先在源码仓库根目录构建同版编译器，再用 C++17 工具链运行服务。以下命令使用 Bash。服务监听所有网络接口的 8080 端口，请在可信网络中测试，按 Ctrl+C 停止。

```sh
go build -o bin/gorac ./cmd/gorac
./bin/gorac --backend=native run examples/requests.gr
```

在另一个终端执行。第一条请求返回用户信息，第二条返回 `{"message":"你好, Gora"}`。

```sh
curl -i http://127.0.0.1:8080/user/1
curl -i -H 'Content-Type: application/json' -d '{"greeting":"你好"}' http://127.0.0.1:8080/hello/Gora
```

已有下节的原生第三代编译器时，在相同版本的源码目录中也能直接构建服务，全程无需 Go 工具链。

```sh
./stage3 --backend=native emit examples/requests.gr . > server.cpp
c++ -std=c++17 -pthread -O1 server.cpp -o server
./server
```

- 使用系统 TCP 套接字。优先使用 IPv6 双栈，不可用时尝试 IPv4。Windows 由 MSVC 链接 Winsock。支持明文 HTTP/1.0 和 HTTP/1.1 的路径形式请求，每个连接处理一次请求后关闭。暂不提供 TLS、持久连接或 HTTP/2。
- GET 路由支持 HEAD。固定段优先，按段解码路径参数，查询串不参与匹配。无匹配路径返回 404，方法不匹配返回 405 与 `Allow`。声明了 `cors` 时按[语言规范](../spec/01-language.md)处理来源和预检。
- 首次读取 `req.json` 时解析并缓存单个 UTF-8 对象。支持 Content-Length 和分块请求体，允许最多 1 MiB，嵌套深度限制为 128。整段转发保留数字文本。字段读取与错误状态见[请求与响应](http.md)。HTML 插值遵循下文的模板规则。
- 最多 8 个工作线程同时处理连接。请求行、头部、分块元数据和尾部合计最多 64 KiB。每个请求独立限制函数调用深度 128、总调用 10 万次、迭代器调用 100 万次和累计数据预算 16 MiB。这些预算由同一请求的任务共享，调用深度按任务单独计算。

## 通道和站点

分别运行下列程序，切换前按 Ctrl+C 停止。两者都监听所有网络接口的 8080 端口。

```sh
./bin/gorac --backend=native run examples/channels.gr
./bin/gorac --backend=native run examples/site.gr
```

- [通道示例](http.md)中，`/stream` 遍历无缓冲通道并返回 `{"sum":6}`。每个请求最多启动 64 个任务。重复关闭通道无副作用，关闭后单独收发返回 500，等待超时返回 504。5 秒期限从处理器开始计算。响应前取消等待并回收所有任务。
- [站点](site.md)中的布局、组件和外部视图在编译时展开。静态目录合计最多 4096 个文件、16 MiB。忽略隐藏文件，拒绝符号链接和指向私有模板的硬链接。运行时按嵌入的文件名匹配，支持 HEAD、单段与多段字节范围。原生后端使用内置的常见扩展名映射，其他文件返回 `application/octet-stream`。系统额外注册的 MIME 类型可能与 Go 后端不同。
- 在站点运行时，用 `curl -i -H 'Range: bytes=0-4' http://127.0.0.1:8080/assets/site.css` 查看 206 响应和前五个字节 `:root`。模板目录不会成为公开路由。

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
- 两版编译器的 `check` 和 `emit` 都支持 `--backend=native`。仅 Go 版提供 `build` 和 `run`。默认后端保持 Go，也可显式选 `--backend=go`。原生模式遇到未实现的内置操作时报告 [E088](../spec/02-compiler.md#定位与错误码)，不会自动切换工具链。
- 原生程序支持[自举核心](../spec/04-compatibility.md#自举源码可以使用什么)和[工具接口](../spec/01-language.md#工具程序的文件和数据接口v110)。`read_local` 和 `read_tree` 要求可信根目录和构建期间保持不变的输入，逐级匹配大小写，拒绝符号链接。目录遍历排除隐藏项，以文件身份排除私有输入。原始数据合计最多 16 MiB、4096 个文件。
- `data.encode` 编码 JSON，`data.decode_string` 解码单个 JSON 字符串。`data.render_html` 仅接收可信模板，支持 Gora 的条件、单层列表、根字段引用和当前元素。按 HTML 文本、带引号或无引号的属性、URL、查询参数、脚本和样式等上下文处理字段。保留纯字面页面，带插值的页面移除 HTML 注释。各分支须能合并到一致的上下文。所有分支的字段及列表工作量在输出前检查，转义后正文最多 16 MiB。原生实现面向[语言规范中的模板语法](../spec/01-language.md#模板条件与列表)，不提供任意 Go 模板函数或管道。
- [原生运行时](https://github.com/goralang/Gora/tree/main/internal/native)使用写时复制和引用计数。默认发布的 `gorac` 仍包含 Go 运行时，`dev` 和发布流程仍依赖 Go。整个工具链的[独立构建验收](../design/bootstrap.md#独立构建验收)尚未完成。

## 复验

在仓库根目录使用 Python 3.9+。原生重建脚本在临时目录中构建三代，清空各代编译器的 PATH，检查 Go 构建信息和运行时标记，并核对全部 23 个示例、诊断、资源限制、类型索引、JSON、模板和 8 个 HTTP 服务。使用 `--out 新目录` 保留各代源码和程序。

```sh
python3 scripts/native_bootstrap.py ./bin/gorac --extensive
```

Linux 和 macOS 可另运行 `python3 scripts/check_native.py ./bin/gorac --full`，覆盖编译器之外的 14 个命令行示例，并将 8 个服务的实际响应与 Go 后端对照。独立的前端参考程序和对照服务需要 Go。
