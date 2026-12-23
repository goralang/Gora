# 支持范围与求助

先用 `gorac version` 确认版本、提交和平台。下载版请查阅解压目录内的同版文档。`main` 可能包含尚未发布的功能。

## 维护范围

- **当前稳定版**　[Gora v2.2.1](https://github.com/goralang/Gora/releases/tag/v2.2.1) 使用独立 LLVM 工具链。请用稳定版复现问题，并附系统、架构及 Clang 版本。
- **已停止维护**　所有早于 v2.0.0 的版本均已退役，不再接受旧版专属缺陷、功能、兼容适配、安全回移和补丁请求。仍能在受支持版本复现的问题请按下表报告。
- **历史源码**　旧版 Release 和附件已移除。所有 [Git 标签](https://github.com/goralang/Gora/tags)及原始指向保留。升级请阅读[迁移指南](docs/MIGRATING.md)。

## 问题入口

| 问题 | 去哪里 |
| --- | --- |
| 安装、运行或语法 | [快速开始](README.md#快速开始) · [全部示例](docs/EXAMPLES.md) · [错误码](docs/spec/02-compiler.md#定位与错误码) |
| 编译失败、崩溃或结果错误 | [搜索已有问题](https://github.com/goralang/Gora/issues) · [缺陷报告](https://github.com/goralang/Gora/issues/new?template=bug.md) |
| 语言、标准库或工具 | [开发计划](ROADMAP.md) · [提案](https://github.com/goralang/Gora/issues/new?template=proposal.md) |
| 潜在漏洞或影响版本不确定 | [私下报告](SECURITY.md) |

公开报告请附最小源码、复现命令、预期与实际输出，移除凭据、私有路径、真实用户信息和内部地址。
