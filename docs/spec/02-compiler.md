# gorac 编译器架构与诊断 · v0.4.0-dev

Go 模块为 `github.com/goralang/Gora`。编译器读取一个 `.gr` 入口及其声明的外部视图和静态资源，按以下顺序处理。

| 位置 | 职责 |
| --- | --- |
| [cmd/gorac](https://github.com/goralang/Gora/tree/main/cmd/gorac) | 处理参数、读写文件、调用 Go 工具链、报告退出状态 |
| [internal/lexer](https://github.com/goralang/Gora/tree/main/internal/lexer) | 扫描整个文件，保留每个词法单元的起始字节偏移及 EOF |
| [internal/parser](https://github.com/goralang/Gora/tree/main/internal/parser) | 递归下降解析，同时检查端口、路径、状态码和重复项 |
| [internal/ast](https://github.com/goralang/Gora/tree/main/internal/ast) | 保存服务、路由、语句及带字节偏移的表达式树 |
| [internal/formatter](https://github.com/goralang/Gora/tree/main/internal/formatter) | 利用解析器提供的语句边界与运算符角色调整空白，核对格式化前后的词法单元 |
| [internal/sema](https://github.com/goralang/Gora/tree/main/internal/sema) | 按声明顺序解析名称、检查类型与赋值权限，计算端口及响应字段 |
| [internal/value](https://github.com/goralang/Gora/tree/main/internal/value) | 编译期和运行时共用的码点索引、切片、字符串与数组操作 |
| [internal/codegen](https://github.com/goralang/Gora/tree/main/internal/codegen) | 生成独立 Go 源码并调用 go/format |
| [internal/diag](https://github.com/goralang/Gora/tree/main/internal/diag) | 将错误码和偏移渲染为带源码定位的中英文诊断 |

先登记视图并检查所有页面声明，再登记类型和函数并检查函数体，再按顺序初始化文件级变量，最后检查路由。无文件操作或打印语句的服务中，未使用并发且无请求绑定的路由直接求值，其他路由保留 AST 供 Go 生成器使用。语义检查会遍历未调用的函数和未选中的分支，验证名称、实参数量、匹配分支是否完整、返回路径与不可达语句。

## 命令行

```sh
gorac version
gorac fmt main.gr
gorac fmt -w main.gr other.gr
gorac fmt --check main.gr other.gr
gorac check main.gr
gorac emit main.gr
gorac build main.gr -o server
gorac run main.gr
gorac run examples/copy.gr -- input.txt output.txt
gorac --lang=zh emit main.gr
```

- `version`、`--version` 和 `-v` 输出编译器版本、提交短哈希、Go 版本及平台。源码构建显示开发版本，找不到提交信息时标记为 unknown。
- `fmt` 仅要求语法正确，默认接收一个文件并输出格式化源码。`-w` 对每个有变化的普通文件先写同目录临时文件再替换，保留权限位。`--check` 仅列出有差异的路径。两种模式都支持多文件，互斥。各文件独立处理，语法错误的文件保持原样。
- 格式化使用四个空格缩进和 LF 换行，保留注释、字面量及已有的分行，连续空行压缩为一个。格式化后校验词法单元序列。
- `check` 完成解析和语义检查后退出，不生成文件，成功时静默。
- `emit` 仅向标准输出写入 Go 源码。重定向可保存为 `main.go`。
- `build` 在临时目录编译，默认输出到当前目录的 `server`（服务）或 `program`（命令行）。仅该命令接受 `-o`，可覆盖已有的目标程序。禁止以输入的 `.gr`、外部视图文件或目录为输出。
- `run` 在临时目录构建并前台运行，退出时清理临时目录。分隔符 `--` 后的参数原样传递给程序。后两条命令要求 PATH 中有 Go 1.22+。
- `--lang=en` 为默认值，`--lang=zh` 切换源码诊断。命令用法、系统及 Go 工具链消息保留原文。
- 成功返回 0，源码、文件、构建或服务启动失败返回 1，参数错误返回 2。格式不一致时 `fmt --check` 返回 1。运行的命令行程序正常结束时，gorac run 透传其退出码。

## 定位与错误码

外部视图中的 E046 指向 HTML 文件，另附 `.gr` 的声明路径位置。非法占位符指向开头的 `{{`，未闭合的 HTML 上下文可指向文件结尾。文件读取错误指向 `.gr` 的路径字面量，传值错误仍指向调用点。

诊断写入标准错误。先完成词法扫描，再解析并检查语义，遇到阶段内首个错误即停止。内部偏移从 0 开始，展示行、列从 1 开始，列按 Unicode 码点计算。箭头指向出错词首或 EOF。制表符保留，宽字符可能造成终端显示偏移。

```text
[E006] main.gr:1:5  invalid port number
  1 | app 0 {
    |     ^
```

```text
[E006] main.gr:1:5  无效的端口号
  1 | app 0 {
    |     ^
```

| 编码 | 触发条件 | 修复建议 |
| --- | --- | --- |
| E001 | 未识别字符 | 检查全角符号、分号或尚未支持的运算符 |
| E002 | 字符串在行尾或文件尾未闭合 | 补齐双引号 |
| E003 | 预期闭合花括号、方括号或圆括号 | 检查对象、路由和服务块的嵌套 |
| E004 | 无效字符串转义、意外词或多余输入 | 检查 JSON 转义或移除额外语句 |
| E005 | 缺少必需符号或语法成分 | 按提示补充箭头、字段值等 |
| E006 | 端口不合法 | 使用 1 至 65535 的十进制整数 |
| E007 | 路由路径不合法 | 使用以斜杠开头的双引号路径 |
| E008 | 路由 ret 后缺少可携带响应体的状态码 | 例如使用 200。普通函数返回不适用此检查 |
| E009 | 重复路由 | 合并同方法、同路径的声明 |
| E010 | 对象键重复 | 删除或重命名后一次声明 |
| E011 | 未定义的变量 | 检查声明顺序与可见范围 |
| E012 | 视图重名，或同作用域变量、函数或参数重名 | 修改变量名或改为赋值 |
| E013 | 对不可变变量赋值 | 确需修改时用 let~ 声明 |
| E014 | 赋值或操作数类型不匹配 | 检查初始化类型与运算符 |
| E015 | 除零或模零 | 保证右侧整数非零 |
| E016 | 整数溢出 | 检查 int64 范围和中间结果 |
| E017 | 路由或函数修改全局变量 | 使用局部变量 |
| E018 | 计算超过深度、步数或字符串预算 | 检查递归终止条件与重复拼接 |
| E019 | 条件不是布尔值 | 通过比较表达式得到布尔值 |
| E020 | 存在未返回的路径 | 补上 else 或末尾的 ret |
| E021 | 未定义的函数 | 核对名称及文件级定义 |
| E022 | 实参数量不匹配 | 按定义传递参数 |
| E023 | 语句不可达 | 删除或移动返回后的语句 |
| E024 | 缺少匹配分支 | 补齐 ok 和 err |
| E025 | 匹配分支重复 | 每种分支只保留一个 |
| E026 | 匹配目标不是结果值 | 传入 ok 或 err 构造的值 |
| E027 | 错误消息类型错误 | 给 err 传入字符串 |
| E028 | JSON 响应体类型错误 | 返回对象，或使用 HTML 响应语法 |
| E029 | 对象缺少字段 | 检查字段名和对象来源 |
| E030 | 参数名无效、重复或保留 | 为每个参数使用不同的标识符，避开 json |
| E031 | 路由模式冲突 | 消除等价或无法确定优先级的模式 |
| E032 | 请求字段未声明 | 使用路径中声明的参数名或 json |
| E033 | 遍历目标无效 | 使用数组或通道 |
| E034 | 数组或字符串索引、切片越界 | 检查索引与半开区间边界 |
| E035 | 通道操作的目标类型错误 | 使用 chan() 创建的通道 |
| E036 | 并发操作出现在路由外 | 将操作移入路由 |
| E037 | 捕获外层可变绑定 | 启动前用 let 保存需要的值 |
| E038 | 任务中返回或启动子任务 | 通过通道传递结果，由路由负责返回 |
| E039 | 任务直接读取请求体 | 启动前用 let 读取 req.json |
| E040 | 未声明的命名类型 | 补充 type 声明 |
| E041 | 遗漏字段 | 填写必需字段，缺失值可写 none |
| E042 | 构造字段未声明 | 核对 type 中的字段名 |
| E043 | main 声明了参数 | 改用 args() |
| E044 | 在不合适的位置调用运行时操作 | 检查 HTTP 文件级初始化和命令行专用操作 |
| E045 | HTTP 文件路径不是字符串字面量 | 使用固定路径，命令行工具可使用运行时路径 |
| E046 | HTML 上下文或占位符无效 | 使用 `{{.name}}`，检查引号和属性边界 |
| E047 | HTML 字段和占位符不匹配 | 补上缺失的字段或删除未引用的字段 |
| E048 | 静态目录声明无效 | 使用相对于源文件的子目录字面量，如 `"public/assets"` |
| E049 | 资源无法嵌入 | 检查目录是否存在、是否可读，移除符号链接和非常规文件 |
| E050 | 资源超出总量限制 | 合计不超过 16 MiB 和 4096 个文件 |
| E051 | CORS 来源无效 | 使用带协议的来源字面量，如 `"https://app.example.com"`，去掉路径和末尾斜线 |
| E052 | CORS 来源重复 | 核对大小写和默认端口，保留一条声明 |
| E053 | 引用未定义的命名视图 | 检查引用名，并在 app 前声明对应视图 |
| E054 | 命令行程序声明视图 | 在 HTTP 服务中使用视图，或移除声明 |
| E055 | 外部视图路径非法 | 使用 `views/page.html` 形式的本地相对路径 |
| E056 | 无法读取视图 | 检查文件是否存在、权限、普通文件类型和各级符号链接 |
| E057 | 视图不是有效 UTF-8 | 将文件转换为 UTF-8 |
| E058 | 外部视图合计超过 16 MiB | 缩小模板或移除不需要的声明 |
| E059 | 视图与静态目录重叠 | 将模板移到公开目录外，删除静态资源中指向它的硬链接 |

[消息模板](https://github.com/goralang/Gora/blob/main/internal/diag/diag.go) 是双语文案的唯一实现来源。参见[解析测试](https://github.com/goralang/Gora/blob/main/internal/parser/parser_test.go)和[语义测试](https://github.com/goralang/Gora/blob/main/internal/sema/check_test.go)。
