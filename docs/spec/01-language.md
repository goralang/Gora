# Gora 语言规范 · v0.1.0 修订草案

Gora 面向后端服务，使用简短英文词、无分号语法和显式错误分支。文件扩展名为 `.gr`。第一节规定当前编译器接受的程序，其余章节描述扩展方向。

## 1. 当前可执行子集

```ebnf
program = { binding | function } "app" (number | name) "{" route { route } "}" EOF ;
function = name "(" [ name { "," name } ] ")" "=>" (expr | block) ;
route   = ("GET" | "POST") string [ "(" name ")" ] "=>" block ;
block   = "{" { binding | branch | match | return } "}" ;
branch  = "if" expr block [ "else" (branch | block) ] ;
match   = expr "?" "{" arm arm "}" ;
arm     = ("ok" | "err") "(" name ")" "=>" (return | block) ;
return  = "ret" (expr | number expr) ;
binding = [ "let" [ "~" ] ] name "=" expr ;
object  = "{" [ field { "," field } ] "}" ;
field   = ident ":" expr ;
expr    = sum { ("==" | "!=" | "<" | "<=" | ">" | ">=") sum } ;
sum     = product { ("+" | "-") product } ;
product = unary { ("*" | "/" | "%") unary } ;
unary   = "-" unary | primary { "." ident } ;
primary = "(" expr ")" | name [ "(" [ expr { "," expr } ] ")" ] | number | string
        | "true" | "false" | object | ("ok" | "err") "(" expr ")" ;
name    = ident - ("ok" | "err" | "if" | "else" | "let" | "app" | "ret" | "true" | "false" | "null") ;
ident   = (letter | "_") { letter | digit | "_" } ;
number  = "0" | nonzero { digit } ;
```

- 源码使用 UTF-8，区分大小写。letter 表示 ASCII 英文字母，digit 表示 0 至 9，nonzero 表示 1 至 9。数字为十进制，无符号和前导零。
- 空格、制表符和换行分隔词法单元。字符串外的 `//` 注释延续到行尾。语法表中的分号仅用于结束产生式。
- string 使用 JSON 双引号及转义规则，不能直接跨行。对象键使用不带引号的标识符，可与语法词同名。键不能重复，不允许尾逗号。字段表达式支持字符串、整数和布尔值。
- 文件中恰有一个服务，端口为 1 至 65535 的整数，可直接填写或引用文件级变量。至少声明一条路由。
- 路径为根路径 `/` 或以 `/` 开头的路径。段不能为空。静态段由 ASCII 字母、数字、下划线或连字符组成。参数段写成 `:id`。同一方法下不得重复声明路径。
- 每条路由的所有执行路径均须以 `ret number expr` 返回，表达式须产生对象。JSON 响应状态码取 200 至 599，排除 204、205、304。返回空对象写作 `ret 200 {}`。空对象仍有响应体。

### 变量与表达式

- `let` 声明不可重新赋值的变量，`let~` 允许同类型赋值。初始化时推断类型。引用前必须先声明，同一作用域不能重复声明。
- 文件级语句按顺序执行。每条路由拥有独立作用域，能读取文件级变量，不能给它们赋值。局部同名声明可遮蔽外层变量，初始化表达式先读取外层值。
- 优先级从高到低为括号、一元负号、乘除与取余、加减、比较。二元运算同级左结合。整数使用有符号 64 位，除法向零截断，余数与被除数同号或为零。求值时发生溢出和除零均为编译错误。
- `+` 也可以拼接两个字符串。`==` 和 `!=` 要求两侧类型相同，大小比较仅支持整数。比较结果为布尔值。无隐式类型转换。
- 文件级初始化和不声明请求参数的路由在编译时求值。声明请求参数的路由在每次请求时计算。表达式和条件块嵌套上限为 256 层，函数调用栈最多 128 层。编译时单文件检查与求值合计最多访问 100 万个表达式节点，单文件字符串拼接结果与响应键名、字符串值累计不超过 16 MiB。

[变量和计算示例](../../examples/expressions.gr) · [基础示例](../../examples/main.gr)

```gora
app 8080 {
    GET "/ping" => {
        ret 200 { status: "ok" }
    }
}
```

### 函数与条件分支

- 函数定义写在 `app` 之前。函数名与变量名分别解析，函数可先调用后定义。全局变量按源码顺序初始化，调用函数时只能读取已初始化的全局变量。
- 表达式函数如 `add(a, b) => a + b` 隐式返回表达式。块函数如 `abs(x) => { if x < 0 { ret -x } ret x }` 使用 `ret expr`。可返回整数、字符串、布尔值、对象或结果值。
- 实参从左到右求值。参数不可重名或重新赋值。函数可读取文件级变量，不能修改它们，也不能访问调用者的局部变量。
- 每个条件必须为布尔值。分支引入局部作用域，可以遮蔽外层同名变量或修改外层可变局部变量。`ret` 立即退出整个函数或路由。
- 所有路径必须返回。即使条件恒真，缺少 `else` 的 `if` 后仍需有返回路径。无条件返回后的语句会触发诊断。
- 检查阶段遍历两个分支，检查变量引用、参数数量和已知的类型约束。依赖实参或调用结果的类型在实际求值时检查。未选中的分支不会执行计算。

参见[评分示例](../../examples/functions.gr)。

### 结果值和匹配

```gora
find_user("1") ? {
    ok(user) => ret 200 user
    err(reason) => ret 404 { error: reason }
}
```

