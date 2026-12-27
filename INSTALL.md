# Gora · LLVM 工具链

系统安装包用户先阅读[安装路径与卸载](docs/guides/llvm.md#系统安装包)。以下示例以便携包为例。在空目录解压完整归档，先运行 `./gorac version`。Windows 以 Developer PowerShell 启动，使用 `.\gorac.exe`。构建应用需要 Clang、链接器和系统开发文件，详见[平台安装说明](docs/guides/llvm.md)。

要在任意目录运行 `gorac`，请按平台[设置 PATH 和可选环境变量](docs/guides/llvm.md#设置环境变量)。使用 `gorac version` 确认版本，再用 `gorac run examples/modules.gr` 验证链接环境。

从 2.9 升级时，在单独目录保留旧 SDK 和项目源码，按[升级与回退说明](docs/spec/04-compatibility.md#从-29-升级到-210)复测。运行 `./gorac run examples/receiving/rank.gr -- examples/receiving/rank-valid.json`，前两名是 C 和泵😀。改用 `rank.json` 可查看[并列与错误报告](docs/EXAMPLES.md#入库排名)。

从 2.8 升级时，先保留旧 SDK，按[升级与回退说明](docs/spec/04-compatibility.md#从-28-升级到-29)复测原项目。运行 `./gorac run examples/receiving/main.gr -- examples/receiving/valid.json`，预期收到 5 行、合并为 3 组。切换到 `sample.json` 可查看[拼写错误及行号](docs/EXAMPLES.md#入库汇总)。

从 2.7 升级时，先按[升级与回退说明](docs/spec/04-compatibility.md#从-27-升级到-28)复测原项目。用 `./gorac run examples/inventory/main.gr -- examples/inventory/valid.json` 查看四条合格记录，再用[库存预检](docs/EXAMPLES.md#库存预检)中的另一份文件检查错误报告。

从 2.6 升级时，先按[升级与回退说明](docs/spec/04-compatibility.md#从-26-升级到-27)复测原项目。用 `./gorac run examples/readings/main.gr -- examples/readings/sample.json` 验证新 SDK，再跟随[按行采样示例](docs/EXAMPLES.md#按行采样)运行库测试和服务。

从 2.5 升级时，先按[升级与回退说明](docs/spec/04-compatibility.md#从-25-升级到-26)复测原项目。用 `./gorac test examples/telemetry/library_test.gr --cover` 验证新 SDK。参见[批量采样](docs/EXAMPLES.md#批量采样)和[编辑器参数提示](docs/guides/lsp.md#参数提示)。

从 2.4 升级时，将 2.5 SDK 解压到单独目录。用 `./gorac test examples/strict_scores/library_test.gr --list` 发现测试，再用 `--exact test_score` 选中一个用例。旧项目无需更改源码和锁文件。详见[升级与回退](docs/spec/04-compatibility.md#从-24-升级到-25)和[评分测试](docs/EXAMPLES.md#单独运行评分测试)。

从 2.3 升级请先保留原 SDK，在独立目录验证 2.4 工具链。先用原项目复测，再试用[严格评分](docs/EXAMPLES.md#严格批量评分)。数组标注、请求校验和编辑器配置的注意事项见[升级与回退说明](docs/spec/04-compatibility.md#从-23-升级到-24)。

从 2.2 升级请先查看 [2.3 的语言、标准库及编辑器变化](docs/spec/04-compatibility.md#从-22-升级到-23)。

从 2.0 升级时，先查看[升级与回退清单](docs/spec/04-compatibility.md#从-20-升级)。重新编译后，HTTP 服务的默认并发上限和停服行为会变化。

从 2.1.1 升级请完整替换 SDK。项目工具和原生语言服务见[兼容与回退](docs/spec/04-compatibility.md#从-211-升级到-22)。

使用 VS Code 时，请另行[下载 Gora 插件 v0.9.0（VSIX）](https://github.com/goralang/gora-vscode/releases/download/v0.9.0/gora-vscode-0.9.0.vsix)，按[安装指南](docs/guides/lsp.md#连接-vs-code)核对插件摘要并安装。扩展自动接入 SDK 的语言服务。可以右键源码[选择、打开或复用输入文件](docs/guides/lsp.md#运行与测试)，也可以保存修改后直接从输入文件正文右键重跑。命令面板提供项目测试和工作区检查。Gora 2.5 起可以在[测试视图](docs/guides/lsp.md#测试视图)按函数运行和查看覆盖率，2.6 起可在调用处查看[参数提示](docs/guides/lsp.md#参数提示)，2.7 起支持[记录字段的补全、悬停与跳转](docs/guides/lsp.md#记录字段)。2.8 起可在[库存预检](docs/EXAMPLES.md#库存预检)中[查找和重命名局部变量](docs/guides/lsp.md#局部变量)。2.9 起可在[入库汇总](docs/EXAMPLES.md#入库汇总)中查看[构造字段提示](docs/guides/lsp.md#构造字段提示)。

## 快速开始

```sh
./gorac fmt --check examples/words.gr
./gorac check examples/modules.gr
./gorac run examples/modules.gr
./gorac dev examples/site.gr
```

第三条输出 `42`。最后一条启动本地服务，访问 [首页](http://127.0.0.1:8080/)，按 Ctrl+C 结束。

- [新建项目和运行测试](docs/guides/projects.md) · `gorac init demo` 后进入 `demo` 执行 `gorac test`。首次获取 Git 依赖需要 Git。
- [内置与标准库速查](docs/spec/03-api.md) · [配置编辑器](docs/guides/lsp.md)。实验性 `gorac lsp` 内置于编译器，通过标准输入输出连接。
- 保留 `internal/llvm`。普通应用构建后可单独部署。
- 用 Clang 和包内的 `bootstrap/seed.ll` [离线重建](docs/guides/llvm.md#自举编译器)。本套 SDK 无需 Python。请另存一份可信归档和校验清单。
- 查阅[语言介绍](docs/LANGUAGE.md)、[语法教程](docs/SYNTAX.md)、[示例](docs/EXAMPLES.md)、[语言规范](docs/spec/01-language.md)、[命令行和错误码](docs/spec/02-compiler.md)。

许可和版权声明见 [LICENSE](LICENSE) 与 [NOTICE](NOTICE)。
