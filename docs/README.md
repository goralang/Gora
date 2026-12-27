# Gora 文档

第一次接触 Gora，按前两节顺序阅读。已经在写代码，直接查第三节。从 2.9 升级到 2.10 请先看[升级与回退](spec/04-compatibility.md#从-29-升级到-210)。各阶段交付内容见 [2.10 计划](PLAN-2.10.md)、[2.9 计划](PLAN-2.9.md)、[2.8 计划](PLAN-2.8.md)、[2.7 计划](PLAN-2.7.md)、[2.6 计划](PLAN-2.6.md)、[2.5 计划](PLAN-2.5.md)、[2.4 计划](PLAN-2.4.md)和 [2.3 计划](PLAN-2.3.md)。

## 1. 入门

1. [安装与排错](guides/llvm.md) · 选择平台，[设置环境变量](guides/llvm.md#设置环境变量)，验证版本和链接环境。
2. [认识 Gora](LANGUAGE.md) · 把名单统计工具改成 HTTP 服务。
3. [示例索引](EXAMPLES.md) · 按使用场景选择可运行的项目。
4. [项目、Git 依赖与测试](guides/projects.md) · 建立项目，锁定版本并离线重建。
5. [下载 VS Code 插件 v0.9.0](https://github.com/goralang/gora-vscode/releases/download/v0.9.0/gora-vscode-0.9.0.vsix) · [安装与校验](guides/lsp.md#连接-vs-code) · [选择、打开与复用输入，也可从输入文件重跑](guides/lsp.md#运行与测试) · [构造字段提示](guides/lsp.md#构造字段提示) · [局部变量](guides/lsp.md#局部变量) · [记录字段](guides/lsp.md#记录字段) · [参数提示](guides/lsp.md#参数提示) · [代码片段](guides/lsp.md#代码片段) · [测试视图和覆盖率](guides/lsp.md#测试视图) · [语言服务范围](guides/lsp.md#验证和限制)。

2.10 的[入库排名](EXAMPLES.md#入库排名)演示如何按数量取前两名、保留并列项并标明首行。可以对照[稳定排序](spec/03-api.md#稳定排序)，在编辑器里试试[逐层扩大选区](guides/lsp.md#逐层扩大选区)。

2.9 的[入库汇总](EXAMPLES.md#入库汇总)演示按货号累加数量。对照[遍历字典](spec/01-language.md#遍历字典)与[缺键处理](spec/03-api.md#字典的缺键与空值)，再用[构造字段提示](guides/lsp.md#构造字段提示)核对同类型的多个参数。

2.8 入门可从[库存预检](EXAMPLES.md#库存预检)开始，逐步了解[带下标的循环](spec/01-language.md#带下标的循环)、[缺键时使用默认值](spec/03-api.md#缺键时使用默认值)和[局部变量导航](guides/lsp.md#局部变量)。

## 2. 语言指南

从[五个完整程序](SYNTAX.md)练习语法，再读[命令行、文件与错误传播](guides/cli.md)、[模块、字典和记录](guides/modules.md)、[请求、响应与并发](guides/http.md)、[视图与静态资源](guides/site.md)。

## 3. 参考手册

| 查什么 | 从哪里开始 |
| --- | --- |
| 语法与求值 | [语法速查与优先级](spec/01-language.md#语法速查) · [完整规范](spec/01-language.md) |
| 函数与服务 | [内置和标准库](spec/03-api.md) · [路由](spec/03-api.md#路由与响应) · [通道](spec/03-api.md#请求内并发) · [值与内存](spec/03-api.md#值与内存) · [模板](spec/03-api.md#html-模板) |
| 排序与排名 | [稳定排序](spec/03-api.md#稳定排序) · [入库排名](EXAMPLES.md#入库排名) · [同机对照](benchmarks/ranking-2.10.md) |
| 按键合并明细 | [入库汇总](EXAMPLES.md#入库汇总) · [字典顺序](spec/01-language.md#遍历字典) · [同机对照](benchmarks/receiving-2.9.md) |
| 处理对象数组 | [按行采样](EXAMPLES.md#按行采样) · [记录数组](spec/01-language.md#命名记录数组) · [字段补全](guides/lsp.md#记录字段) · [读取与调用成本](benchmarks/records-2.7.md) |
| 读取一批数据 | [采样示例](EXAMPLES.md#批量采样) · [一维数组标注](spec/01-language.md#一维数组标注) · [参数提示](guides/lsp.md#参数提示) · [批量读取成本](benchmarks/arrays-2.6.md) |
| 测试与 CI | [单独运行一个测试](guides/projects.md#单独运行一个测试) · [结构化报告](spec/02-compiler.md#结构化报告) · [选择与编译成本](benchmarks/tests-2.5.md) |
| 工具与兼容 | [gorac 参数、退出码与诊断](spec/02-compiler.md) · [兼容、升级与回退](spec/04-compatibility.md) |

## 4. 实战与编译器内部

- **部署与运维**　[反向代理与 TLS](guides/http.md#部署到反向代理后) · [优雅关闭](guides/http.md#优雅关闭与重启) · [服务统计](guides/http.md#http-服务统计)
- **性能验证**　[2.3 与 2.4 对照](benchmarks/phase5-2.4.md) · [数组标注](benchmarks/arrays.md) · [批量评分](benchmarks/scores.md) · [HTTP 基线](benchmarks/http.md) · [并发优化](benchmarks/wakeup.md) · [过载保护](benchmarks/overload.md) · [统计开销](benchmarks/stats.md) · [持续运行](benchmarks/soak.md) · [工作区依赖求解](benchmarks/solver.md) · [批量编译与测试](benchmarks/workspace.md) · [编辑器长会话](benchmarks/editor.md)
- **编译器**　[格式化和位置](guides/tools.md) · [词法与语法树](guides/frontend.md) · [设计](design/README.md) · [自举](design/bootstrap.md)
- **项目维护**　[能力与限制](MATURITY.md) · [路线图](../ROADMAP.md) · [测试](TESTING.md) · [版本](VERSIONING.md) · [发布](RELEASING.md) · [变更记录](../CHANGELOG.md) · [支持范围](../SUPPORT.md) · [归档](archive/README.md)
