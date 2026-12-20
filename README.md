# Gora

Gora 是一门以 Go 为转译目标的实验性语言，源文件使用 `.gr` 后缀。第一版编译器 `gorac` 用 Go 编写，生成的服务只依赖 Go 标准库。

**v0.1.0 开发中**　当前支持单文件命令行程序与 HTTP 服务。可使用变量、函数、条件分支、命名类型、结果匹配、数组、切片和请求内并发。

[语言规范](docs/spec/01-language.md) · [示例程序](examples/) · [变更记录](CHANGELOG.md) · [发布手册](docs/RELEASING.md)

## 快速开始

从源码构建需要 Go 1.22 或更高版本。在仓库根目录执行以下命令。若已解压二进制包，使用包内的 `./gorac` 或 `gorac.exe` 即可。检查、格式化和输出 Go 源码无需另装 Go，构建和运行需要 Go 工具链。

```sh
go build -o bin/gorac ./cmd/gorac
./bin/gorac version
./bin/gorac run examples/main.gr
```

[示例](examples/main.gr) 监听所有网络接口的 8080 端口。在另一个终端验证响应，完成后按 Ctrl+C 停止服务。

```sh
curl http://127.0.0.1:8080/ping
# {"status":"ok"}
```

查看生成代码、构建独立服务或切换源码诊断语言。

```sh
./bin/gorac emit examples/main.gr
./bin/gorac build examples/main.gr -o bin/server
./bin/gorac --lang=zh emit examples/main.gr
```

## 命令速查

| 命令 | 用途 |
| --- | --- |
| `gorac version` | 查看版本、提交、Go 工具链与目标平台 |
| `gorac fmt main.gr` | 将格式化结果输出到终端 |
| `gorac fmt -w main.gr` | 写回源文件 |
| `gorac fmt --check examples/*.gr` | 列出需要格式化的文件，有差异时退出码为 1 |
| `gorac check main.gr` | 检查语法和语义 |
| `gorac emit main.gr` | 输出独立 Go 源码 |
| `gorac build main.gr -o program` | 构建可执行文件 |
| `gorac run main.gr -- arg` | 运行程序并传递参数 |

## 示例

### 变量与计算

停止上面的服务后，可用相同端口运行[计算示例](examples/expressions.gr)。`check` 仅做静态检查，成功时没有输出。

```sh
./bin/gorac check examples/expressions.gr
./bin/gorac run examples/expressions.gr
```

在另一个终端请求 `curl http://127.0.0.1:8080/sum`，结果为 `{"result":30}`。此示例在编译时求值，路由不能修改文件级变量。

### 条件分支和函数

[完整示例](examples/functions.gr) 同时使用表达式函数、块函数和分支返回。

```gora
add(a, b) => a + b

app 8080 {
    GET "/sum" => {
        let n = add(10, 20)
        if n > 0 {
            ret 200 { result: n }
        }
        ret 400 { error: "expected a positive sum" }
    }
}
```

运行 `./bin/gorac run examples/functions.gr` 后，请求 `/score` 可得到分数 75 和等级 `pass`。请求 `/missing` 可验证自定义 404 响应。

### 结果匹配

[用户查询示例](examples/results.gr) 使用 `ok` 返回用户对象，使用 `err` 返回错误消息。停止其他占用 8080 端口的示例，运行 `./bin/gorac run examples/results.gr`，再在另一个终端分别请求两条静态路由。

```sh
curl -i http://127.0.0.1:8080/user/1  # 200，返回用户对象
curl -i http://127.0.0.1:8080/user/2  # 404，返回错误消息和访客名称
```

### 动态路由与 JSON 请求体

运行 `./bin/gorac run examples/requests.gr` 启动[请求示例](examples/requests.gr)。同一条 `GET "/user/:id" (req)` 会根据 `req.id` 选择响应。POST 可以同时读取路径参数和 JSON 字段。

```sh
curl -i http://127.0.0.1:8080/user/1
curl -i http://127.0.0.1:8080/user/2
curl -i -H 'Content-Type: application/json' -d '{"greeting":"你好"}' http://127.0.0.1:8080/hello/Gora
```

前两次请求分别返回 200 和 404。第三次返回 `{"message":"你好, Gora"}`。首次读取 `req.json` 时要求请求体为单个 JSON 对象，最大 1 MiB。

### 数组与通道

运行 `./bin/gorac run examples/channels.gr` 启动[并发示例](examples/channels.gr)。在另一个终端发送一组整数，路由使用 `go` 启动求和任务，再从通道接收结果。

```sh
curl -H 'Content-Type: application/json' -d '{"numbers":[2,3,5]}' http://127.0.0.1:8080/sum
# {"count":3,"sum":10}
curl http://127.0.0.1:8080/stream
# {"sum":6}
```

任务随请求结束。当前支持无缓冲通道，单个请求最多启动 64 个任务，通道等待期限为 5 秒。

### 类型、文本和命令行工具

[文本示例](examples/text.gr) 使用 `type Token { kind, val }`，通过 `none` 表示字段缺失。字符串按 Unicode 码点索引，`"你好😀"[1..]` 得到 `"好😀"`。数组和字符串均支持半开区间切片。

[复制示例](examples/copy.gr) 展示 `main()`、命令行参数、文件读写和错误处理。在仓库根目录运行以下命令，目标文件已存在时会被替换。

```sh
./bin/gorac run examples/copy.gr -- examples/text.gr bin/text-copy.gr
cmp examples/text.gr bin/text-copy.gr
```

文件操作支持不超过 16 MiB 的 UTF-8 文本。命令行工具可使用参数指定路径，HTTP 程序只接受字面量路径。

## 文档

[开发路线](ROADMAP.md) · [变更记录](CHANGELOG.md)


1. [语言规范与可执行语法](docs/spec/01-language.md)
2. [编译器架构、命令行与诊断](docs/spec/02-compiler.md)
3. [Go 转译规则与演进路线](docs/spec/03-go.md)

[修订说明](docs/README.md) 记录设计变更。[v0.1.0 原始草案](docs/archive/v0.1.0/) 保留历史内容，其中的完整示例需要尚未实现的语言特性。

## 开发

```sh
gofmt -w cmd internal
go vet ./...
go test ./...
```

需要完整发布前检查时，运行 `python3 scripts/check.py`。交叉构建开发包可使用 `python3 scripts/package.py`，详见[发布手册](docs/RELEASING.md)。

在支持 Go 竞态检测的环境中，运行 `GORA_RACE=1 go test -race ./...` 可同时检查编译器和生成服务的并发请求。

集成测试会在临时目录编译生成的 Go 代码，并通过 `httptest` 验证路由，无需占用固定端口。

## 社区与贡献

Gora 由 [goralang 社区](https://github.com/goralang) 维护。欢迎提交问题、示例、文档和代码。

提交拉取请求前，请阅读[贡献指南](CONTRIBUTING.md)和 [DCO 1.1](https://developercertificate.org/)。确认符合声明后，使用 `git commit -s` 为每个贡献提交添加签署记录。

## 许可证与版权

Copyright 2026 The Gora contributors

项目采用 [Apache License 2.0](LICENSE)。社区署名见 [NOTICE](NOTICE)。
