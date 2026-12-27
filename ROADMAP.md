# Gora 开发路线图

当前稳定版为 [v2.9.0](https://github.com/goralang/Gora/releases/tag/v2.9.0)。[六平台验收](https://github.com/goralang/Gora/actions/runs/52071118761)覆盖自举、离线恢复、回归与安装包。升级注意事项见[变更记录](CHANGELOG.md)。

## 2.10 开发与验收

[入库排名](docs/EXAMPLES.md#入库排名)用稳定的原下标排列货号。相同数量保持首次有效行的顺序，截止名次保留所有并列项。编辑器可从数量表达式逐步选到整个调用和所在的函数。见[六阶段计划与验证](docs/PLAN-2.10.md)和[手写归并与标准库的对照](docs/benchmarks/ranking-2.10.md)。

## 2.9 已交付

[入库汇总](docs/EXAMPLES.md#入库汇总)用有序字典保留每个货号的首次有效行。支持同时遍历键和值、取键数和读取缺键默认值，语言服务为按位置构造的记录标注字段。见[六阶段计划与验证](docs/PLAN-2.9.md)和[不同重复率的耗时对照](docs/benchmarks/receiving-2.9.md)。

## 2.8 已交付

面向批量导入前的校验，提供带下标的循环、只在缺键时取默认值的严格读取和局部变量导航与重命名。[库存预检](docs/EXAMPLES.md#库存预检)从文件和 HTTP 接收相同的输入并返回完整问题列表。见[六阶段计划与验证](docs/PLAN-2.8.md)和[读取成本](docs/benchmarks/inventory-2.8.md)。

## 2.7 已交付

[六阶段计划](docs/PLAN-2.7.md)用[按行采样](docs/EXAMPLES.md#按行采样)验证记录数组、严格读取 JSON 字段、字段补全和跳转。[本机对照](docs/benchmarks/records-2.7.md)包含正常与末行出错的输入、重复传参和离线升级。[候选构建](https://github.com/goralang/Gora/actions/runs/52002948661)和[正式构建](https://github.com/goralang/Gora/actions/runs/52005846811)均通过六平台验收。六份便携归档、八个系统安装包和校验清单已逐一复核。

## 2.6 已交付

[六阶段计划](docs/PLAN-2.6.md)以[批量采样](docs/EXAMPLES.md#批量采样)验证四种一维数组标注、严格 JSON 批量读取和[参数提示](docs/guides/lsp.md#参数提示)。[本机对照](docs/benchmarks/arrays-2.6.md)记录了不同输入规模、逐项和批量读取成本，以及 2.5 到 2.6 的升级和回退。[候选构建](https://github.com/goralang/Gora/actions/runs/51926069769)和[正式构建](https://github.com/goralang/Gora/actions/runs/51928589634)均通过六平台验收。六份便携归档、八个系统安装包和校验清单已逐一复核。

## 2.5 已交付

[六阶段计划](docs/PLAN-2.5.md)围绕[选中一个测试](docs/guides/projects.md#单独运行一个测试)展开。已完成语法发现、精确选择、结构化检查和测试报告。评分库 5 个用例覆盖 20 行、16 个分支方向。[成本与升级对照](docs/benchmarks/tests-2.5.md)记录了四成员工作区与旧版回退。[候选构建](https://github.com/goralang/Gora/actions/runs/51880009895)和[正式构建](https://github.com/goralang/Gora/actions/runs/51882298655)均通过六平台验收。公开的六份便携归档、八个系统安装包和校验清单已逐一复核。

## 2.4 已交付

[第一阶段](docs/PLAN-2.4.md)已用 2.3 SDK 跑通[批量评分](docs/EXAMPLES.md#批量评分)。命令行与 HTTP 共用分数校验，32 组输入记录了两种解码方式的差异。已有[性能基线](docs/benchmarks/scores.md)。

[第二阶段](docs/PLAN-2.4.md#第二阶段的一维数组标注)实现了可选的 `[int]` 和 `[string]` 参数与普通返回标注，验证了[大数组重复传参的成本](docs/benchmarks/arrays.md)。

[第三阶段](docs/PLAN-2.4.md#第三阶段的严格请求读取)已用 `json.request(req)` 跑通[严格评分](docs/EXAMPLES.md#严格批量评分)，保留旧 `req.json` 行为。

[第四阶段](docs/PLAN-2.4.md#第四阶段的诊断与编辑器)改进了可选 W001、数组切片错误定位和编辑器中的类型签名，已用 VS Code 插件 v0.3.0 复验未保存的跨模块编辑。

[第五阶段](docs/PLAN-2.4.md#第五阶段的应用与性能)完成了 [2.3 与开发版的本机性能对照](docs/benchmarks/phase5-2.4.md)。严格评分降低了大批量整数请求的尾延迟，深层工作区构建的内存占用在不同复测中有波动。

[第六阶段](docs/PLAN-2.4.md#第六阶段的候选验收)完成了[升级与回退](docs/spec/04-compatibility.md#从-23-升级到-24)、工作区内存复测以及六平台原生构建和安装卸载验证。[v2.4.0](https://github.com/goralang/Gora/releases/tag/v2.4.0) 提供六份便携归档、八个安装包和校验清单。

## 2.3 已交付

[六批开发与验收](docs/PLAN-2.3.md)均已完成。已实现循环控制、可选函数类型契约、数值、字节、标准库及[工作区符号搜索与取消](docs/guides/lsp.md#工作区符号搜索)。已测量[八层依赖的增量构建](docs/benchmarks/workspace.md#深层依赖变更)。本轮范围见[变更记录](CHANGELOG.md)。[v2.3.0](https://github.com/goralang/Gora/releases/tag/v2.3.0) 的[正式构建](https://github.com/goralang/Gora/actions/runs/51538388472)覆盖六平台自举、离线恢复、项目与服务回归、安装和卸载。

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
