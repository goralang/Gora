# Gora IR · v1.9.0

独立包的 `ir` 输出使用[模块化调试格式](../MIGRATING.md)，下文的 Go 数据结构仅描述兼容入口。

Gora IR 是语义检查与目标代码生成之间的中间表示。它保留 Gora 的值、作用域、求值顺序和运行时操作。Go、C++17 和 LLVM 后端各自选择变量名、运行时函数、字符串转义和控制流写法。1.x 的默认后端仍为 Go。v2.0.0 将保留前端与 IR 校验边界，只维护从 Gora IR 到 LLVM IR 的生成路径，见[实施方案](llvm.md)。

## 查看一个程序

在仓库根目录执行以下命令。输出 JSON 只需引导编译器，无需安装目标工具链。

```sh
go build -o bin/gorac ./cmd/gorac
./bin/gorac ir examples/modules.gr
```

入口的 `print(helper.twice(21))` 对应一条 `print` 语句。它的第一个参数是下面这段指令序列。

```json
[
  {"Op":"int","At":66,"Text":"21"},
  {"Op":"call","At":60,"N":1,"Text":"twice","Module":1}
]
```

先把整数 21 压栈，再取出一个参数调用模块 1 的 `twice`。模块表把 1 映射到 `lib/helper.gr`。生成器无需查找 `helper` 别名。函数体用两条 `load` 和一条 `binary` 计算 `n+n`。入口末尾补全 `return none`。

`Version` 当前为 1，与编译器版本分别演进。JSON 供调试和同版回归使用，字段和编号可随实现变化。命令只接受 `.gr` 输入。输出可能包含字符串常量、模板内容和整个静态目录的公开文件，分享前请检查内容。

## 前后端边界

```text
.gr → 加载与解析 → 名称和类型检查、静态求值 → Gora IR → 校验
                                                        ├─ ir → JSON
                                                        ├─ Go → Go 工具链
                                                        ├─ C++17 → 系统 C++ 工具链
                                                        └─ LLVM IR → Clang 与系统链接器
```

Go 版由 `internal/lower.Program` 把检查结果转换为 `internal/ir.Program`，返回前运行 `Verify`。只有转换层读取检查后的语法树。驱动保留输入文件信息，用于诊断定位、监听和防止覆盖源文件。`codegen.Generate`、`codegen.GenerateDev`、`native.Generate` 和 `llvm.Generate` 只接收 IR。`check` 在校验后结束，原生与 LLVM 模式还用 `Walk` 检查运行时操作的支持情况。

| 内容 | 约定 |
| --- | --- |
| 模块与符号 | 入口编号为 0，依赖按稳定后序排列。调用由模块编号和声明名确定。`At` 为加载器统一源码空间中的 UTF-8 字节偏移。 |
| 绑定与写入 | `Slot` 是程序内唯一的正整数。声明右侧先求值，再创建新绑定。`let` 只读，`var` 可写。`set`、`store`、`append` 分别表示重新赋值、按键更新和追加。值遵循语言的快照规则。 |
| 表达式 | 每个 `Expr` 从空栈开始。`Step.N` 省略时为 0。每步取栈顶 N 个值，按来源顺序使用，压入一个结果。整个表达式恰好留下一个值。`Fold` 允许后端用自己的值类型遍历。 |
| 常量与访问 | 整数用十进制文本无损保存至 int64 边界，字符串已解码。`index` 与 `slice` 分开，切片的 `Text` 取空串、`lo`、`hi` 或 `both`，区分省略边界与显式零。 |
| 类型与结果 | 动态值保留运行时检查。记录定义有规范类型身份，`record` 统一位置与具名构造，字段按实参求值顺序携带类型。`typed_err` 仅出现在标注结果的直接返回，普通 `err` 要求字符串。 |
| 语句与控制流 | 参数从左到右求值。`if` 和 `match` 各有两个子块。`match` 的 `Body` 和 `Else` 分别接收成功值和错误值。`loop` 可能执行零次。`return`、`exit`、`respond` 和 `render` 终止当前路径。 |
| 请求内任务 | `spawn` 带任务体。`chan`、`receive`、`send` 和 `close` 要求并发请求上下文。发送时取快照，任务禁止捕获请求内的可变绑定。 |
| 服务数据 | 已求值路由只保存状态、媒体类型和响应体。动态路由保留请求槽位、处理块和页面编号。两套运行时共用已校验的路由模式、模板模式与字段约束。资源原始字节在 JSON 中用 Base64 表示。 |

语义检查处理源程序错误，IR 校验处理编译器内部的不一致，包括操作数不足、槽位越界、错误的调用参数数量、声明与构造字段不符、悬空页面引用和缺失返回。IR 校验不承担外部输入解析或完整的语言类型检查。

## Gora 版自举

[自举编译器](../../examples/gorac.gr)按模块生成 IR。`compiler/expr.gr` 解析操作与类型，`compiler/body.gr` 生成模块和语句，`compiler/fold.gr` 计算静态响应。`compiler/ir.gr` 定义指令并检查表达式栈和语句块边界。`compiler/emit.gr`、`compiler/native.gr`、`compiler/site.gr` 和 `compiler/llvm.gr` 负责目标代码生成。

两个实现共享求值和作用域语义，内存布局各自独立。Gora 版以名称和词法深度定位绑定，用显式结束指令表示嵌套块，避免让源码嵌套层数消耗同等的容器深度。大页面与静态目录通过 `compiler/resources.gr` 按需读取并检查，避免把扩展后的 Base64 整体写入模块字典。`gorac-gr` 仍提供 `check` 和 `emit`，JSON 导出由 Go 版 `gorac ir` 提供。

## 生成 LLVM IR

[LLVM 原型](../guides/llvm.md)使用 `Walk` 先检查能力，再用 `Fold` 将表达式结果映射到常量和 SSA 值。运行时用两个 64 位整数字段保存类型标签与载荷。函数内部按值传参，调用转移参数所有权，返回转移结果所有权。读取槽位时增加堆值引用计数，覆盖、消费和退出函数时释放引用。数组与字典只在独占时原地修改，共享时复制后写入。

- 函数入口为每个槽位分配一次空间。分支使用条件跳转和合流块，循环使用 `phi` 传递索引。循环持有独立的数组引用，提前返回也经过统一清理块。
- 加减乘使用带溢出标记的 LLVM 内建操作。除法与余数在执行 `sdiv` 或 `srem` 之前处理零除数和最小整数除以负一的情况。
- 两个编译器共用 `internal/llvm/runtime.ll` 和 `internal/llvm/values.ll`，平台入口、文件、网络和线程接口按系统拼接 `posix.ll`、`darwin.ll` 或 `windows.ll`。Clang 负责目标数据布局、优化、生成目标文件和链接。编译器本身无需链接 LLVM C++ 库。

## 验证

```sh
go test ./internal/ir ./internal/lower ./internal/native ./cmd/gorac
python3 scripts/check.py --race --native-backend full
python3 scripts/package.py --native --bootstrap
```

`TestStandaloneProgram` 对模块、通道、站点和编译器自身做 JSON 往返，交换两个后端的生成顺序，核对各自源码逐字节一致且输入保持不变。归档测试分别验证 Go 与原生三代自举，检查第三代复编、诊断、示例与边界行为。
