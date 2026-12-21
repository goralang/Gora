# Gora

Gora 用于编写 HTTP 服务和命令行工具。编译器 `gorac` 默认将一个 `.gr` 入口及其本地模块转译成只依赖 Go 标准库的程序。

[下载稳定版](https://github.com/goralang/Gora/releases/latest) · [1.x 兼容范围](docs/spec/04-compatibility.md) · [文档](docs/README.md) · [变更记录](CHANGELOG.md) · [路线图](ROADMAP.md)

## 快速开始

1. 下载系统对应的归档。Linux、macOS（`darwin`）和 Windows 均提供 `amd64` 与 `arm64`。对照 [SHA256SUMS](https://github.com/goralang/Gora/releases/latest/download/SHA256SUMS) 校验后解压。
2. 进入包含 `gorac` 和 `examples` 的目录。Windows PowerShell 下用 `.\gorac.exe` 替换 `./gorac`。
3. 检查并启动[示例服务](examples/main.gr)。`check`、`fmt`、`emit` 可独立运行。启动服务或用默认后端构建应用需要 PATH 中有 Go 1.22+。

```gora
app 8080 {
    GET "/ping" => {
        ret 200 { status: "ok" }
    }
}
```

```sh
./gorac version
./gorac check examples/main.gr
./gorac dev examples/main.gr
```

打开 [127.0.0.1:8080/ping](http://127.0.0.1:8080/ping)，应看到 `{"status":"ok"}`。保存源码后 `dev` 会自动重启服务。按 Ctrl+C 停止。`dev` 只监听本机，`run` 启动的服务默认监听所有网络接口。

## 用 C++17 运行命令行示例

[v1.3.0](https://github.com/goralang/Gora/releases/tag/v1.3.0) 提供实验性[原生后端](docs/guides/native.md)。已有系统 C++17 工具链时，在解压目录执行以下命令，无需安装 Go。v1.3.0 的 HTTP 服务使用 Go 后端。

```sh
./gorac --backend=native run examples/words.gr
```

## 从源码构建

在仓库根目录使用 Go 1.22+ 构建编译器。两种后端运行该示例都会输出 `中😀 7` 和 `empty 0`。

```sh
go build -o bin/gorac ./cmd/gorac
./bin/gorac run examples/words.gr
```

v1.5.0 开发版可用 `./bin/gorac ir examples/modules.gr` 查看[目标无关的 Gora IR](docs/design/ir.md)。安装 Clang 后，执行 `./bin/gorac --backend=llvm run examples/modules.gr` 可试用 [LLVM 后端原型](docs/guides/llvm.md)，预期输出 `42`。

用 `./bin/gorac --backend=native run examples/requests.gr` 启动[原生 HTTP 示例](docs/guides/native.md#原生-http-服务)。服务默认监听所有网络接口。也可将入口换成 `examples/channels.gr` 或 `examples/site.gr`，体验请求内任务与自带资源的站点。

## 继续使用

| 目标 | 入口 |
| --- | --- |
| 写程序 | [命令行](docs/guides/cli.md) · [模块与容器](docs/guides/modules.md) · [HTTP](docs/guides/http.md) · [站点](docs/guides/site.md) |
| 查用法 | [语言规范](docs/spec/01-language.md) · [命令和错误码](docs/spec/02-compiler.md) · [全部示例](docs/EXAMPLES.md) |
| 试验自举 | [用 Gora 编译 Gora](docs/guides/bootstrap.md) · [重建验收](docs/design/bootstrap.md) |
| 参与项目 | [贡献指南](CONTRIBUTING.md) · [获取帮助](SUPPORT.md) · [行为准则](CODE_OF_CONDUCT.md) · [报告漏洞](SECURITY.md) |

Gora 由 [goralang 社区](https://github.com/goralang) 维护，采用 [Apache License 2.0](LICENSE)。版权与署名见 [NOTICE](NOTICE)。
