# Gora 开发计划

## v2.0.0 已发布

[稳定版](https://github.com/goralang/Gora/releases/tag/v2.0.0) 只维护 [Gora 版编译器](examples/gorac.gr)、[LLVM 生成器](examples/compiler/llvm.gr)与宿主运行时。[六平台正式验收](https://github.com/goralang/Gora/actions/runs/50772330178)在提交 [7e86a2b](https://github.com/goralang/Gora/commit/7e86a2b8bf352ace78ec26564caffc6828ce9229) 上通过。

| 项目 | 通过标准 |
| --- | --- |
| 安装与开发 | Linux、macOS、Windows 的 amd64 和 arm64 主机从独立包验证全部八个命令、缺失依赖与输出保护 |
| 自举 | 固定引导材料，隔离环境中原生重建 L1、L2、L3，复编并按平台比对 IR 和编译器二进制 |
| 语言和运行时 | [固定回归](docs/TESTING.md)覆盖全部示例、双语首错、静态求值、资源预算、模板、网络和并发 |
| 恢复 | 拒绝损坏副本，去除编译器与宿主对象后在另一空目录完成恢复，验证程序行为 |
| 交付 | 下载并复核六个包、摘要、依赖、许可与版本。用模拟记录演练历史清理及中断恢复 |

所有旧版本均已[停止维护](SUPPORT.md)。旧版 Release 与附件已移除，历史标签和源码保留。

## 后续重点

优先处理影响已有项目的正确性、诊断、开发模式开销和平台兼容问题。新语言特性须先提出最小用例、兼容性影响与自举办法。数据库接口、跨请求任务和浏览器端代码生成不属于 2.0 的交付范围。
