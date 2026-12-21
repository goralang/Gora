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

## 下载稳定版

[Gora v2.0.0](https://github.com/goralang/Gora/releases/tag/v2.0.0) 提供以下便携包。

| 系统 | amd64 | arm64 |
| --- | --- | --- |
| Linux | [tar.gz](https://github.com/goralang/Gora/releases/download/v2.0.0/gorac_v2.0.0_linux_amd64.tar.gz) | [tar.gz](https://github.com/goralang/Gora/releases/download/v2.0.0/gorac_v2.0.0_linux_arm64.tar.gz) |
| macOS | [tar.gz](https://github.com/goralang/Gora/releases/download/v2.0.0/gorac_v2.0.0_darwin_amd64.tar.gz) | [tar.gz](https://github.com/goralang/Gora/releases/download/v2.0.0/gorac_v2.0.0_darwin_arm64.tar.gz) |
| Windows | [zip](https://github.com/goralang/Gora/releases/download/v2.0.0/gorac_v2.0.0_windows_amd64.zip) | [zip](https://github.com/goralang/Gora/releases/download/v2.0.0/gorac_v2.0.0_windows_arm64.zip) |

选择与本机匹配的包，按 [SHA256SUMS](https://github.com/goralang/Gora/releases/download/v2.0.0/SHA256SUMS) 核对下载文件的 SHA-256。将整个包解压到空目录，保留 `internal/llvm` 目录。构建程序需要 Clang、系统链接器和开发文件，详见[平台安装与离线恢复](docs/guides/llvm.md)。

## 快速开始

将上面的代码保存为 `hello.gr`，在解压目录运行以下命令。Windows 在 Developer PowerShell 中用 `.\gorac.exe` 和 `-o hello.exe`。

```sh
./gorac version
./gorac check hello.gr
./gorac run hello.gr
./gorac build hello.gr -o hello
```

程序依次向 Ada、Lin 和梅问好。想试试网页服务，运行 `./gorac dev examples/site.gr`，打开[本地站点](http://127.0.0.1:8080/)，按 Ctrl+C 停止。

## 试用 2.1 候选版

[本轮变化](CHANGELOG.md)包括短路运算、整数转换、错误传播、可选类型警告和 HTTP 服务管理。试用前请读[升级与回退清单](docs/spec/04-compatibility.md#从-20-升级)。候选版另提供 [EXE、DEB、RPM 和 PKG](docs/guides/llvm.md#系统安装包)，稳定版下载仍见上表。

从 [Release 工作流](https://github.com/goralang/Gora/actions/workflows/release.yml)中选择成功的候选运行，下载 `gorac-packages`，核对同批校验清单和 `gorac version` 中的提交。候选产物保留 7 天。也可以按下节从源码构建。

## 从源码构建

若要复现稳定版，请检出 [v2.0.0 源码](https://github.com/goralang/Gora/tree/v2.0.0)。准备 Git、Python 3.10+ 和上述链接环境，在仓库根目录执行以下命令。源码构建默认显示开发标识，正式包从发布页获取。

```sh
python3 scripts/build.py
./dist/sdk/gorac version
./dist/sdk/gorac run examples/modules.gr
```

Windows 使用 `python scripts/build.py` 和 `.\dist\sdk\gorac.exe version`。

## 项目维护

GitHub 的 [Linguist 语言表](https://github.com/github-linguist/linguist/blob/main/lib/linguist/languages.yml)尚未收录 Gora，侧栏不统计 `.gr`。在仓库中运行 `python3 scripts/check_repo.py` 可查看 Gora 源文件数和字节数。

[开发计划](ROADMAP.md) · [编译器设计](docs/design/README.md) · [测试](docs/TESTING.md) · [参与贡献](CONTRIBUTING.md) · [支持范围](SUPPORT.md) · [安全报告](SECURITY.md)

采用 [Apache License 2.0](LICENSE)，版权声明见 [NOTICE](NOTICE)。
