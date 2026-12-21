# Gora

Gora 是一门面向 HTTP 服务和命令行工具的实验性语言。当前版本的编译器 `gorac` 从一个 `.gr` 入口生成只依赖 Go 标准库的 Go 程序。

**Gora 的最终目标是彻底摆脱对 Go 的依赖。** 按照[开发路线](ROADMAP.md)，我们会先用 Gora 编写能编译自身的 `gorac`，再替换 Go 后端、标准库和运行时，最终让编译器和应用都能在没有 Go 的环境中构建和运行。

[下载 v1.0.0](https://github.com/goralang/Gora/releases/tag/v1.0.0) · [1.x 核心兼容规则](docs/spec/04-compatibility.md) · [示例指南](docs/EXAMPLES.md) · [文档索引](docs/README.md) · [变更记录](CHANGELOG.md) · [开发路线](ROADMAP.md)

## 运行第一个服务

[examples/main.gr](examples/main.gr) 定义了一条返回 JSON 的路由。

```gora
app 8080 {
    GET "/ping" => {
        ret 200 { status: "ok" }
    }
}
```

`check`、`fmt` 和 `emit` 可以独立使用。`run`、`build` 和 `dev` 需要在 PATH 中找到 Go 1.22 或更高版本。

**使用发布包**　按系统和架构下载归档，对照 [SHA256SUMS](https://github.com/goralang/Gora/releases/download/v1.0.0/SHA256SUMS) 校验。解压后进入包含 `gorac` 和 `examples` 的目录。Windows PowerShell 下将 `./gorac` 换成 `.\gorac.exe`。

```sh
./gorac version
./gorac check examples/main.gr
./gorac run examples/main.gr
```

**从源码构建**　在仓库根目录执行以下命令。源码构建的版本号带 `-dev` 后缀。

```sh
go build -o bin/gorac ./cmd/gorac
./bin/gorac version
./bin/gorac run examples/main.gr
```

服务监听所有网络接口的 8080 端口。在另一个终端验证响应，完成后按 Ctrl+C 停止服务。

```sh
curl http://127.0.0.1:8080/ping
# {"status":"ok"}
```

## 试用站点与命名视图

停止上面的服务后，在 v1.0.0 发布包的解压目录运行 `./gorac run examples/site.gr`，或在源码仓库根目录运行 `go run ./cmd/gorac run examples/site.gr`。打开[首页](http://127.0.0.1:8080/)与[问候页](http://127.0.0.1:8080/hello/Gora)。两个路由通过 `view` 共用同一份页面结构。

[站点源码](examples/site.gr) 使用 `view greeting layout base => file "views/greeting.html"`。首页、[文章列表](http://127.0.0.1:8080/articles)和详情页共享[布局](examples/views/layouts/base.html)。修改[导航组件](examples/views/components/nav.html)后重新构建即可更新所有页面。[文章详情](examples/views/article.html) 使用 `{{if .showTags}}` 和 `{{range .tags}}` 渲染标签，也可通过 `POST /preview` 预览。如果只需要一行 HTML，仍可直接使用字符串声明视图。

```gora
view greeting => "<h1>你好，{{.name}}</h1>"

app 8080 {
    GET "/" => {
        ret 200 view greeting, { name: "Gora" }
    }

    GET "/hello/:name" (req) => {
        ret 200 view greeting, { name: req.name }
    }
}
```

首页在编译时生成，问候页按请求填入名字并转义。[完整站点](examples/site.gr) 还提供静态资源、JSON API 和可选的 CORS。验证步骤见[示例指南](docs/EXAMPLES.md)。

## 保存文件后自动重启

先停止占用 8080 端口的示例。在发布包解压目录运行以下命令。若已从源码构建，在仓库根目录将 `./gorac` 换成 `./bin/gorac`。

```sh
./gorac dev examples/site.gr
```

打开[本地站点](http://127.0.0.1:8080/)，修改并保存[导航组件](examples/views/components/nav.html)。终端再次显示 `serving` 后刷新页面。`dev` 只监听本机，跟踪入口、直接和间接导入的库文件、外部模板和静态资源。构建失败时上一版服务继续运行，修正并保存即可重试。按 Ctrl+C 停止。更多用法见[编译器手册](docs/spec/02-compiler.md)。

## 命令速查

以下假定 `gorac` 已加入 PATH。完整参数、中文诊断和退出码见[编译器手册](docs/spec/02-compiler.md)。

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
| `gorac dev examples/site.gr` | 本地监听 HTTP 项目并自动重启 |

## 继续学习与开发

- [运行示例](docs/EXAMPLES.md)，从函数和结果匹配到 JSON 请求、通道和文件复制。
- [查阅语言规范](docs/spec/01-language.md)，了解当前语法、作用域和运行时限制。
- 在发布包解压目录运行 `./gorac run examples/fields.gr`，试用 v0.5.0 的[字段标注](examples/fields.gr)。
- 运行 `./gorac run examples/diagnostics.gr`，查看[成功值和结构化错误](examples/diagnostics.gr)如何共享源码范围。
- 用[源码定位示例](examples/positions.gr)读取短文本，比较 UTF-8 字节偏移和码点列号。v0.6.0 还提供使用 `std/text` 的[多文件版本](examples/positions/main.gr)。输入和输出见[示例指南](docs/EXAMPLES.md)。
- 在发布包解压目录运行 `./gorac run examples/modules.gr`，试用 v0.6.0 的[本地模块](docs/design/modules.md)。程序输出 `42`。再运行 `./gorac run examples/words.gr`，查看[跨模块的成功值和错误值](examples/words.gr)。
- 在发布包解压目录运行 `./gorac run examples/dict.gr`，试用 v0.7.0 的[有序字典](examples/dict.gr)。
- 运行 `./gorac run examples/tree.gr`，查看[声明树](examples/tree.gr)如何用记录数组存储节点、用嵌套数组保存子节点编号。
- 运行 `./gorac run examples/symbols/main.gr -- examples/positions/model.gr index.txt`，用 v0.7.0 的[类型索引工具](examples/symbols/main.gr)试用 `std/fs`。成功后会替换当前目录的 `index.txt`。
- 在发布包解压目录运行 `./gorac run examples/source.gr -- --spans examples/main.gr`，用 v0.8.0 的[源码扫描工具](examples/source.gr)查看每个码点的字节范围和行列。
- 运行 `./gorac run examples/gorafmt/tokens.gr -- examples/main.gr`，用 [Gora 版词法器](examples/gorafmt/lexer.gr)查看词法单元、空白、注释和位置。[示例指南](docs/EXAMPLES.md)介绍了如何逐字节还原输入。
- 用 `./gorac build examples/gorafmt/main.gr -o gorafmt` 构建 [Gora 版格式化器](examples/gorafmt/main.gr)。运行 `./gorafmt --check examples/gorafmt/main.gr` 检查它自己的入口。发布包附带源码，支持[离线构建后独立运行](docs/EXAMPLES.md)。
- 在发布包解压目录运行 `./gorac build examples/frontend.gr -o frontend`，构建包内的[实验性前端](examples/frontend.gr)。运行 `./frontend --tokens examples/main.gr` 查看编译器词法单元的原文和字节偏移。
- 用 `./frontend --ast examples/frontend.gr` 查看前端自身的语法树。分析库文件时加 `--library`，例如 `--ast --library examples/frontend/parser.gr`。查看 HTTP 服务时用 `--ast examples/site.gr`，无需启动服务器。
- 查看 [v0.8.0 格式化器的验收记录](docs/design/gorafmt.md)、[v0.9.0 前端对照与性能记录](docs/design/frontend.md)和[自举与移除 Go 依赖方案](docs/design/bootstrap.md)。

## 社区与贡献

Gora 由 [goralang 社区](https://github.com/goralang) 维护。欢迎提交问题、示例、文档和代码。

提交拉取请求前，请阅读[贡献指南](CONTRIBUTING.md)和 [DCO 1.1](https://developercertificate.org/)。确认符合声明后，使用 `git commit -s` 为每个贡献提交添加签署记录。

## 许可证与版权

Copyright 2026 The Gora contributors

项目采用 [Apache License 2.0](LICENSE)。社区署名见 [NOTICE](NOTICE)。
