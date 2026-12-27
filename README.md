# Gora

Gora 是一门用于命令行工具和 HTTP 服务的编译型语言。用 `.gr` 文件编写程序，显式处理错误，通过路由、通道和模板构建服务。编译器由 [Gora 自身](examples/gorac.gr)编写，通过 LLVM 和系统链接器生成本机程序。

[下载稳定版](#下载稳定版) · [VS Code 插件](docs/guides/lsp.md#连接-vs-code) · [设置环境变量](docs/guides/llvm.md#设置环境变量) · [语言介绍](docs/LANGUAGE.md) · [语法教程](docs/SYNTAX.md) · [示例](docs/EXAMPLES.md) · [文档](docs/README.md) · [变更记录](CHANGELOG.md)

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

## 试用 2.10 开发版

想按数量排列货号，又要保留货号与数量的对应关系，可以用 `sort.indices_desc(totals)` 取得[稳定排序后的原下标](docs/spec/03-api.md#稳定排序)。[入库排名](docs/EXAMPLES.md#入库排名)会把并列第二的两种货物都列入前两名。

从源码构建后试跑两份输入。第一份返回 C 和泵😀。第二份有一个负数，程序保留有效排名、报告错误行，以 1 退出。

```sh
./dist/sdk/gorac run examples/receiving/rank.gr -- examples/receiving/rank-valid.json
./dist/sdk/gorac run examples/receiving/rank.gr -- examples/receiving/rank.json
```

在编辑器里可从总量数组[逐层扩大选区](docs/guides/lsp.md#逐层扩大选区)。已有项目请先看[从 2.9 升级](docs/spec/04-compatibility.md#从-29-升级到-210)。

## 下载稳定版

[Gora v2.9.0](https://github.com/goralang/Gora/releases/tag/v2.9.0) 用 [`loop sku, total in counts`](docs/spec/01-language.md#遍历字典) 按首次插入顺序读取字典的键和值。[`dict.get_or`](docs/spec/03-api.md#字典的缺键与空值) 只在缺键时返回默认值。编辑器会在 `Count(i, 0, 0)` 的参数前[显示字段名](docs/guides/lsp.md#构造字段提示)。

解压后运行 `./gorac run examples/receiving/main.gr -- examples/receiving/valid.json`，5 行明细会合并为 3 个货号。换成 `sample.json` 后，程序会报告下标 1 的拼写错误，汇总其余 4 行并以 1 退出。按[入库汇总](docs/EXAMPLES.md#入库汇总)试跑 HTTP 服务和库测试。

Linux 预编译包需要 glibc 2.38 或更高版本，macOS 最低部署目标为 15.0。从 2.8 升级前请看[升级与回退说明](docs/spec/04-compatibility.md#从-28-升级到-29)。

| 系统 | amd64 | arm64 |
| --- | --- | --- |
| Linux | [tar.gz](https://github.com/goralang/Gora/releases/download/v2.9.0/gorac_v2.9.0_linux_amd64.tar.gz) · [deb](https://github.com/goralang/Gora/releases/download/v2.9.0/gorac_v2.9.0_linux_amd64.deb) · [rpm](https://github.com/goralang/Gora/releases/download/v2.9.0/gorac_v2.9.0_linux_amd64.rpm) | [tar.gz](https://github.com/goralang/Gora/releases/download/v2.9.0/gorac_v2.9.0_linux_arm64.tar.gz) · [deb](https://github.com/goralang/Gora/releases/download/v2.9.0/gorac_v2.9.0_linux_arm64.deb) · [rpm](https://github.com/goralang/Gora/releases/download/v2.9.0/gorac_v2.9.0_linux_arm64.rpm) |
| macOS | [tar.gz](https://github.com/goralang/Gora/releases/download/v2.9.0/gorac_v2.9.0_darwin_amd64.tar.gz) · [pkg](https://github.com/goralang/Gora/releases/download/v2.9.0/gorac_v2.9.0_darwin_amd64.pkg) | [tar.gz](https://github.com/goralang/Gora/releases/download/v2.9.0/gorac_v2.9.0_darwin_arm64.tar.gz) · [pkg](https://github.com/goralang/Gora/releases/download/v2.9.0/gorac_v2.9.0_darwin_arm64.pkg) |
| Windows | [zip](https://github.com/goralang/Gora/releases/download/v2.9.0/gorac_v2.9.0_windows_amd64.zip) · [exe](https://github.com/goralang/Gora/releases/download/v2.9.0/gorac_v2.9.0_windows_amd64.exe) | [zip](https://github.com/goralang/Gora/releases/download/v2.9.0/gorac_v2.9.0_windows_arm64.zip) · [exe](https://github.com/goralang/Gora/releases/download/v2.9.0/gorac_v2.9.0_windows_arm64.exe) |

按系统和架构选择一个文件，核对 [SHA256SUMS](https://github.com/goralang/Gora/releases/download/v2.9.0/SHA256SUMS)。便携包请完整解压到空目录并保留 `internal/llvm`。系统安装包未做系统代码签名或 macOS 公证。编译应用需要 Clang、系统链接器和开发文件，详见[安装与离线恢复](docs/guides/llvm.md)。

### VS Code 插件

[下载 Gora for VS Code v0.9.0（VSIX）](https://github.com/goralang/gora-vscode/releases/download/v0.9.0/gora-vscode-0.9.0.vsix) · [插件校验文件](https://github.com/goralang/gora-vscode/releases/download/v0.9.0/SHA256SUMS) · [安装与使用](docs/guides/lsp.md#连接-vs-code)

安装 Gora 2.2 或更高版本的 SDK 后，在 VS Code 扩展视图选择“从 VSIX 安装”。在可信工作区中，保存 `.gr` 文件后右键单击源码，选择[“运行 Gora 文件”](docs/guides/lsp.md#运行与测试)即可直接运行。编辑器右上角的运行按钮按项目规则选择入口。

试试 Gora 2.9 的[入库汇总](docs/EXAMPLES.md#入库汇总)。将 SDK 中的 `examples/receiving` 复制到可写位置。右键 `main.gr`，点“选择输入文件并运行 Gora…”，选择 `sample.json`。程序会报出一个拼写错误，退出码为 1。右键同一份源码，点“打开上次的输入文件”，把 `"quanity"` 改成 `"quantity"` 并保存。要从输入文件重跑，直接在 JSON 正文右键点“用此输入文件重新运行 Gora”。这次 5 行全部合格，退出码为 0。也可以回到 `main.gr` 复用上次的输入文件。

打开 `library.gr`，在 `Count(i, 0, 0)` 中查看[构造字段提示](docs/guides/lsp.md#构造字段提示)。新建一个空白 `.gr` 文件，插入 [`grdict`](docs/guides/lsp.md#代码片段)，即可试用字典计数。`grpair` 可以在函数中插入键值循环。

Gora 2.8 起支持[查找和重命名局部变量](docs/guides/lsp.md#局部变量)，2.7 起支持[记录字段补全与跳转](docs/guides/lsp.md#记录字段)，2.6 起支持[参数提示](docs/guides/lsp.md#参数提示)，2.5 起可在[测试视图](docs/guides/lsp.md#测试视图)单独运行用例和查看覆盖率。右键 `*_test.gr` 可运行文件中的全部测试。Gora 2.2 至 2.4 可从任务终端查看测试结果。

插件支持原生诊断、跳转、格式化和 Gora 2.4 的数组标注着色。搭配 Gora 2.3 或更高版本，可用 `grfn`、`grloop` 和 `grjson` 插入[代码片段](docs/guides/lsp.md#代码片段)。插件独立发布，未上架插件市场。

## 快速开始

先运行 `gorac version`。若找不到命令或版本不对，请[设置 PATH](docs/guides/llvm.md#设置环境变量) 后再试。Windows 请使用目标架构对应的 Developer PowerShell。

在可写目录中创建[第一个项目](docs/guides/projects.md#第一个项目)，运行测试并查看覆盖率。

```sh
gorac init demo
cd demo
gorac test --cover
gorac run
```

最后一条命令输出 `Hello, demo!`。多个项目可以组成[工作区](docs/guides/projects.md#多项目工作区)，共享本地库并批量构建。

也可以直接运行单文件。将页首的问候示例保存为 `hello.gr`，在文件所在目录执行以下命令。Windows 将输出文件名改成 `hello.exe`。

```sh
gorac check hello.gr
gorac run hello.gr
gorac build hello.gr -o hello
```

程序依次向 Ada、Lin 和梅问好。想试试网页服务，进入 SDK 根目录运行 `gorac dev examples/site.gr`，打开[本地站点](http://127.0.0.1:8080/)，按 Ctrl+C 停止。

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
