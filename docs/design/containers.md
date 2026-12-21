# v0.7.0 容器与文件处理

> 这是 v0.7.0 的设计记录。现行示例见[模块与容器](../guides/modules.md)，LLVM 迁移进度见[开发计划](../../ROADMAP.md)。

**v0.7.0 已实现 P0、P1 和 P2。** 上一版 [v0.6.0](https://github.com/goralang/Gora/blob/v0.6.0/docs/spec/01-language.md) 支持一维只读数组、`push` 和整文件读写。本版增加 `std/dict`、嵌套容器、局部数组更新和 `std/fs`。

## 用一份真实输入验收

[多文件类型索引工具](../../examples/symbols/main.gr)读取一份源文件，把类型名和字段名按声明顺序写到索引文件中。输入直接使用[定位工具的 model.gr](../../examples/positions/model.gr)，便于在仓库和发布包里复现。

```sh
# 在发布包解压目录执行，成功时替换 index.txt
./gorac run examples/symbols/main.gr -- examples/positions/model.gr index.txt
```

预期退出码为 0，`index.txt` 使用 UTF-8，名称之间一个空格，每行以 LF 结束。

```text
Span start end line column
Token text span
Diagnostic code text span
```

- 只识别形如 `pub type Token { text: string, span: Span }` 的单行声明。`pub` 可省略，类型名、字段名和字段类型都用 ASCII 标识符，忽略空行和整行 `//` 注释。不支持函数和导入语句，不检查类型引用。
- 类型名在文件内唯一，字段名在各自类型内唯一。把第一行复制到第四行，应报告 `duplicate type Span 4 10`，先前的 `index.txt` 保持原样。未知语法也要在首次出错处停止，行列从 1 开始，列按 Unicode 码点计。
- 参数数量错误退出 2。输入、解析、查重或写入失败退出 1。空文件成功生成空索引。分离命令行入口、声明解析和节点定义，完整读入并验证后再写文件。

## P0 已实现 · 最小符号表

在发布包解压目录运行 `./gorac run examples/dict.gr`。[示例](../../examples/dict.gr)把类型名映射到声明行号，验证覆盖、快照、缺键和显式空值。

```gora
import dict "std/dict"

main() => {
    let~ lines = dict.new()
    lines["Token"] = 2
    let saved = lines
    lines["Span"] = none
    lines["Token"] = 4
    print(saved["Token"], lines["Token"], join(dict.keys(lines), ","))
    print(dict.has(lines, "Span"), dict.has(lines, "Other"), lines["Other"] == none)
}
```

标准输出应为以下两行。

```text
2 4 Token,Span
true false true
```

| 操作 | 首版约定 |
| --- | --- |
| `dict.new()` | 每次创建独立空字典。P0 支持标量和 `none`，P1 增加数组、字典和命名记录 |
| `lines[key] = value` | 键必须是字符串，允许空串，区分大小写。首次写入插入，覆盖保留原位置 |
| `lines[key]` 和 `dict.has(lines, key)` | 缺键读取返回 `none`。只有已写入的键才返回 `true`，即使它的值是 `none` |
| `dict.keys(lines)` | 返回按首次插入顺序排列的字符串数组快照。使用 `loop key in dict.keys(lines)` 遍历 |

字典复用[标准模块加载](modules.md)和方括号读取语法，写入只允许在当前执行上下文内对局部 `let~` 变量执行。键和值各求值一次，先键后值。字典独立于记录和请求 JSON，不能借此修改记录字段或请求体。删除、非字符串键、字典字面量和直接遍历字典留待后续需求验证。

运行 `go test ./internal/... ./cmd/gorac` 验证解析、格式化、检查和生成程序。HTTP 测试将相同的查表函数分别用于静态路由和从路径取键的动态路由，逐字节比较响应，并测试通道快照、非法写入和预算超限。

## P1 已实现 · 用节点表表示声明树

允许数组和字典保存数组、字典及命名记录。命名记录保留[原模块中的类型身份](modules.md)，不因放入容器而退化为匿名对象。继续禁止递归类型声明。第一步只支持逐层读取，更新内层值需先取到局部可变绑定，修改后再写回父容器。

```gora
type Node { kind: string, name: string }

main() => {
    let nodes = [Node("type", "Token"), Node("field", "text"), Node("field", "span")]
    let children = [[1, 2], [], []]
    loop i in children[0] {
        print(nodes[i].name)
    }
}
```

预期依次打印 `text` 和 `span`。在发布包解压目录运行 `./gorac run examples/tree.gr`，可验证[跨模块版本](../../examples/tree.gr)能按节点编号拼出 `Token text span`。在完整工具中，字典把类型名映射到根节点编号，`children[i]` 保存第 i 个节点的直接子节点编号。输出时按根节点插入顺序和字段源码顺序遍历。另测空子表、跨模块节点、数组中的字典、字典中的数组，以及相同字段名出现在不同类型中的情况。

## P1 已实现 · 更新数组与追加输出

```gora
main() => {
    let~ names = ["Token"]
    let saved = names
    let head = names[..1]
    names[0] = "Span"
    names[] = "Diagnostic"
    print(saved[0], head[0], join(names, " "))
}
```

预期输出 `Token Token Span Diagnostic`。`names[i] = x` 只替换已有元素，负数和等于长度的下标均越界。`names[] = x` 只作追加语句，空数组也可追加。`push(names, x)` 继续返回新数组。

写入数组或字典时，只改变目标绑定。赋值、传参、切片、取键和循环开始时取得的值都保留原内容。测试在遍历期间向原数组追加，循环应只访问最初的元素。[v0.6.0 的 `push`](https://github.com/goralang/Gora/blob/v0.6.0/internal/value/value.go) 每次分配新数组并复制已有元素，连续追加 N 项需要复制 N × (N − 1) / 2 个旧元素。新追加语句复用原数组的尾部空间，容量不足时按倍数扩容。其他绑定得到容量截到长度的切片，确保追加时不会覆盖彼此。替换已有元素会复制整个数组。在大循环中构造输出优先用追加。

### 整数追加基线

两份命令行程序都用 `loop ch in split(args()[0], "")` 遍历 N 个 ASCII 字符，每轮执行 `xs[] = 1` 或 `xs = push(xs, 1)`，最后打印长度和首尾元素。使用 Linux amd64、Go 1.27.5 和 v0.7.0-dev，先 `gorac build`，再各运行五次。耗时为含进程启动的中位数，内存为 `/usr/bin/time` 记录的五次最大 RSS。数值只供本机对照。

| N | 追加耗时 | 循环 push 耗时 | 追加峰值（KiB） | 循环 push 峰值（KiB） | 追加复制的旧元素数 |
| --- | --- | --- | --- | --- | --- |
| 1,024 | 2.15 ms | 6.11 ms | 6,448 | 11,304 | 1,023 |
| 2,048 | 2.20 ms | 15.08 ms | 6,448 | 11,920 | 2,047 |
| 4,096 | 2.51 ms | 58.60 ms | 6,704 | 12,116 | 4,095 |

运行 `go test ./internal/value -run TestArraySnapshotsAndGrowth -v` 可复核复制量。测试通过底层数组首地址的变化统计搬移的旧元素。下节列出完整工具的测量结果。

## P2 已实现 · 按行读写与交付

[入口](../../examples/symbols/main.gr)用 `fs.read_lines` 读入各行。[解析模块](../../examples/symbols/parse.gr)识别声明并产生[类型和字段节点](../../examples/symbols/model.gr)。入口把类型名映射到根节点编号，将直接子节点编号放入嵌套数组。所有声明通过检查后，按字段顺序用 `join` 生成每一行，追加到输出数组，最后调用一次 `fs.write_lines`。

沿用[文件操作](../spec/01-language.md)的结果匹配、普通文件和每文件 16 MiB 限制。首批 `std/fs` 接口只面向命令行程序，运行时按进程工作目录解析相对路径。`check` 和 `emit` 不执行程序中的文件操作。服务程序从导入的库间接调用这两个接口时也会在检查阶段报 E044。保留 `read_file`、`write_file` 及 HTTP 路径限制。

| 接口 | 成功结果 | 边界测试 |
| --- | --- | --- |
| `fs.read_lines(path)` | `ok(lines)`，按 LF 或 CRLF 分行，去掉行尾分隔符 | 空文件得到 `[]`，`"a\n\n"` 得到 `["a", ""]`，末行无换行也保留。非法 UTF-8 和超限文件返回 `err(message)` |
| `fs.write_lines(path, lines)` | 逐个写出字符串并补 LF，成功返回 `ok(none)` | 换行也计入字节数。非字符串元素、超限及写入失败均返回 `err(message)`，清理临时文件，保留旧目标 |

读取时另设行数上限并在分配前检查，防止大量短行耗尽内存。65,536 行可以读取，65,537 行返回 `err`。写入复用同目录临时文件和关闭后重命名的流程。流式句柄、目录遍历和追加写文件暂不排期。

### 类型索引性能基线

使用 Linux amd64、Go 1.27.5 和 v0.7.0-dev。用 `gorac build examples/symbols/main.gr -o symbols` 预编译。第一组使用原始 `model.gr`，其余输入每行写 `pub type T0 { start: int, end: int, line: int, column: int }`，名称编号从 0 递增，行尾用 LF。

每组执行五次 `./symbols input.gr index.txt`，每次都逐字节核对输出。耗时包含进程启动、解析、构建声明树和替换索引文件，记录中位数。内存取 `/usr/bin/time` 记录的五次最大 RSS。结果用于本机回归对照。

| 声明数 | 输入字节 | 输出字节 | 耗时 | 峰值内存（KiB） |
| --- | --- | --- | --- | --- |
| 3 | 170 | 69 | 2.23 ms | 6,468 |
| 1,024 | 64,426 | 27,562 | 44.21 ms | 14,584 |
| 2,048 | 129,962 | 56,234 | 79.10 ms | 19,396 |
| 4,096 | 261,034 | 113,578 | 188.59 ms | 28,828 |

文件接口的行数和字节上限只约束读写。示例逐码点扫描输入，仍受每次程序运行 100 万次迭代器调用的限制。较长的声明或较多的字段可能先触发该限制。

## 合并和发布前的检查

- **兼容性**。用 v0.6.0 复核 `let~ a = [1, 2]`、`let saved = a`、`a = push(a, 3)` 后 `print(len(saved), len(a), saved[0])` 输出 `2 3 1`。`[[1]]` 在 v0.6.0 触发 E014，P1 后可读出内层整数。保留请求 JSON 字段、模板列表和通道捕获的原有约束。
- **诊断**。沿用 E013（写不可变绑定）、E014（键或下标类型不符）、E017（修改全局）、E034（越界）和 E037（任务捕获可变绑定）。能静态确定的错误定位到源文件中的操作。运行时才确定的非法索引操作使 CLI 退出 1、HTTP 返回 500。
- **资源**。编译期和请求期各自沿用现有的累计预算，计入键、容器元素和输出展开的内容。容器嵌套最多 64 层，测试 64 和 65 层，以及重复嵌入同一子树的情况。超限时编译期报 E018，运行时可控失败，不能溢出或发生 Go 崩溃。
- **性能**。先核对真实输入，再生成 1,024、2,048、4,096 个名称各异、字段数相同的声明。同机用 `gorac build` 预编译，分别测索引工具和只追加整数的独立程序。后者对比循环 `push` 与 `xs[] = x`，各运行五次，记录环境、耗时中位数、峰值内存和复制元素数。用测试计数器统计扩容和写时复制移动的旧元素。无共享快照时，追加 N 项的总复制量应随 N 线性增长。耗时与内存用于比较，不设跨机器的绝对门槛。
- **分发**。在 `scripts/example_files.py` 登记工具入口及依赖。运行 `python3 scripts/check.py`，解压发布包后离线重跑成功和失败样例，逐字节核对索引并确认没有遗留临时文件。按[自举方案](bootstrap.md)保留样例和测量方法供 v0.8.0 使用。
