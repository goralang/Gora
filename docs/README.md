# Gora 文档

## 第一次使用

1. [安装编译器](guides/llvm.md)，确认平台、依赖和 `gorac version`。
2. [认识 Gora](LANGUAGE.md)，从第一行输出到共用一个模块的命令行工具和 HTTP 服务。
3. [学习语法](SYNTAX.md)，从累加分数到返回 JSON。
4. [选择示例](EXAMPLES.md)，运行、构建或调试完整项目。

## 按任务查阅

| 我想做什么 | 指南 |
| --- | --- |
| 写工具 | [命令行与文件](guides/cli.md) · [模块、字典和记录](guides/modules.md) |
| 写服务 | [HTTP 与通道](guides/http.md) · [模板、资源和开发模式](guides/site.md) |
| 处理源码 | [格式化和位置](guides/tools.md) · [词法单元与语法树](guides/frontend.md) |
| 查规则 | [语言规范](spec/01-language.md) · [命令与错误码](spec/02-compiler.md) · [兼容性](spec/04-compatibility.md) |
| 评估项目适用性 | [能力与限制](MATURITY.md) · [验证场景](MATURITY.md#用真实项目验证成熟度) · [开发路线图](../ROADMAP.md) |
| 验证 HTTP 服务 | [负载基线](benchmarks/http.md) · [并发优化](benchmarks/wakeup.md) · [过载保护](benchmarks/overload.md) · [统计开销](benchmarks/stats.md) · [持续运行](benchmarks/soak.md) |
| 从 2.0 升级 | [升级与回退](spec/04-compatibility.md#从-20-升级) · [服务行为变化](spec/04-compatibility.md#http-服务升级) |

## 项目维护

[编译器设计](design/README.md) · [自举](design/bootstrap.md) · [测试](TESTING.md) · [版本](VERSIONING.md) · [发布](RELEASING.md) · [变更记录](../CHANGELOG.md) · [支持范围](../SUPPORT.md) · [历史归档](archive/README.md)
