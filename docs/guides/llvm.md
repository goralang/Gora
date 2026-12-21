# LLVM 工具链 · v1.9.0

## 独立包

从仓库运行 `python3 scripts/standalone.py`，完成本机验收后解压 `dist/standalone/packages/` 下的归档。需要 Git、Python 3.10+、Clang 和系统开发环境。离线使用已解压的编译器无需 Git 和 Python。各平台依赖见[包内说明](../../toolchain/README.md)。

```sh
./gorac version
./gorac fmt --check examples/words.gr
./gorac --lang=zh check examples/modules.gr
./gorac ir examples/modules.gr
./gorac emit examples/modules.gr > modules.ll
./gorac build examples/modules.gr -o modules
./gorac run examples/words.gr
./gorac dev examples/site.gr
```

`dev` 等待首次监听成功，再提示本机 URL。驱动每轮等待 250 毫秒，在子进程重算编译输入。IR 与正在服务的版本不同时才调用 Clang，链接后复查输入。语法错误和链接失败期间旧服务继续响应。换端口时先确认新进程就绪，同端口重启失败时尝试恢复旧程序。Ctrl+C 停止并回收子进程。

`build` 先写入目标旁的临时目录，成功后替换输出。`run` 使用临时程序，转发 `--` 后的参数和程序退出码。驱动的进程、路径及文件身份接口由 `bootstrap/host.c` 提供，重建编译器时自动链接 `host.o`。普通应用不需要该文件。详见[迁移清单](../MIGRATING.md)。

## 兼容入口

`gorac --backend=llvm` 把 [Gora IR](../design/ir.md) 直接转换成可读的 LLVM IR。`check` 和 `emit` 可离线使用，无需安装 LLVM。`build` 和 `run` 由 Clang 读取 `.ll`、生成机器码并调用系统链接器。程序使用系统 C 运行库、文件、线程和网络接口。从 `cmd/gorac` 构建的兼容入口默认后端仍为 Go。

v1.3.0 稳定包没有 LLVM 选项。请使用当前源码或同版候选包。v2.0.0 将只保留由 Gora 实现的 LLVM 工具链，详见[实施与验收](../design/llvm.md)和[旧项目迁移](../MIGRATING.md)。

## 试用

从源码试用时，在仓库根目录执行 `go build -o bin/gorac ./cmd/gorac`，并将下方 `./gorac` 换成 `./bin/gorac`。在候选包解压目录中可直接执行。

```sh
./gorac --backend=llvm check examples/modules.gr
./gorac --backend=llvm emit examples/modules.gr > modules.ll
./gorac --backend=llvm build examples/modules.gr -o modules
./gorac --backend=llvm run examples/modules.gr
```

最后一条命令输出 `42`。可以对照 `./gorac ir examples/modules.gr` 的调用指令，查看 `modules.ll` 中对应的 `call`。命令行程序入口为 `main`，Gora 函数使用模块编号区分同名声明。

构建需要能读取不透明指针 `ptr` 的 Clang、系统链接器及 C 运行库。可将 `CLANG` 设置为编译器的可执行路径。Windows 使用原生架构的 Visual Studio 开发环境与 `clang.exe`。Linux 需支持 `statx` 的内核和 C 运行库，macOS 需系统 SDK。生成的 `.ll` 已包含所选系统的运行时，跨系统时需重新生成。编译或链接失败会保留已有目标程序。

## 整数与控制流

将以下程序保存为 `sum.gr`，执行 `./gorac --backend=llvm run sum.gr`，输出 `8`。

```gora
sum(values) => {
    let~ total = 0
    loop n in values {
        if n > 0 {
            total = total + n
        }
    }
    ret total
}

main() => {
    print(sum([3, -2, 5]))
}
```

| 范围 | 当前行为 |
| --- | --- |
| 标量 | int64、布尔值、`none`。支持算术、比较、相等判断与一元负号。除法向零截断。 |
| 函数 | 参数、返回值、跨模块调用、递归、局部和文件级绑定、`let~` 重新赋值。调用深度上限为 128。 |
| 分支与循环 | `if`、`else`、嵌套循环和提前返回。可按码点遍历字符串，按元素遍历数组。重新绑定原变量不会改变当前迭代序列。 |
| 输出和退出 | `print` 从左到右完成实参求值，再写出整行。`exit` 接受 0 至 255。 |

整数溢出、除零、下标越界、错误的动态类型和资源超限会报告运行时错误并退出 1。最小整数除以 `-1` 会溢出，取余结果为 0。

## 值与容器

在解压目录运行 `./gorac --backend=llvm run examples/words.gr`，输出 `中😀 7` 和 `empty 0`。第一个结果保存了单词的 UTF-8 字节范围，第二个结果保留了错误码和位置。

| 能力 | 语义 | 示例 |
| --- | --- | --- |
| 文本 | `len`、下标、切片和循环按 Unicode 码点。`byte_len` 和 `std/text.byte_slice` 按字节处理，切片两端必须是完整码点的边界。支持比较相等、拼接、大小写、分类、查找、替换、拆分、连接和去除首尾空白 | [fields.gr](../../examples/fields.gr) |
| 数组 | 支持嵌套、半开切片、`push`、`xs[] = v` 和 `xs[i] = v`。修改保持别名及迭代中的快照，容器嵌套最多 64 层 | [tree.gr](../../examples/tree.gr) |
| 字典 | `std/dict` 按首次插入顺序枚举键。缺键读取返回 `none`，用 `has` 区分已存入的 `none` | [dict.gr](../../examples/dict.gr) |
| 对象与记录 | 位置或具名构造、字段访问、类型标注、跨模块类型身份和 `std/data.kind` | [words.gr](../../examples/words.gr) |
| 结果 | 支持 `ok`、字符串错误、带签名的结构化错误、匹配、跨函数转发和提前返回 | [diagnostics.gr](../../examples/diagnostics.gr) |

