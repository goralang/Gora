# Gora 文档

本目录描述 `main` 的现有功能。下载稳定版后，请优先阅读解压目录中的同版文档。先运行 `gorac version` 确认版本。

**面向 v2.0.0**　[开发计划](../ROADMAP.md) · [从旧版迁移](MIGRATING.md) · [LLVM 实施与验收](design/llvm.md)

## 写程序

| 任务 | 入口 |
| --- | --- |
| 安装并运行第一个程序 | [快速开始](../README.md#快速开始) · [示例索引](EXAMPLES.md) |
| 写命令行工具 | [参数与文件](guides/cli.md) · [模块与容器](guides/modules.md) · [源码工具](guides/tools.md) |
| 构建服务 | [HTTP 与并发](guides/http.md) · [模板、资源与开发模式](guides/site.md) |
| 查询规范 | [语言](spec/01-language.md) · [命令](spec/02-compiler.md#命令行) · [诊断](spec/02-compiler.md#定位与错误码) · [兼容范围](spec/04-compatibility.md) |
| 升级与求助 | [变更记录](../CHANGELOG.md) · [获取帮助](../SUPPORT.md) · [安全问题](../SECURITY.md) |

## 开发编译器

| 任务 | 入口 |
| --- | --- |
| 理解编译流程 | [前端](guides/frontend.md) → [Gora IR](design/ir.md) → [LLVM 原型](guides/llvm.md) |
| 验证编译器自举 | [当前重建步骤](guides/bootstrap.md) · [独立构建目标](design/bootstrap.md) |
| 对照 1.x 实现 | [Go 转译映射](spec/03-go.md) · [C++17 后端](guides/native.md) · [历史设计](design/README.md) |
| 提交与交付 | [贡献指南](../CONTRIBUTING.md) · [测试](TESTING.md) · [版本号](VERSIONING.md) · [发布](RELEASING.md) |
