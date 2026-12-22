# Gora

Gora 是一门用于命令行工具和 HTTP 服务的编译型语言。用 `.gr` 文件编写程序，显式处理错误，通过路由、通道和模板构建服务。编译器由 [Gora 自身](examples/gorac.gr)编写，通过 LLVM 和系统链接器生成本机程序。

[语言介绍](docs/LANGUAGE.md) · [语法教程](docs/SYNTAX.md) · [示例](docs/EXAMPLES.md) · [文档](docs/README.md) · [变更记录](CHANGELOG.md)

第一次使用可以跟着[名单统计示例](docs/LANGUAGE.md#提取名单规则)写一个命令行工具，再把同一个模块接入 HTTP 服务。准备在项目中采用 Gora 时，可先查阅[能力评估与使用边界](docs/MATURITY.md)。

```gora
main() => {
    let names = split("Ada,Lin,梅", ",")
    loop name in names {
        print("Hello,", name)
    }
}
```

## 用参数控制命令行程序

保存为 `count.gr`。运行 `./gorac run count.gr -- 3` 得到 `3`，换成 `abc` 会打印 `invalid integer` 并退出 1。缺少参数时退出 2。

```gora
import num "std/num"

main() => {
    let inputs = args()
    if len(inputs) != 1 || inputs[0] == "" {
        print("usage: count NUMBER")
        exit(2)
    }
    num.parse_int(inputs[0]) ? {
        ok(n) => { print(n) }
        err(reason) => { print(reason) exit(1) }
    }
}
```

从 2.1.0 起，`||` 左侧为真就跳过右侧，空数组不会读取 `inputs[0]`。需要把错误交给调用者时，在返回 `result[int, string]` 的函数里写 `let n = num.parse_int(raw)?`。参见[完整配置工具](examples/config.gr)。

## 用路由返回 HTML

保存为 `web.gr`，执行 `./gorac dev web.gr`，打开 [Ada 的页面](http://127.0.0.1:8080/hello/Ada)。将路径末尾改成自己的名字，再看模板如何插入文本。按 Ctrl+C 停止。

```gora
app 8080 {
    GET "/hello/:name" (req) => {
        ret 200 html "<h1>Hello, {{.name}}!</h1>", { name: req.name }
    }
}
```

继续查阅[内置与标准库 API](docs/spec/03-api.md)、[语法速查](docs/spec/01-language.md#语法速查)、[命令与退出码](docs/spec/02-compiler.md)和[编辑器配置](docs/guides/lsp.md)。

## 下载稳定版

[Gora v2.1.1](https://github.com/goralang/Gora/releases/tag/v2.1.1) 修订文档与离线 SDK，新增可选的实验性 [`gorac lsp`](docs/guides/lsp.md)。此正式包的语言服务和离线自举需要 Python 3.10+，普通编译和运行不需要。

**v2.2.0 候选版尚未正式发布。** 用 `gorac init demo` 创建项目，进入目录执行 `gorac test --cover`。可用 `gorac work init api client` 管理[多个项目](docs/guides/projects.md#多项目工作区)，用 `gorac work link api client` 引用本地成员。`gorac work resolve --remote --dry-run` 预览兼容的 Git 版本组合，`gorac work test --cover-all` 汇总行和分支覆盖率。详见[项目、依赖与测试](docs/guides/projects.md)。Gora 已用自身实现语言服务，支持增量编辑。新 SDK 的语言服务和[离线重建](docs/guides/llvm.md#自举编译器)均无需 Python。从源码构建也无需 Python，维护者的回归、基准和打包脚本独立放在 `scripts/`。

从 2.0 升级请先看[升级与回退清单](docs/spec/04-compatibility.md#从-20-升级)。

| 系统 | amd64 | arm64 |
| --- | --- | --- |
| Linux | [tar.gz](https://github.com/goralang/Gora/releases/download/v2.1.1/gorac_v2.1.1_linux_amd64.tar.gz) · [deb](https://github.com/goralang/Gora/releases/download/v2.1.1/gorac_v2.1.1_linux_amd64.deb) · [rpm](https://github.com/goralang/Gora/releases/download/v2.1.1/gorac_v2.1.1_linux_amd64.rpm) | [tar.gz](https://github.com/goralang/Gora/releases/download/v2.1.1/gorac_v2.1.1_linux_arm64.tar.gz) · [deb](https://github.com/goralang/Gora/releases/download/v2.1.1/gorac_v2.1.1_linux_arm64.deb) · [rpm](https://github.com/goralang/Gora/releases/download/v2.1.1/gorac_v2.1.1_linux_arm64.rpm) |
| macOS | [tar.gz](https://github.com/goralang/Gora/releases/download/v2.1.1/gorac_v2.1.1_darwin_amd64.tar.gz) · [pkg](https://github.com/goralang/Gora/releases/download/v2.1.1/gorac_v2.1.1_darwin_amd64.pkg) | [tar.gz](https://github.com/goralang/Gora/releases/download/v2.1.1/gorac_v2.1.1_darwin_arm64.tar.gz) · [pkg](https://github.com/goralang/Gora/releases/download/v2.1.1/gorac_v2.1.1_darwin_arm64.pkg) |
| Windows | [zip](https://github.com/goralang/Gora/releases/download/v2.1.1/gorac_v2.1.1_windows_amd64.zip) · [exe](https://github.com/goralang/Gora/releases/download/v2.1.1/gorac_v2.1.1_windows_amd64.exe) | [zip](https://github.com/goralang/Gora/releases/download/v2.1.1/gorac_v2.1.1_windows_arm64.zip) · [exe](https://github.com/goralang/Gora/releases/download/v2.1.1/gorac_v2.1.1_windows_arm64.exe) |

按系统和架构选择一个文件，核对 [SHA256SUMS](https://github.com/goralang/Gora/releases/download/v2.1.1/SHA256SUMS)。便携包请完整解压到空目录并保留 `internal/llvm`。系统安装包未做系统代码签名或 macOS 公证。编译应用需要 Clang、系统链接器和开发文件，详见[安装与离线恢复](docs/guides/llvm.md)。

## 快速开始

将页首的问候示例保存为 `hello.gr`，在解压目录运行以下命令。Windows 在 Developer PowerShell 中用 `.\gorac.exe` 和 `-o hello.exe`。

```sh
./gorac version
./gorac check hello.gr
./gorac run hello.gr
./gorac build hello.gr -o hello
```

程序依次向 Ada、Lin 和梅问好。想试试网页服务，运行 `./gorac dev examples/site.gr`，打开[本地站点](http://127.0.0.1:8080/)，按 Ctrl+C 停止。

## 从源码构建

用 Git 检出仓库，准备 Clang 和上述平台链接环境。以下命令使用仓库内的固定种子，不下载依赖，也不需要预装 Gora 或 Python。源码构建带提交标识。复现 [v2.1.1](https://github.com/goralang/Gora/tree/v2.1.1) 时请使用该标签附带的旧说明。

Linux 和 macOS 还需 gzip 及系统校验工具。在仓库根目录执行

```sh
sh toolchain/build.sh
./dist/sdk/gorac version
./dist/sdk/gorac run examples/modules.gr
```

Windows 在对应架构的 Developer PowerShell 执行 `.\toolchain\build.ps1` 和 `.\dist\sdk\gorac.exe version`。两种入口都调用 [Gora 重建驱动](toolchain/rebuild.gr)，成功后可在 `dist/build-evidence/` 核对各代 IR 与哈希。运行模块示例应输出 `42`。

## 项目维护

GitHub 的 [Linguist 语言表](https://github.com/github-linguist/linguist/blob/main/lib/linguist/languages.yml)尚未收录 Gora，侧栏不统计 `.gr`。在仓库中运行 `python3 scripts/check_repo.py` 可查看 Gora 源文件数和字节数。

[开发计划](ROADMAP.md) · [编译器设计](docs/design/README.md) · [测试](docs/TESTING.md) · [参与贡献](CONTRIBUTING.md) · [支持范围](SUPPORT.md) · [安全报告](SECURITY.md)

采用 [Apache License 2.0](LICENSE)，版权声明见 [NOTICE](NOTICE)。
