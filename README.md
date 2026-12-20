# Gora

Gora 是一门面向 HTTP 服务和命令行工具的实验性语言。编译器 `gorac` 将单个 `.gr` 文件转译成只依赖 Go 标准库的 Go 程序。

[下载 v0.2.0](https://github.com/goralang/Gora/releases/tag/v0.2.0) · [示例指南](docs/EXAMPLES.md) · [文档索引](docs/README.md) · [变更记录](CHANGELOG.md) · [开发路线](ROADMAP.md)

## 运行第一个服务

[examples/main.gr](examples/main.gr) 定义了一条返回 JSON 的路由。

```gora
app 8080 {
    GET "/ping" => {
        ret 200 { status: "ok" }
    }
}
```

`check`、`fmt` 和 `emit` 可以独立使用。`run` 和 `build` 需要在 PATH 中找到 Go 1.22 或更高版本。

**使用发布包**　按系统和架构下载并解压，进入包含 `gorac` 和 `examples` 的目录。Windows PowerShell 下将 `./gorac` 换成 `.\gorac.exe`。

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

## 试用 HTML、静态资源和跨域访问

v0.2.0 支持在同一个服务中提供 HTML、静态资源和 JSON。停止上面的示例后，在发布包目录运行 `./gorac run examples/site.gr`，或在源码仓库根目录运行 `go run ./cmd/gorac run examples/site.gr`。用浏览器打开[站点首页](http://127.0.0.1:8080/)。

```gora
GET "/hello/:name" (req) => {
    ret 200 html "<h1>你好，{{.name}}</h1>", { name: req.name }
}
```

页面结构来自源码字面量，动态值按所在上下文转义。在 `app` 中声明 `static "/assets" => "assets"`，编译器会把源码旁的资源目录打进程序。修改 CSS 后需要重新构建。完整程序见 [site.gr](examples/site.gr)，验证方法见[示例指南](docs/EXAMPLES.md)。

CORS 默认关闭。[站点示例](examples/site.gr) 在 `app` 中声明 `cors "http://localhost:5173"`，允许这个来源的前端读取服务响应。可按[示例指南](docs/EXAMPLES.md)验证 JSON POST 预检和拒绝结果。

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

## v0.3.0 开发方向

下一版计划引入**命名视图**，让首页和动态问候页复用同一份 HTML。路由传入数据，服务端沿用现有转义规则生成页面。`view` 仍是[设计草案](docs/design/views.md)，当前发布版请使用上面的 `ret 200 html`。

## 继续学习与开发

- [运行示例](docs/EXAMPLES.md)，从函数和结果匹配到 JSON 请求、通道和文件复制。
- [查阅语言规范](docs/spec/01-language.md)，了解当前语法、作用域和运行时限制。
- [查看开发路线](ROADMAP.md)，了解首个开发任务、实现顺序和发布验收条件。

## 社区与贡献

Gora 由 [goralang 社区](https://github.com/goralang) 维护。欢迎提交问题、示例、文档和代码。

提交拉取请求前，请阅读[贡献指南](CONTRIBUTING.md)和 [DCO 1.1](https://developercertificate.org/)。确认符合声明后，使用 `git commit -s` 为每个贡献提交添加签署记录。

## 许可证与版权

Copyright 2026 The Gora contributors

项目采用 [Apache License 2.0](LICENSE)。社区署名见 [NOTICE](NOTICE)。
