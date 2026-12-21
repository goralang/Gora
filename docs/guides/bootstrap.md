# 用 Gora 编译 Gora

1.x 的[自举编译器](../../examples/gorac.gr)能检查自己的源码并生成下一代的 Go、C++17 源码或 LLVM IR。默认命令、发布和回退保留 Go 实现。请使用同一提交的引导编译器、示例和运行时。

以下命令使用 Go 后端，每代都需要 Go 1.22+。使用 C++17 工具链请看[三代原生自举](native.md#用原生编译器连续重建)。

v1.7.0 支持[三代 LLVM 自举](llvm.md#自举编译器)，第一代生成后仅需同版 Gora 源码、LLVM 运行时、Clang 和系统工具。v2.0.0 将由 LLVM 独立重建，旧路径及 Go 回退流程同时退役。未来的引导和恢复要求见[自举设计](../design/bootstrap.md)。

## 手动编译一次

在 1.x 同版归档解压目录中执行。源码仓库用户先运行 `go build -o bin/gorac ./cmd/gorac`，将第一行的 `./gorac` 换成 `./bin/gorac`。请使用空闲的输出文件名，shell 重定向会清空已有文件。

```sh
./gorac build examples/gorac.gr -o gorac-gr
./gorac-gr check examples/words.gr
./gorac-gr emit examples/words.gr . > words.go
go run words.go
```

程序输出两行，分别为 `中😀 7` 和 `empty 0`。将入口换成编译器自身，就能构建第二代。

```sh
./gorac-gr emit examples/gorac.gr . > stage2.go
go build -o stage2 stage2.go
./stage2 check examples/gorac.gr
```

- `check FILE.gr` 检查入口及依赖，成功时两路输出为空。`emit FILE.gr ROOT` 将单个 Go 源文件写到标准输出。`ROOT` 是包含 `internal/` 的可信源码或解压目录，与入口目录相互独立。
- 两个命令都不调用外部编译器。用 `./gorac-gr --lang=zh check main.gr` 切换到中文，默认英文。源码错误退出 1，标准错误报告首错。`[E011] main.gr:1:16 [15]` 表示第 1 行第 16 列，文件内字节偏移为 15。参数错误退出 2。
- 只对可信源码和运行时使用这套实验工具。导入路径按入口目录归一化，随后逐级核对大小写并拒绝符号链接。请在构建期间保持源码目录不变。运行时源码直接进入生成文件。

## 自动复测

以下命令在源码仓库根目录运行，另需 Python 3.9+。指定的输出目录必须尚不存在。

```sh
python3 scripts/bootstrap.py --out dist/stages
python3 scripts/check.py --race
```

[自举脚本](https://github.com/goralang/Gora/blob/main/scripts/bootstrap.py)从当前检出构建 Stage 0。可用 `--stage0 PATH` 指向已校验的同版 Go 版编译器。依次检查 `2/G2.go`、`3/G3.go` 和 Stage 3 生成的 `replay.go` 逐字节相等。每代都验证 CLI、HTTP 和双语诊断。第二条命令运行含竞态检测的全量回归，需本机支持 Go 竞态检测。

## 干净重建与回退

```sh
python3 scripts/rebuild.py --out dist/bootstrap
```

1. [演练脚本](https://github.com/goralang/Gora/blob/main/scripts/rebuild.py)从干净检出复制构建输入，记录提交、文件摘要和构建参数。关闭 Go 模块下载、工作区及自动工具链下载，使用独立空缓存，运行各代编译器时清空 PATH。本地试改可加 `--working-tree`，清单会标记未提交的输入。
2. 首轮完成三代重建、复编和扩展边界检查。脚本只改动 G3 的测试副本，要求同一个比较函数拒绝它。预期差异见 `fault.diff`。
3. 第二轮从同一份源码、全新的目录和空缓存重建 Go 版。先验证核心兼容、站点检查和命令行构建，再重新自举，比较两轮的工具链信息与各代源码。
4. 查看 `manifest.json`、`primary/` 和 `recovery/` 中的日志与生成物。只有全部通过才写入 `passed`。真实差异会终止验证。保留现场，暂停切换和发布，使用上一稳定版或从保留源码执行 `go build -o bin/gorac ./cmd/gorac` 恢复。修复后在新目录重新验收。

## 编译站点

在示例目录的上一级执行。启动后可访问 `/articles/layouts` 或 `/assets/site.css`。服务器默认监听所有网络接口，按 Ctrl+C 停止。

```sh
./gorac-gr emit examples/site.gr . > site.go
go build -o site site.go
./site
```

静态路由在编译期求值，生成文件中直接保存状态码、内容类型和响应正文。带请求参数或使用通道的路由保留处理逻辑。服务代码中含打印或文件操作时，所有路由延迟到请求时执行。`check` 和 `emit` 都不会启动服务或执行应用的文件写入。

## 当前边界

自举范围是语义分析、转译和连续重建。格式化、构建、运行和开发模式继续使用默认编译器。Go 后端验收覆盖全部 23 个示例，包括通道、视图、静态目录和 CORS。

外部模板动作按原文件报告位置，并附带声明位置。多重错误的优先级、HTML 上下文转义错误和极端资源组合仍可能与 Go 版不同。Gora 版自身也受普通命令行程序的迭代和容器预算限制。遇到差异请保留最小输入、版本及两份诊断。
