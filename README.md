# Gora

Gora 用于编写命令行工具和 HTTP 服务。编译器由 Gora 编写，从 Gora IR 生成 LLVM IR，再调用 Clang 和系统链接器构建本机可执行程序。

**主分支已切换到 v2.0.0，正式版尚未发布。** [已发布版本](https://github.com/goralang/Gora/releases/latest)与主分支的命令不同。升级请先读[迁移清单](docs/MIGRATING.md)。

[文档](docs/README.md) · [示例](docs/EXAMPLES.md) · [语言规范](docs/spec/01-language.md) · [命令与错误码](docs/spec/02-compiler.md) · [变更记录](CHANGELOG.md)

## 从源码构建

准备 Git、Python 3.10+、Clang 和[本机开发环境](docs/guides/llvm.md#选择平台)。在仓库根目录执行以下命令。构建只使用仓库内的引导材料与本机工具。

```sh
python3 scripts/build.py
./dist/sdk/gorac version
./dist/sdk/gorac run examples/modules.gr
```

最后一条输出 `42`。Windows 在对应架构的 Developer PowerShell 中运行 `python scripts/build.py` 和 `.\dist\sdk\gorac.exe version`。保留编译器旁的 `internal/llvm` 目录。

## 快速开始

将下列内容保存为 `hello.gr`。

```gora
main() => {
    print("你好，Gora")
}
```

```sh
./dist/sdk/gorac check hello.gr
./dist/sdk/gorac run hello.gr
./dist/sdk/gorac build hello.gr -o hello
./dist/sdk/gorac dev examples/site.gr
```

等待 `serving` 后打开 [本地站点](http://127.0.0.1:8080/)。修改模板或资源会触发重建。按 Ctrl+C 停止。使用独立包时将 `./dist/sdk/gorac` 替换为 `./gorac`。

## 项目维护

[开发计划](ROADMAP.md) · [编译器设计](docs/design/README.md) · [测试](docs/TESTING.md) · [参与贡献](CONTRIBUTING.md) · [支持范围](SUPPORT.md) · [安全报告](SECURITY.md)

采用 [Apache License 2.0](LICENSE)，版权声明见 [NOTICE](NOTICE)。