下例中 `saved` 保留原内容。输出为 `[中 😀] [新 😀 值]`。

```gora
main() => {
    let~ xs = split("中😀", "")
    let saved = xs
    xs[0] = "新"
    xs[] = "值"
    print(saved, xs)
}
```

## 命令行工具

LLVM 可以运行全部 15 个命令行示例。程序用 `args()` 读取参数，`std/io` 写标准输出和错误流。`read_file`、`write_file` 和 `std/fs` 支持 UTF-8 文件、逐行处理、受限相对路径和目录遍历。文件写入先在同目录完成临时文件，再替换目标。

```sh
./gorac --backend=llvm run examples/positions.gr -- examples/text.gr
./gorac --backend=llvm run examples/frontend.gr -- --tokens examples/words.gr
./gorac --backend=llvm run examples/gorafmt/main.gr -- --check examples/words.gr
```

`std/data` 提供 JSON 编码、JSON 字符串字面量解码和可信 HTML 模板渲染。模板支持条件、单层列表、根字段及上下文转义。目录读取可排除源文件及其硬链接，资源按原始字节计费。详见[工具接口](../spec/01-language.md#工具程序的文件和数据接口v110)。

## 服务与站点

在解压目录执行以下命令。服务监听所有网络接口的 8080 端口，测试时请在可信网络中运行。

```sh
./gorac --backend=llvm build examples/site.gr -o site
./site
```

另开终端，检查页面、路径参数转义和静态资源的前五个字节。

```sh
curl -i http://127.0.0.1:8080/
curl -i http://127.0.0.1:8080/hello/%3Ci%3E%26
curl -i -H 'Range: bytes=0-4' http://127.0.0.1:8080/assets/site.css
```

最后一个请求返回 `206` 和 `:root`。模板、布局、组件和资源已嵌入程序，修改文件后需要重建。按 Ctrl+C 停止站点，再执行 `./gorac --backend=llvm run examples/channels.gr`。在另一终端执行 `curl http://127.0.0.1:8080/stream`，预期返回 `{"sum":6}`。完整请求见 [HTTP 示例](http.md)和[站点指南](site.md)。

- 服务处理 HTTP/1.0 和 HTTP/1.1 请求，每次响应后关闭连接。支持 GET、HEAD、POST、CORS 预检和分块上传。首部、分块元数据与尾部合计最多 64 KiB。首次访问 `req.json` 时读取请求体，最多 1 MiB。
- 每个请求最多启动 64 个任务。发送方等待接收方取值，关闭后通道循环结束。处理失败、客户端断开或响应就绪时取消等待中的任务。通道等待超过 5 秒返回 504。请求格式错误、超限和程序错误分别见[语言规范](../spec/01-language.md)。

## 当前限制

单个文本结果、文件和输出行上限为 16 MiB，容器按展开大小检查预算。服务最多同时处理 8 个连接。需要 HTTPS 时请在前端终止 TLS。兼容入口的 `dev` 仍使用 Go。

## 自举编译器

独立包内运行 `python3 -I bootstrap/bootstrap.py --evidence evidence`，从固定 IR 生成 Stage 0，重建到 L3 并复编。日常自编译可直接用 `./gorac build examples/gorac.gr -o L1`，把输出留在同一目录。

### 旧链对照

以下命令只在旧链包或已构建 Go 入口的仓库根目录执行。引导编译器 `gorac` 自动选择平台。第一代起由 Gora 编写的编译器输出下一代 LLVM IR。参数 `.` 指向包含 `internal/llvm/` 的根目录，须保留 `runtime.ll`、`values.ll` 和对应的平台文件。

```sh
set -e
./gorac --backend=llvm build examples/gorac.gr -o L1
target=""
if [ "$(uname)" = Darwin ]; then target=--target=darwin; fi
./L1 --backend=llvm $target emit examples/gorac.gr . > L2.ll
clang -O1 -Wno-override-module L2.ll -o L2
./L2 --backend=llvm $target emit examples/gorac.gr . > L3.ll
clang -O1 -Wno-override-module L3.ll -o L3
./L3 --backend=llvm $target emit examples/gorac.gr . > replay.ll
cmp L2.ll L3.ll
cmp L3.ll replay.ll
./L3 --backend=llvm $target emit examples/site.gr . > site.ll
clang -O1 -Wno-override-module site.ll -o site
```

Gora 版默认选择 Linux 的 `posix.ll`。macOS 使用 `--target=darwin`，Windows 使用 `--target=windows`，分别加载 `darwin.ll` 和 `windows.ll`。在 Windows 的 Visual Studio 开发环境中推荐用仓库脚本自动选择本机架构和栈大小。1.x 的 Gora 版只提供 `check` 和 `emit`，链接由 Clang 完成。

从仓库运行 `python3 scripts/llvm_bootstrap.py ./bin/gorac --out dist/llvm-local --extensive`，输出目录须不存在。脚本在隔离副本中重建，运行编译器时清空 PATH，保留各代 IR、二进制、差异与 `manifest.json`。后续行为对照使用 Go 验证器，另需 Go。详见[自举与恢复](../design/bootstrap.md)。
