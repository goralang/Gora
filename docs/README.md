# Gora 文档

第一次使用请从[安装和第一个服务](../README.md)开始。已有项目升级前请查阅[变更记录](../CHANGELOG.md)和 [1.x 兼容规则](spec/04-compatibility.md)。

## 使用编译器

| 任务 | 文档 |
| --- | --- |
| 运行已有项目 | [命令行与退出码](spec/02-compiler.md#命令行) · [开发模式](spec/02-compiler.md#开发模式) |
| 学习语言 | [语法与类型](spec/01-language.md) · [示例指南](EXAMPLES.md) |
| 排查错误 | [诊断与错误码](spec/02-compiler.md#定位与错误码) · [获取帮助](../SUPPORT.md) |
| 用 C++17 构建命令行程序与 HTTP 服务 | [原生后端试用](guides/native.md) |
| 用 Clang 构建整数程序 | [LLVM 后端原型](guides/llvm.md) |
| 重建编译器 | [用 Gora 编译 Gora](guides/bootstrap.md) |
| 检查源码 | [格式化与词法工具](guides/tools.md) · [实验性前端](guides/frontend.md) |

## 参与开发

- [贡献与 DCO](../CONTRIBUTING.md) · [按改动选择测试](TESTING.md) · [版本号](VERSIONING.md) · [发布](RELEASING.md)
- [路线图](../ROADMAP.md) · [Gora IR](design/ir.md) · [编译器自举](design/bootstrap.md) · [Go 转译映射](spec/03-go.md)
- [设计与历次验收](design/README.md) · [原始设计稿](archive/v0.1.0/)

当前实现以规范和测试为准。设计草案中的语法可能尚未实现。
