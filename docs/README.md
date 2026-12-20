# Gora 文档索引

## 使用 Gora

当前规范对应稳定版 [v0.9.0](https://github.com/goralang/Gora/releases/tag/v0.9.0)，包括[源码扫描](../examples/source.gr)、[词法单元查看和还原](../examples/gorafmt/tokens.gr)及[单文件格式化](../examples/gorafmt/main.gr)。发布包另附[编译器词法单元与语法树示例](../examples/frontend.gr)。

| 你想做什么 | 从这里开始 |
| --- | --- |
| 下载编译器、运行第一个服务 | [快速开始](../README.md) |
| 用 `gorac dev` 自动重启站点，通过请求和输出验证语言特性 | [示例指南](EXAMPLES.md) |
| 了解 v1.0.0 开发中的自举子集、诊断保证和升级规则 | [1.x 核心兼容规则](spec/04-compatibility.md) |
| 查语法、作用域、请求限制和并发规则 | [语言规范](spec/01-language.md) |
| 查命令、退出码、错误码和编译流程 | [编译器与诊断](spec/02-compiler.md) |
| 理解静态响应和运行时代码如何生成 | [Go 转译映射](spec/03-go.md) |
| 确认版本变化与迁移限制 | [变更记录](../CHANGELOG.md) |

## 参与开发

| 你想做什么 | 从这里开始 |
| --- | --- |
| 确认版本范围、实现进度与发布条件 | [开发路线](../ROADMAP.md) |
| 查看 v0.9.0 的词法、语法树、诊断对照及性能与分发验收 | [用 Gora 实现编译器前端（P0 至 P3 已实现）](design/frontend.md) |
| 查看 v0.8.0 的格式化对照样例、性能与分发验收 | [用 Gora 编写 gorafmt（P0 至 P3 已实现）](design/gorafmt.md) |
| 查看 v0.7.0 容器和文件读写示例、类型索引验收与性能测试 | [容器与文件处理设计](design/containers.md) |
| 了解 v0.6.0 的模块、导入、多文件构建和文本标准库 | [本地模块设计与验收用例](design/modules.md) |
| 了解 v0.5.0 的字段约束、嵌套类型、结构化错误与 UTF-8 定位 | [类型与结果设计](design/types-and-results.md) |
| 运行 v0.3.0 对照程序，查看测试矩阵 | [命名视图设计](design/views.md) |
| 了解 v0.4.0 的外部文件、布局、组件、条件和列表 | [外部 HTML 视图设计](design/external-views.md) |
| 了解如何用 Gora 编写 gorac，以及如何验证工具链和应用已摆脱 Go 依赖 | [自举与独立构建方案](design/bootstrap.md) |
| 运行测试和签署 DCO | [贡献指南](../CONTRIBUTING.md) |
| 验证归档和发布版本 | [发布手册](RELEASING.md) |

## 长期设计与历史

- [设计索引](design/README.md) 区分已发布功能、下一版提案和长期草案。
- [原始设计稿](archive/v0.1.0/) 原样存档，文件名中的版本号代表设计阶段。判断程序能否编译时请查阅上面的语言规范。
