# Gora 文档索引

## 使用稳定版 v0.2.0

[v0.2.0](https://github.com/goralang/Gora/releases/tag/v0.2.0) 新增 HTML 响应、静态资源服务和可选的 CORS 跨域访问。使用上一版本时请查阅 [v0.1.1 文档](https://github.com/goralang/Gora/tree/v0.1.1/docs)。

| 你想做什么 | 从这里开始 |
| --- | --- |
| 下载编译器、运行第一个服务 | [快速开始](../README.md) |
| 用请求和输出验证语言特性 | [示例指南](EXAMPLES.md) |
| 查语法、作用域、请求限制和并发规则 | [语言规范](spec/01-language.md) |
| 查命令、退出码、错误码和编译流程 | [编译器与诊断](spec/02-compiler.md) |
| 理解静态响应和运行时代码如何生成 | [Go 转译映射](spec/03-go.md) |
| 确认版本变化与迁移限制 | [变更记录](../CHANGELOG.md) |

发布包包含文档和示例。需要查看编译器源码时，请使用对应的 [v0.2.0 源码](https://github.com/goralang/Gora/tree/v0.2.0)。

## 参与 v0.3.0 开发

| 你想做什么 | 从这里开始 |
| --- | --- |
| 确认版本范围、首个任务与发布条件 | [开发路线](../ROADMAP.md) |
| 评审服务端视图，比较现有写法和拟议语法 | [命名视图草案](design/views.md) |
| 运行测试和签署 DCO | [贡献指南](../CONTRIBUTING.md) |
| 验证归档和发布版本 | [发布手册](RELEASING.md) |

## 长期设计与历史

- [长期设计草案](design/README.md) 讨论服务级任务和静态类型映射，其中的代码尚未实现。
- [原始设计稿](archive/v0.1.0/) 原样存档，文件名中的版本号代表设计阶段。判断程序能否编译时请查阅上面的语言规范。
