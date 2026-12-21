# 支持范围与求助

先用 `gorac version` 确认版本、提交和平台。下载版请查阅解压目录内的同版文档。`main` 可能包含尚未发布的功能。

## 维护范围

- **过渡期**　请用[当前稳定版](https://github.com/goralang/Gora/releases/latest)复现常规问题。LLVM 原型的问题请注明源码提交、后端和工具链版本。优先处理阻碍[下一个里程碑](ROADMAP.md#开发顺序)的问题。
- **从 v2.0.0 正式发布起**　仅维护基于 LLVM 的 Gora 编译器。所有更早版本停止维护，不受理旧版专属缺陷、功能、兼容适配、安全回移和补丁 PR。仍影响受支持版本的问题请在新版复现后报告。
- **历史版本**　清理旧 Release 后仍可按 [Git 标签](https://github.com/goralang/Gora/tags)查找源码和同版说明。旧编译器二进制和校验附件不再提供。升级前请阅读[迁移指南](docs/MIGRATING.md)。

## 问题入口

| 问题 | 去哪里 |
| --- | --- |
| 安装、运行或语法 | [快速开始](README.md#快速开始) · [全部示例](docs/EXAMPLES.md) · [错误码](docs/spec/02-compiler.md#定位与错误码) |
| 编译失败、崩溃或结果错误 | [搜索已有问题](https://github.com/goralang/Gora/issues) · [缺陷报告](https://github.com/goralang/Gora/issues/new?template=bug.md) |
| 语言、标准库或工具 | [开发计划](ROADMAP.md) · [提案](https://github.com/goralang/Gora/issues/new?template=proposal.md) |
| 潜在漏洞或影响版本不确定 | [私下报告](SECURITY.md) |

公开报告请附最小源码、复现命令、预期与实际输出，移除凭据、私有路径、真实用户信息和内部地址。
