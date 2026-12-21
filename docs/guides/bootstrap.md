# 用 Gora 编译 Gora

[v1.1.0](https://github.com/goralang/Gora/releases/tag/v1.1.0) 包含[实验性编译器](../../examples/gorac.gr)。它能检查并转译自己的源码。默认的 `gorac` 和发布构建仍使用 Go 实现。当前源码使用 v1.1.0 新增的 `std/data` 和 `std/fs` 接口。请使用同一提交的 Go 版引导，v1.0.0 及更早的二进制缺少这些接口。

## 手动编译一次

在 v1.1.0 正式包的解压目录中执行。源码仓库用户先运行 `go build -o bin/gorac ./cmd/gorac`，将第一行的 `./gorac` 换成 `./bin/gorac`。请使用空闲的输出文件名，shell 重定向会清空已有文件。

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
- 两个命令都不调用外部编译器。源码错误退出 1，标准错误中包含首个诊断。例子 `[E011] main.gr:1:16 [15] missing` 的方括号数字是从 0 开始的字节偏移。参数错误退出 2。
- 只对可信源码和运行时使用这套实验工具。导入路径按入口目录归一化，随后逐级核对大小写并拒绝符号链接。请在构建期间保持源码目录不变。运行时源码直接进入生成文件。

## 自动复测

仓库根目录需要 Go 1.22+ 和 Python 3.9+。默认从当前检出构建 Stage 0。第二条命令改用已校验的 v1.1.0 正式包中的可执行文件，并保留各代产物。请按平台替换解压路径，并指定尚不存在的输出目录。

```sh
python3 scripts/bootstrap.py
python3 scripts/bootstrap.py --stage0 ../gorac_v1.1.0_linux_amd64/gorac --out ../gora-rebuild
```

[脚本](https://github.com/goralang/Gora/blob/main/scripts/bootstrap.py)在独立目录中构建三代，检查 `2/G2.go` 与 `3/G3.go` 逐字节一致，随后测试每一代的输出和诊断。重建时关闭模块下载，运行编译器时清空 PATH。故障定位和后续验收见[自举方案](../design/bootstrap.md)。

## 编译站点

在示例目录的上一级执行。启动后可访问 `/articles/layouts` 或 `/assets/site.css`。服务器默认监听所有网络接口，按 Ctrl+C 停止。

```sh
./gorac-gr emit examples/site.gr . > site.go
go build -o site site.go
./site
```

静态路由在编译期求值，生成文件中直接保存状态码、内容类型和响应正文。带请求参数或使用通道的路由保留处理逻辑。服务代码中含打印或文件操作时，所有路由延迟到请求时执行。`check` 和 `emit` 都不会启动服务或执行应用的文件写入。

## 当前边界

验收覆盖全部示例，包括通道、视图、静态目录和 CORS。实验命令只提供 `check` 和 `emit`。格式化、构建、开发模式和双语报错仍使用默认编译器。生成程序仍需 Go 工具链构建。

示例对照不涵盖任意程序的所有错误优先级、外部模板的精确错误位置或极限资源消耗。实验编译器作为普通 Gora 程序运行，极深语法树和大规模展开还受宿主程序自身的运行时限制。出现差异请保留最小输入、编译器版本与两份诊断。
