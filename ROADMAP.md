# Gora 开发路线图

当前稳定版为 [v2.2.1](https://github.com/goralang/Gora/releases/tag/v2.2.1)。[六平台验收](https://github.com/goralang/Gora/actions/runs/51231858970)覆盖自举、离线恢复、回归与安装包。升级注意事项见[变更记录](CHANGELOG.md)。

## 2.3 候选验收

按[分批计划与验收条件](docs/PLAN-2.3.md)推进。已实现循环控制、可选函数类型契约、数值、字节、标准库及[工作区符号搜索与取消](docs/guides/lsp.md#工作区符号搜索)。已测量[八层依赖的增量构建](docs/benchmarks/workspace.md#深层依赖变更)。本轮范围见[变更记录](CHANGELOG.md)。候选验收覆盖六平台自举、离线恢复、项目与服务回归、安装和卸载。

## 2.2 已交付

[项目与测试工具](docs/guides/projects.md)已支持清单、Git 依赖、提交锁定、校验与离线构建。可以查看依赖图、离线校验源码并检查上游标签变化。`gorac test` 隔离执行各用例，支持限时、行与分支覆盖率、未导入库统计及 LCOV 输出。`gorac work` 管理多个项目，支持本地成员引用和跨项目离线版本对齐。批量检查、构建和测试支持[按成员并行和增量复用](docs/benchmarks/workspace.md)，每个测试文件汇总一次覆盖率。`resolve --remote` 搜索 Git 稳定标签，复用已验证的锁定源码，按传递冲突路径回溯。见[增量求解对照](docs/benchmarks/solver.md)。语言服务能定位成员源码和锁定的依赖。

[语言服务](docs/guides/lsp.md)已用 Gora 实现，包内的[编译器重建](docs/guides/llvm.md#自举编译器)只需 Clang 和平台开发环境。源码冷启动由平台脚本和 [Gora 驱动](toolchain/rebuild.gr)完成，Python 限于维护脚本。编辑器支持跨工作区搜索打开的文档，并减少重复诊断。见[长会话对照](docs/benchmarks/editor.md)。

## 2.1 已交付

| 任务 | 实现与验证 |
| --- | --- |
| 在编辑器中检查代码 | 2.1.1 的[实验性语言服务](docs/guides/lsp.md)支持未保存内容、诊断、补全、导航和格式化。[协议测试](scripts/check_lsp.py)随六平台 SDK 执行 |
| 在运行前发现类型冲突 | [可选 W001](docs/spec/02-compiler.md#可选类型警告)覆盖跨函数和跨模块调用。继续按[对照用例](docs/MATURITY.md#1-能否在运行前发现明显的类型错误)记录误报与漏报 |
| 定位运行时错误 | [分类和源码位置](docs/spec/02-compiler.md#运行时诊断)覆盖类型、下标、算术和资源超限。保留退出码和 HTTP 状态码 |
| 处理配置输入 | [配置检查工具](docs/guides/cli.md#检查端口配置)使用短路运算、整数转换与错误传播。[同一批表达式](scripts/check_config.py)分别验证静态求值和运行结果 |
| 控制 HTTP 过载与重启 | [负载基线](docs/benchmarks/http.md)、[并发优化](docs/benchmarks/wakeup.md)、[过载对照](docs/benchmarks/overload.md)与[停服回归](scripts/check_shutdown.py)覆盖慢请求、通道、拒绝与恢复 |
| 观察持续运行的服务 | [进程统计](docs/guides/http.md#http-服务统计)、[准确性与开销](docs/benchmarks/stats.md)、[同一进程的多轮资源趋势](docs/benchmarks/soak.md) |
| 降低安装与升级成本 | 便携归档、[系统安装包](docs/guides/llvm.md#系统安装包)与[回退清单](docs/spec/04-compatibility.md#从-20-升级) |

## 后续方向

| 方向 | 开始深入设计前需要的依据 |
| --- | --- |
| 类型、语言表达与标准库 | 用真实库接口确定参数与返回值约束，结合文本、二进制和数值处理用例，逐步评估记录、容器、枚举和泛型 |
| 编译器与运行时 | 有覆盖实际工作负载的性能基线，再评估类型化 IR、内存分配、运行时裁剪和并发调度 |
| 项目与开发工具 | 结合真实库的版本冲突和分发需求评估注册中心与发布流程，再扩展语言服务和调试工具 |
| 网络和外部库 | 先明确取消、超时、所有权和错误边界，再评估 HTTP 客户端、通用任务、FFI 与数据库接口 |

这些方向尚未承诺语法、接口或发布日期。用[六个项目场景](docs/MATURITY.md#用真实项目验证成熟度)复核实际收益，优先选择能解决多个现有痛点、兼容成本较低的工作。

## 什么时候发布

1. 日常合入使用开发标识和提交哈希。文档更新、自举成功、增加示例或通过一次工作流都可以独立完成。
2. 出现值得交付的修复，或一组兼容能力已具备完整的使用路径时，整理变更记录和兼容性影响，再按[版本规则](docs/VERSIONING.md)选择最小合适的版本增量。
3. 进入候选阶段后固定范围。同一个目标版本内用候选号区分复测。通过[发布验收](docs/RELEASING.md)后另行决定是否发布。

当前没有预定下一个主版本。只有确需改变已有公开契约，并且兼容方案无法满足需求时，才讨论主版本和迁移计划。

[历史归档](docs/archive/README.md) · [参与贡献](CONTRIBUTING.md) · [支持范围](SUPPORT.md)
