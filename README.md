# Gora

Gora 是一门用于编写命令行工具和 HTTP 服务的语言。一个 `.gr` 文件就能启动服务，也可以把模块、模板和静态资源构建成独立程序。

[下载稳定版](https://github.com/goralang/Gora/releases/latest) · [文档](docs/README.md) · [示例](docs/EXAMPLES.md) · [开发计划](ROADMAP.md) · [变更记录](CHANGELOG.md)

**v2.0.0 将只提供用 Gora 编写、以 LLVM 为唯一后端的 `gorac`。** 届时退役 Go 版编译器、Go 与 C++17 后端，结束所有旧版维护。旧 GitHub Release 和附件将清空，Git 标签全部保留。已有项目请看[迁移指南](docs/MIGRATING.md)。

| 使用场景 | 选择 |
| --- | --- |
| 使用已发布版本 | [v1.3.0 源码与文档](https://github.com/goralang/Gora/tree/v1.3.0) · 默认 Go，C++17 可构建命令行工具 |
| 试用 LLVM | v1.9.0 [独立工具链](docs/guides/llvm.md)包含 Gora 版驱动、23 个示例和离线恢复材料。运行 `python3 scripts/standalone.py` 构建本机包，无需 Go 或 C++17 |
| 开发完整应用 | 当前源码可选 LLVM、Go 或 C++17。`dev` 仍需要 Go |

## 快速开始

1. 下载对应平台的归档，按 [SHA256SUMS](https://github.com/goralang/Gora/releases/latest/download/SHA256SUMS) 校验后解压。Linux、macOS（`darwin`）、Windows 各有 `amd64` 和 `arm64` 版本。
2. 在解压目录执行下面的命令。Windows PowerShell 使用 `.\gorac.exe`。`version` 和 `check` 可独立运行，当前稳定版的 `run` 默认需要 Go 1.22+。

```sh
./gorac version
./gorac check examples/modules.gr
./gorac run examples/modules.gr
```

[示例](examples/modules.gr)从本地模块导入 `twice`，程序输出 `42`。

## 从源码构建

在仓库根目录使用 Go 1.22+ 构建当前引导编译器。最后一条命令需要 Clang 和系统链接器。

```sh
go build -o bin/gorac ./cmd/gorac
./bin/gorac ir examples/modules.gr
./bin/gorac --backend=llvm run examples/modules.gr
```

`ir` 输出 [Gora IR](docs/design/ir.md) 的 JSON。最后一条命令将同一个程序编译为机器码并运行，输出 `42`。继续运行 `./bin/gorac --backend=llvm run examples/words.gr`，可验证跨模块记录、Unicode 码点和结构化错误，输出 `中😀 7` 和 `empty 0`。

## 启动本地服务

[examples/main.gr](examples/main.gr) 定义了一个返回 JSON 的路由。

```gora
app 8080 {
    GET "/ping" => {
        ret 200 { status: "ok" }
    }
}
```

在解压目录运行 `./gorac dev examples/main.gr`，源码用户将命令中的 `./gorac` 换成 `./bin/gorac`。打开 [127.0.0.1:8080/ping](http://127.0.0.1:8080/ping)，应看到 `{"status":"ok"}`。修改并保存后自动重建，按 Ctrl+C 停止。`dev` 只监听本机，`run` 默认监听所有网络接口。

## 参与项目

[贡献与 DCO](CONTRIBUTING.md) · [获取帮助](SUPPORT.md) · [报告漏洞](SECURITY.md) · [行为准则](CODE_OF_CONDUCT.md)

Gora 由 [goralang 社区](https://github.com/goralang) 维护，采用 [Apache License 2.0](LICENSE)。版权与署名见 [NOTICE](NOTICE)。