- `ok(value)` 和 `err(message)` 各接受一个参数，错误消息必须是字符串。空字符串仍表示失败，成功值可以是零或 `false`。
- `?` 是匹配语句。左侧表达式只求值一次，必须产生结果值。`ok` 和 `err` 分支各写一次，顺序不限。绑定只在所属分支内可见，不可重新赋值。
- 分支可以直接写 `ret` 或使用语句块。只有两个分支都保证返回时，整个匹配才保证返回。未返回的分支执行完后继续下一条语句。
- `let user = { id: "1", name: "Zack" }` 创建扁平对象。`user.name` 读取字段，字段缺失时报错。字段值只支持整数、布尔值和字符串。返回对象的单行函数需写作 `user() => ({ name: "Zack" })`，避免与函数块混淆。
- 对象与结果值均不能直接参与算术或比较。路由可用 `ret 200 user` 返回对象。结果值须先匹配，不能直接写入 JSON。可变绑定保持外层类型，赋新值时允许改变对象字段或成功值类型。

参见[用户查询示例](../../examples/results.gr)。也可使用[动态路由](../../examples/requests.gr)处理不同用户。

### 请求参数与响应

```gora
POST "/hello/:name" (req) => {
    let greeting = req.json.greeting
    ret 200 { message: greeting + ", " + req.name }
}
```

- 路径参数名使用 ident，单条路由内不能重复。`json` 留给请求体。每个参数匹配单段，在请求对象上读作字符串。静态路径优先于可匹配它的通用模式。相同路径可以分别声明 GET 和 POST。
- 请求对象绑定不可变，名称由路由指定，作用域限于该处理块。请求体直到第一次读取 `req.json` 才解析，同一请求内重复读取使用缓存。未执行到的 JSON 读取不会触发校验。
- 请求体须为 UTF-8 编码的单个 JSON 对象，允许空对象和尾部空白。上限为 1 MiB（含空白）。超出返回 413，格式错误、顶层非对象或无法读取指定的 JSON 字段返回 400。
- 可以直接 `ret 200 req.json`，也可将请求 JSON 对象作为响应字段，例如 `ret 201 { received: req.json }`。原样转发支持嵌套数组和对象。逐字段读取支持字符串、布尔值、int64 整数及子对象。数组、null 和非整数数字不能单独取出参与运算。
- 动态类型或算术错误等未能在检查阶段判定的程序错误返回 500。每次请求独立限制函数调用深度 128 层、总调用次数 10 万次，以及字符串拼接和构造响应字段的累计预算 16 MiB。

## 2. 扩展设计 · 词汇与符号

下表列出目标语言的 11 个核心词。已实现 `app`、`let`、`if`、`else`、`ret`、`ok` 和 `err`。

| 词 | 设计语义 |
| --- | --- |
| `app` | 定义服务，允许端口引用编译期可求值的整数绑定 |
| `let` | 默认不可重新赋值。`let~ count = 0` 允许在同一执行上下文重新赋值 |
| `if`、`else` | 条件分支，条件无需外层括号 |
| `loop` | 遍历集合或通道，形如 `loop item in items { ... }` |
| `ret` | 普通函数用 `ret expr`，路由用 `ret status expr`。在分支中沿用外层函数或路由的规则 |
| `go` | 启动并发任务 |
| `ok`、`err` | 构造成功值或字符串错误，也用于匹配相应分支 |
| `type` | 定义复合类型，例如 `type Token { kind, val }` |
| `none` | 表示可选值缺失，区别于错误、零和空字符串 |

`in` 仅在循环头充当上下文关键字。路由方法单独计数，目标支持 `GET`、`POST`、`PUT`、`DELETE`。原稿的 `DEL` 改为 `DELETE`。内置函数名不计入关键词。

| 符号 | 用途 |
| --- | --- |
| `~` | 紧跟 `let` 声明可变绑定 |
| `=>` | 引出路由、函数或匹配分支。`add(a, b) => a + b` 隐式返回表达式 |
| `?` | 对结果值求值一次，要求 `ok` 与 `err` 各出现一次，绑定仅在对应分支可见 |
| `<-` | 发送 `ch <- value` 或接收 `<-ch` |
| `:` | 分隔键值，或标记路由参数段 `:id` |
| `//` | 单行注释 |
| `..` | 切片区间，含起点、不含终点 |

## 3. 扩展设计 · 容器与自举能力

- 数组 `[1, 2]` 与字符串从 0 开始索引。拟按 Unicode 码点定义字符串的 `len`、索引和切片，保持三者单位一致。越界策略待定。
- 字典支持 `user["name"]`。仅在能证明字段存在时使用 `user.name`，动态键缺失的返回类型待定。
- 计划提供 `len`、`push`、`join`、`is_alpha`、`is_digit`、`args`、`read_file`、`write_file`、`exit`、`print`、`chan`。文件操作的失败通过结果值传递。
- 不可变约束首先作用于绑定。通道可以通过不可变绑定收发消息。容器的原地修改和跨任务所有权规则仍需单独设计。

## 4. 扩展设计 · 目标示例（暂不可编译）

```gora
let port = 8080
let log_ch = chan()

go {
    loop msg in log_ch {
        print("log:", msg)
    }
}

find_user(id) => {
    if id == "1" {
        ret ok({ id: "1", name: "Zack", role: "admin" })
    }
    ret err("user not found")
}

app port {
    GET "/ping" => {
        ret 200 { status: "ok" }
    }

    GET "/user/:id" (req) => {
        let res = find_user(req.id)
        res ? {
            ok(u) => {
                log_ch <- "visited: " + u.name
                ret 200 u
            }
            err(e) => ret 404 { error: e }
        }
    }

    POST "/echo" (req) => {
        ret 201 { received: req.json }
    }
}
```
