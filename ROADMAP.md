# Gora 开发路线

阶段按依赖顺序排列，版本目标以[转译与演进路线](docs/spec/03-go.md)为准。

| 阶段 | 验收目标 | 状态 |
| --- | --- | --- |
| HTTP 原型 | 独立编译并运行 [ping](examples/main.gr)，验证 JSON 响应 | 已实现 |
| 变量与表达式 | [计算示例](examples/expressions.gr) 返回数字 30，静态检查能定位作用域与类型错误 | 已实现 |
| 控制流 | if / else 支持块作用域，缺少返回路径时给出诊断 | 已实现 |
| 函数 | [评分示例](examples/functions.gr) 验证表达式函数、块函数及嵌套调用 | 已实现 |
| 结果与匹配 | [用户查询](examples/results.gr) 验证 ok / err 构造、分支绑定与穷尽性检查 | 已实现 |
| 请求数据 | [请求示例](examples/requests.gr) 支持路径参数、POST 和 JSON，覆盖非法输入和大小限制 | 已实现 |
| 数组和请求内并发 | [数组、loop、go、通道](examples/channels.gr)，验证取消和竞态行为 | 已实现 |
| 类型与文本 | [命名类型、none、切片与 Unicode 操作](examples/text.gr) | 已实现 |
| 命令行与文件 | [复制工具](examples/copy.gr) 支持参数、错误分支和退出码 | 已实现 |
| 服务生命周期 | 设计常驻任务、服务停止和资源回收 | 规划 |
| 开发工具 | 格式化、格式检查和版本查询 | 已实现 |
| 发布准备 | [六平台归档、校验和及 GitHub Release 草稿](docs/RELEASING.md) | 已配置，待远端验证 |
| 编辑器 | 语法高亮、诊断与语言服务器 | 规划 |

发布前在远端确认 Go 和 DCO 工作流均已运行，再将对应检查设为主分支合并条件。
