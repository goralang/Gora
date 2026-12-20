# Gora

Gora 是一门以 Go 为转译目标的实验性语言，源文件使用 `.gr` 后缀。第一版编译器 `gorac` 用 Go 编写，生成的服务只依赖 Go 标准库。

**当前进度**　已跑通单文件 HTTP 原型，支持一个 `app`、多条静态 `GET` 路由、变量、表达式和 JSON 对象响应。函数、动态路径、请求体和并发语法仍在设计中。

## 快速开始

在仓库根目录使用 Go 1.22 或更高版本执行以下命令。

```sh
go build -o bin/gorac ./cmd/gorac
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

### 变量与计算

停止上面的服务后，可用相同端口运行[计算示例](examples/expressions.gr)。`check` 仅做静态检查，成功时没有输出。

```sh
./bin/gorac check examples/expressions.gr
./bin/gorac run examples/expressions.gr
```

在另一个终端请求 `curl http://127.0.0.1:8080/sum`，结果为 `{"result":30}`。当前表达式在编译时求值，路由不能修改文件级变量。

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

集成测试会在临时目录编译生成的 Go 代码，并通过 `httptest` 验证路由，无需占用固定端口。

## 社区与贡献

Gora 由 [goralang 社区](https://github.com/goralang) 维护。欢迎提交问题、示例、文档和代码。

提交拉取请求前，请阅读[贡献指南](CONTRIBUTING.md)和 [DCO 1.1](https://developercertificate.org/)。确认符合声明后，使用 `git commit -s` 为每个贡献提交添加签署记录。

## 许可证与版权

Copyright 2026 The Gora contributors

项目采用 [Apache License 2.0](LICENSE)。社区署名见 [NOTICE](NOTICE)。
