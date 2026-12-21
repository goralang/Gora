# 编译器设计

## 当前设计与下一步

| 主题 | 要解决的问题 |
| --- | --- |
| [Gora IR](ir.md) | 前端如何保留语言语义，怎样校验并交给生成器 |
| [LLVM 实施与验收](llvm.md) | 从整数程序扩展到值、标准库、自举和服务的顺序 |
| [自举与恢复](bootstrap.md) | 如何验证连续重建，怎样在移除旧依赖后重新引导 |

当前能运行的命令见[示例指南](../EXAMPLES.md)。阶段目标、优先级和完成条件见[开发计划](../../ROADMAP.md)。

## 历史设计记录

下列资料保留引入功能时的约束、示例和测量数据。使用现行接口请查阅[语言规范](../spec/01-language.md)和[编译器手册](../spec/02-compiler.md)。

| 版本 | 资料 |
| --- | --- |
| v0.1.0 | [原始设计稿](../archive/v0.1.0/) |
| v0.3.0 至 v0.4.0 | [命名视图](views.md) · [外部 HTML、布局与组件](external-views.md) |
| v0.5.0 至 v0.7.0 | [类型和结果](types-and-results.md) · [本地模块](modules.md) · [容器和文件](containers.md) |
| v0.8.0 至 v0.9.0 | [格式化器](gorafmt.md) · [词法分析与语法树](frontend.md) |
| v1.0.0 至 v1.2.0 | [核心兼容规则](../spec/04-compatibility.md) · [Go 转译映射](../spec/03-go.md) · [三代重建](../guides/bootstrap.md) |
| v1.3.0 至 v1.4.0 | [C++17 命令行工具与 HTTP](../guides/native.md) |
| v1.9.0 | [独立驱动与分发](../guides/llvm.md) · [引导与恢复](bootstrap.md#v190-独立链) |
| v1.8.0 | [LLVM 服务与站点](../guides/llvm.md#服务与站点) · [归档验收](../TESTING.md#归档验证) |
| v1.7.0 | [LLVM 工具与自举](../guides/llvm.md#自举编译器) · [归档验收](../TESTING.md#归档验证) |
| v1.6.0 | [LLVM 值与容器](../guides/llvm.md#值与容器) · [内存管理](llvm.md#运行时实现) |
| v1.5.0 | [LLVM 原型](https://github.com/goralang/Gora/blob/30cad6b42536b0fe872026c0d8efd4aefc3ee3ca/docs/guides/llvm.md) · [候选验收](https://github.com/goralang/Gora/actions/runs/50736391660) |

[旧版草案](https://github.com/goralang/Gora/blob/30cad6b42536b0fe872026c0d8efd4aefc3ee3ca/docs/design/README.md)中的跨请求任务和 Go 静态类型映射未排入 v2.0.0。
