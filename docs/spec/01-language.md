# Gora 语言规范 · 2.10

Gora 面向后端服务和命令行工具，使用简短英文词、无分号语法和显式错误分支。文件扩展名为 `.gr`。初学者可先读[语法教程](../SYNTAX.md)。第一节说明可执行语法与运行时限制，第二节汇总词汇与符号。示例见[运行指南](../EXAMPLES.md)。编译与链接见 [LLVM 工具链](../guides/llvm.md)。

## 语法速查

| 需求 | 最小写法 |
| --- | --- |
| 入口、导入、导出 | `main() => { print("hi") }` · `import m "lib/m.gr"` · `pub twice(n) => n + n` |
| 值、绑定与修改 | `let x = none` · `let~ n = 0` · `n = n + 1` |
| 记录、数组与切片 | `type Item { n: int }` · `Item(1).n` · `[2, 3][0]` · `s[1..]` |
| 流程控制 | `if ready { ret 1 } else { ret 0 }` · `loop x in xs { print(x) }` |
| 处理失败 | `f() ? { ok(x) => ret x err(e) => ret 0 }` · 有结果标注时可用 `let x = f()?` |
| 服务 | `app 8080 { GET "/" => { ret 200 { ready: true } } }` |

**运算符从高到低**。用括号显式分组。二元运算同级左结合，比较运算同级。`a < -1` 中保留空格，否则 `<-` 会被读作通道操作。

| 顺序 | 符号 | 示例 |
| --- | --- | --- |
| 1 | 调用、字段、索引、切片 | `len(xs[0])` |
| 2 | `!`、负号、`<-` | `!ready`、`-n`、`<-ch` |
| 3 | `*`、`/`、`%` | `7 / 2` 得 3 |
| 4 | `+`、`-` | `1 + 2 * 3` 得 7 |
| 5 | `==`、`!=`、`<`、`<=`、`>`、`>=` | `n + 1 > 3` |
| 6 | `&&` | 左侧为假时跳过右侧 |
| 7 | `\|\|` | 左侧为真时跳过右侧 |

`=` 用于语句，`?` 用于结果匹配与[局部错误传播](#局部绑定与错误传播)。查[函数签名](03-api.md)或继续看完整文法。

## 1. 当前可执行子集

2.1 新增短路运算、`std/num` 和局部绑定错误传播。使用已发布的 v2.0.0 时请继续使用嵌套条件与显式结果匹配。

```ebnf
program = { importDecl } { binding | function | typeDecl | viewDecl } [ service ] EOF ;
library = { importDecl } { [ "pub" ] ( function | typeDecl ) } EOF ;
importDecl = "import" name string ;
viewDecl = ( "view" name [ "layout" name ] | "layout" name | "component" name ) "=>" [ "file" ] string ;
typeDecl = "type" name "{" typeField { "," typeField } "}" ;
typeField = ident [ ":" valueType ] ;
typeName = [ name "." ] name ;
fieldType = "int" | "float" | "string" | "bool" | typeName ;
valueType = fieldType | "[" fieldType "]" ;
resultType = "result" "[" valueType "," ( "string" | typeName ) "]" ;
service = "app" (number | name) "{" { cors } (route | mount) { route | mount | cors } "}" ;
cors    = "cors" string ;
mount   = "static" string "=>" string ;
function = name "(" [ parameter { "," parameter } ] ")" [ ":" (valueType | resultType) ] "=>" (expr | block) ;
parameter = name [ ":" valueType ] ;
route   = ("GET" | "POST") string [ "(" name ")" ] "=>" block ;
block   = "{" { binding | propagate | indexedWrite | branch | match | return | loop | jump | task | send | close | effect } "}" ;
indexedWrite = name "[" [ expr ] "]" "=" expr ;
jump    = "break" | "continue" ;
loop    = "loop" name [ "," name ] "in" expr block ;
effect  = "print" "(" [ expr { "," expr } ] ")" | "exit" "(" expr ")" ;
task    = "go" block ;
send    = name "<-" expr ;
close   = "close" "(" expr ")" ;
branch  = "if" expr block [ "else" (branch | block) ] ;
match   = expr "?" "{" arm arm "}" ;
arm     = ("ok" | "err") "(" name ")" "=>" (return | block) ;
return  = "ret" (expr | number (expr | page)) ;
page    = ("html" string | "view" name) [ "," object ] ;
binding = [ "let" [ "~" ] ] name "=" expr ;
propagate = "let" [ "~" ] name "=" expr "?" ;
object  = "{" [ field { "," field } ] "}" ;
field   = ident ":" expr ;
expr    = conjunction { "||" conjunction } ;
conjunction = comparison { "&&" comparison } ;
comparison = sum { ("==" | "!=" | "<" | "<=" | ">" | ">=") sum } ;
sum     = product { ("+" | "-") product } ;
product = unary { ("*" | "/" | "%") unary } ;
unary   = ("!" | "-" | "<-") unary | primary { "." ident | "[" (expr | [ expr ] ".." [ expr ]) "]" } ;
primary = "(" expr ")" | name [ "(" [ expr { "," expr } ] ")" ] | number | floating | string
        | name "." name "(" [ expr { "," expr } ] ")"
        | "[" [ expr { "," expr } ] "]" | "chan" "(" ")"
        | "true" | "false" | "none" | object | typeName object | ("ok" | "err" | "len") "(" expr ")" ;
name    = ident - ("type" | "none" | "print" | "exit" | "loop" | "go" | "chan" | "close" | "len" | "ok" | "err" | "if" | "else" | "let" | "app" | "ret" | "true" | "false" | "null") ;
ident   = (letter | "_") { letter | digit | "_" } ;
number  = "0" | nonzero { digit } ;
floating = number ( "." digit { digit } [ exponent ] | exponent ) ;
exponent = ( "e" | "E" ) [ "+" | "-" ] digit { digit } ;
```

- 源码使用 UTF-8，区分大小写。letter 表示 ASCII 英文字母，digit 表示 0 至 9，nonzero 表示 1 至 9。数字为十进制，无符号和前导零。
- 空格、制表符和换行分隔词法单元。字符串外的 `//` 注释延续到行尾。语法表中的分号仅用于结束产生式。
- string 使用 JSON 双引号及转义规则，不能直接跨行。对象键使用不带引号的标识符，可与语法词同名。键不能重复，不允许尾逗号。字段表达式支持字符串、整数、浮点数、布尔值、none 和一维数组。
- 入口文件必须声明一个服务或无参数的命令行函数 `main()`。存在 `app` 时使用服务入口。服务端口为 1 至 65535 的整数，可直接填写或引用文件级变量。至少声明一条路由或静态资源挂载。
- 路径为根路径 `/` 或以 `/` 开头的路径。段不能为空。静态段由 ASCII 字母、数字、下划线或连字符组成。参数段写成 `:id`。同一方法下不得重复声明路径。
- 每条路由的所有执行路径均须返回 HTTP 响应。状态码取 200 至 599，排除 204、205、304。默认的 `ret number expr` 要求表达式产生 JSON 对象，例如 `ret 200 {}`。

### 本地模块

[入口](../../examples/modules.gr)通过 `import helper "lib/helper.gr"` 导入[库](../../examples/lib/helper.gr)。库声明 `pub twice(n) => n + n`，入口调用 `helper.twice(21)` 得到 `42`。服务和命令行入口都可导入库。

- 导入写在其他声明之前，别名只在当前文件有效。别名不能重复或与文件级声明同名。局部变量和参数可以遮蔽别名，`x.name` 仍按值的字段读取。`import` 和 `pub` 仅在声明位置有特殊含义，旧的 `import(x)`、`pub(x)` 和 `let import = 41` 继续可用。
- 库可导入其他库并定义函数和命名类型。声明默认私有，直接导入者通过别名访问 `pub` 函数和 `pub type`。库不能声明 `app`、`main`、全局变量或视图，也不能直接引用入口中的声明。
- [类型库](../../examples/lib/model.gr)公开 `Span` 后，调用方可写 `m.Span(0, 7)` 或 `m.Span { start: 0, end: 7 }`。字段类型和 `result` 的两个分支都能引用导入的类型。公开类型的字段标注和公开函数的参数与返回签名不能引用私有类型。私有声明可以使用本文件的私有类型。
- 类型由定义文件和类型名共同确定。[扫描模块](../../examples/lib/scan.gr)中的 `m.Token` 和[入口](../../examples/words.gr)中的 `model.Token` 指向同一个定义，可以直接转发结果。把定义复制到另一个文件会产生不同类型，即使名称和所有字段都相同。
- 本地导入路径为固定字符串，使用 `/` 和 `.gr` 后缀，相对写下该导入的文件解析。`.` 与 `..` 规范化后必须留在入口目录内。在[项目](../guides/projects.md)中，本地路径以项目为界，第三方依赖的相对导入只能指向该包内已锁定的文件。路径大小写要与磁盘一致。禁止绝对路径、反斜杠、冒号、空路径段、控制字符和符号链接。`std/` 前缀用于标准库导入。
- 2.2 新增 `import m "pkg/名称"`，省略 `.gr`。名称引用项目本身或当前包声明的直接依赖，公开声明与可见性规则不变。带 `.gr` 的相对路径继续按本地文件解析。
- 同一文件不得重复导入同一路径。不同文件可以共享依赖，按规范路径去重。禁止循环导入。一条路径最多经过 32 次本地导入。入口以外最多 128 个文件，合计不超过 8 MiB。

### 文本标准库

在声明前写 `import text "std/text"`。`text` 是当前文件选择的别名。标准库随 gorac 分发，无需下载或安装。标准库路径不带 `.gr` 后缀，不从本地目录或网络查找，不计入本地依赖文件数、深度或字节数。

```gora
import text "std/text"

main() => {
    let s = "中😀"
    print(text.byte_len(s), text.rune_count(s))
    print(join(text.split(s, ""), "|"))
}
```

程序依次输出 `7 2` 和 `中|😀`。

| 调用 | 参数与结果 |
| --- | --- |
| `text.byte_len(s)` | 接受一个字符串，返回 UTF-8 字节数 |
| `text.byte_slice(s, start, end)` | 两个整数表示从 0 开始的 UTF-8 字节范围 `[start, end)`，返回该区间的原文 |
| `text.rune_count(s)` | 接受一个字符串，返回 Unicode 码点数。组合字符按各自的码点计数。数组长度仍用 `len(items)` |
| `text.split(s, sep)` | 接受两个字符串，返回字符串数组。空分隔符按码点拆分，`text.split("", "")` 返回空数组 |

`text.byte_slice("中😀", 3, 7)` 返回 `"😀"`。要求 `0 ≤ start ≤ end ≤ text.byte_len(s)`，两端均须位于码点边界。允许在文件末尾取空串。越界、逆序或切开码点时，编译期求值报 E034，运行时命令行程序退出 1、HTTP 请求返回 500。普通字符串下标和切片仍按码点计算。应用示例见[词法器](../../examples/gorafmt/lexer.gr)。

`byte_len`、`len` 和 `split` 的旧用法保持不变。`rune_count` 和 `byte_slice` 仍可作为用户声明的名称。同名函数或构造器不会改变 `text.byte_len` 等标准库调用。静态检查和运行时使用相同的参数约束，拆分产生的数组计入现有资源预算。实际用法见[多文件扫描模块](../../examples/positions/scan.gr)。

### 十进制整数转换

使用 `import num "std/num"`。命令行、静态路由与动态请求使用相同的转换规则。

| 调用 | 结果 |
| --- | --- |
| `num.parse_int(text)` | 返回 `result[int, string]`。接受一个可选的 ASCII 正负号和至少一位 ASCII 数字。允许前导零，`"-0"` 得到 `ok(0)` |
| `num.format_int(value)` | 将有符号 64 位整数转换为十进制字符串。零写作 `"0"`，负数带负号，其余不带符号或前导零 |

解析覆盖 −9223372036854775808 至 9223372036854775807。空串、单独的符号、空白、小数点、进制前缀、分隔符、非 ASCII 数字和内嵌零字节都返回 `err("invalid integer")`。格式合法但超出范围时返回 `err("integer overflow")`。若业务允许两端空白，显式调用 `trim`。源码中的十进制字面量仍沿用原规则。

### 浮点数

2.3 版支持有限的 IEEE 754 binary64。`7 / 2` 得整数 `3`，`7.0 / 2.0` 得浮点数 `3.5`。`1e3`、`1.25E-2` 也属于 `float`。小数点两侧和指数部分都必须有数字，整数部分除单个 `0` 外不可有前导零。`xs[1..3]` 仍是切片。

- 两个 `float` 可用 `+`、`-`、`*`、`/` 和六种比较。负号保留零的符号。`0.0 == -0.0` 为真。`%` 仅适用于整数。整数和浮点数之间没有隐式转换。
- 十进制输入和每一步运算就近舍入，中点取偶。`0.1 + 0.2` 得 `0.30000000000000004`。保留次正规数，`5e-324` 是最小正值的最短写法。字面量溢出或非零舍入到零报 E098。
- 除以正负零、结果溢出或非零结果舍入到零时，静态求值报 E015 或 E098，运行时报 R003。短路跳过的运算不执行。要自行处理失败可用 [`num.checked_float`](03-api.md#浮点转换)。
- `num.to_float` 和 `num.to_int` 只接受精确转换。`num.parse_float("9007199254740993")` 舍入到 `9007199254740992.0`，而 `num.to_float(9007199254740993)` 返回错误。处理编号或金额时要考虑这种差别。

```gora
import num "std/num"

half(n: int): result[float, string] => {
    let x = num.to_float(n)?
    ret ok(x / 2.0)
}

main() => {
    half(7) ? {
        ok(x) => { print(num.format_float(x)) }
        err(reason) => { print(reason) }
    }
}
```

上例输出 `3.5`。JSON 解码继续区分 `int` 与保留原文的 `number`，详见[数据编码](03-api.md#数据编码)。

### 字典与索引赋值

在文件开头导入 `import dict "std/dict"`。`dict` 是本文件选择的别名。`new`、`has`、`keys` 和 `get_or` 仍可用作普通函数名。[完整示例](../../examples/dict.gr)用类型名查找声明行号。

| 写法 | 行为 |
| --- | --- |
| `let~ lines = dict.new()` | 创建独立的空字典，键为区分大小写的字符串，允许空串 |
| `lines[key] = value` | 先求键再求值，各一次。可写入整数、浮点数、字符串、布尔值、`none`、数组、字典或命名记录。覆盖可改变值的类型，保留键的位置 |
| `lines[key]` | 读取对应的值，缺键返回 `none` |
| `dict.has(lines, key)` | 判断键是否存在。显式写入 `none` 后仍返回 `true` |
| `dict.get_or(lines, key, fallback)` | 2.9 起，键存在时取原值，缺键时返回已求值的 `fallback`。参见[缺键与空值](03-api.md#字典的缺键与空值) |
| `len(lines)` | 2.9 起，返回不同键的个数。覆盖不增加数量 |
| `loop key, value in lines` | 2.9 起，按首次插入顺序[遍历键值对](#遍历字典)，`key` 是字符串 |
| `dict.keys(lines)` | 返回按首次插入顺序排列的字符串数组快照。用 `loop key in dict.keys(lines)` 遍历 |

索引赋值只允许写入当前执行上下文中的局部 `let~` 字典或数组。不能修改函数参数、全局变量或任务外层的可变绑定。可用 `let~ local = input` 创建局部副本。写入不影响先前绑定的值、结果载荷、已发送到通道的值或已取得的键列表。

字典不支持点号取字段、切片、删除或单变量直接遍历。记录、匿名对象和请求 JSON 对象不能通过索引写入。字典不能作为 JSON 响应、响应字段或响应数组中的元素。可将查到的标量或键列表放入响应。

编译期和 HTTP 请求的 16 MiB 累计预算包含字典写入。每次写入计 48 字节，另加键的 UTF-8 字节数及值的展开开销。复制共享存储时每个已有条目再计 48 字节。取键按普通字符串数组计费。可静态确定的类型错误报 E014，运行期非法读写使 CLI 退出 1 或 HTTP 返回 500。

### 跨域访问（CORS）

```gora
app 8080 {
    cors "http://localhost:5173"
    cors "https://app.example.com"

    POST "/api/echo" (req) => {
        ret 200 { received: req.json }
    }
}
```

- 不声明 `cors` 时，生成的服务不添加跨域许可头。每条声明允许一个来源，作用于整个服务，包括 HTML、JSON、静态资源和错误响应。声明顺序不影响作用范围。
- 来源是 HTTP 或 HTTPS 的字符串字面量，由协议、主机和可选端口组成。使用 ASCII 域名、标准 IPv4 或方括号内的 IPv6 地址，端口范围为 1 至 65535。不允许通配符、`null`、用户凭据、路径（包括末尾的 `/`）、查询参数或片段。编译器将协议和主机名转成小写，移除 HTTP 的 80 端口及 HTTPS 的 443 端口，拒绝规范化后重复的来源。
- 普通请求照常执行。仅当唯一的 `Origin` 与允许列表中的值完全相同时，响应才带有该值的 `Access-Control-Allow-Origin`。协议、主机或端口不同就视为不同来源。服务不发送 `Access-Control-Allow-Credentials`。
- 同时带有 `Origin` 和 `Access-Control-Request-Method` 的 OPTIONS 请求触发预检。来源必须获准，目标方法必须匹配已注册的 GET、HEAD 或 POST 路由，`Access-Control-Request-Headers` 可省略或仅列出 `Content-Type`（不区分大小写）。未开放 `Authorization` 或其他自定义请求头。
- 预检成功返回 204，许可头列出对应来源、请求方法及获准的请求头。失败返回 403，不带许可头。预检不执行路由，也不检查挂载目录中某个文件是否存在。普通 OPTIONS 仍由路由器处理。

[CORS](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS) 控制浏览器能否让跨域页面读取响应。请求仍可能到达服务并产生副作用，需要保护的接口应单独检查身份和权限。

### 静态资源

```gora
app 8080 {
    static "/assets" => "public/assets"
}
```

- `static` 在 `app` 内声明目录挂载。左侧为非根 URL 前缀，右侧为相对于源文件所在目录的子目录。两侧均为字符串字面量，路径段只允许 ASCII 字母、数字、下划线和连字符，以 `/` 分隔，末尾不加斜线。资源文件本身可包含扩展名、空格和中文。
- `check`、`emit`、`build`、`run` 和 `dev` 递归读取目录。只放入可以公开的资源，文件内容会进入生成代码和可执行文件。跳过以点开头的文件和目录，拒绝符号链接及其他非常规文件。所有挂载合计最多 4096 个文件、16 MiB 原始内容，同一目录多次挂载分别计数。
- 示例中 `GET /assets/icons/logo.png` 读取构建时的 `public/assets/icons/logo.png`。区分大小写。支持 HEAD 和字节范围请求，无目录列表和默认首页，缺失文件返回 404。已知扩展名使用运行时内置 MIME 表。未知类型使用 `application/octet-stream`。
- 更具体的路由优先。同一前缀重复挂载报 E009，存在歧义的模式报 E031。无匹配路由时，资源路径的 POST 请求返回 405。

### HTML 响应

```gora
ret 200 html "<h1>Gora</h1>"
ret 201 html "<p>{{.name}} 创建了 {{.count}} 项</p>", { name: req.name, count: 2 }
```

- 路由状态码后紧跟 `html` 和字符串字面量时，返回 `text/html; charset=utf-8`。没有插值的字面量原样输出，允许空字符串。原有的 `html()` 调用和同名变量仍按普通表达式处理。
- 在 `ret 200 html` 的内联标记中，动态内容写成 `{{.字段名}}`，字段名遵循 ident 规则，占位符内部不留空格。逗号后直接写对象字面量，每个占位符必须有对应字段，每个字段至少使用一次。重复引用只求值一次。字段接受字符串、整数、浮点数、布尔值和 `none`，不接受数组和对象。
- 标记结构只能来自源码。字段按文本、属性、URL 等上下文转义。字段内容不会再次被解析为占位符。禁止在占位符中执行函数或管道。内联 HTML 不支持模板控制块，可在路由中用 Gora 的 `if` 选择返回语句。
- 同一路由的不同分支可以分别返回 HTML 和 JSON。转义后的页面计入 16 MiB 预算。请求处理失败时沿用 JSON 错误响应。

### 命名视图

```gora
view greeting => "<h1>你好，{{.name}}</h1>"
view missing => "<h1>页面不存在</h1>"

app 8080 {
    GET "/" => {
        ret 200 view greeting, { name: "Gora" }
    }

    GET "/hello/:name" (req) => {
        ret 200 view greeting, { name: req.name }
    }

    GET "/missing" => {
        ret 404 view missing
    }
}
```

- 在 `app` 之前用 `view 名称 => 字符串字面量` 或 `view 名称 => file "相对路径"` 声明完整页面。名称遵循 `name` 规则，在视图中独立查找，不能重复声明同名视图。命令行入口不支持视图声明。未使用的声明也要通过占位符和上下文检查。
- 在路由及其条件、结果匹配分支内使用 `ret 状态码 view 名称`。名称必须在编译时确定。视图只能读取调用点传入的字段，不能捕获变量或直接读取请求。普通函数可参与字段计算，不能直接返回视图。
- 通过对象字面量传值，响应类型、转义和输出预算与内联 HTML 相同。占位符和控制块决定必需字段，每个字段表达式只计算一次。没有占位符时可省略字段对象。缺少字段时诊断指向引用名，传入多余字段时指向多余的键。
- `view` 为上下文关键字。已有的 `view()`、`let view = ...` 和 `ret 200 view` 保留原义。内联 HTML 和命名视图可在同一服务中使用。用法见[站点指南](../guides/site.md)。

### 外部 HTML 视图

```gora
view greeting => file "views/greeting.html"
```

- [站点示例](../../examples/site.gr) 从入口所在目录读取 [views/greeting.html](../../examples/views/greeting.html)。`file` 仅在视图、布局或组件声明的 `=>` 后有特殊含义。路径必须是字符串字面量，不能由变量、请求或表达式决定。
- 使用 `/` 分隔路径段，文件名以小写 `.html` 结尾。禁止绝对路径、反斜线、冒号、控制字符、空路径段、`.`、`..` 和以空格或点结尾的路径段。只允许本地路径。目录与文件均不能是符号链接。
- 文件必须是 UTF-8 普通文件。所有外部视图的原始内容合计不超过 16 MiB，独立于静态资源和渲染预算。每次编译按解码后的相对路径去重，即使声明未使用也会检查。
- 外部文件直接书写 HTML，无需转义双引号。占位符、字段、上下文转义和状态码规则与字符串视图相同。保留文件中的换行，不自动添加或删除末尾换行。
- 模板不能放在 `static` 公开目录内，也不能通过硬链接作为静态资源发布。声明不会注册 URL。模板内容可能进入生成代码和可执行文件，请勿写入密钥。
- `check`、`emit`、`build`、`run` 和 `dev` 读取模板，`fmt` 只格式化 `.gr`。修改 HTML 后需重新构建或重新执行 `run`。开发时可用 `dev` 自动重建并重启服务。部署只需可执行文件。

### 共享布局与可复用组件

```gora
layout base => "<title>{{.title}}</title><main>{{content}}</main>"
component item => "<li>{{.label}}</li>"
view list layout base => "<ul>{{component item label=.first}}{{component item label=.second}}</ul>"

app 8080 {
    GET "/" => {
        ret 200 view list, { title: "文章", first: "共享布局", second: "复用组件" }
    }
}
```

上例返回 `<title>文章</title><main><ul><li>共享布局</li><li>复用组件</li></ul></main>`。

- `layout`、`component` 和 `view` 共享一组名称，允许先引用后声明。名称按 `name` 解析。三者都可使用字符串或 `file`，外部文件共用路径检查和读取预算。`layout()`、`component()` 和同名变量仍然可用。
- `view 名称 layout 布局名 => ...` 为当前视图选定一个布局。布局必须包含且只包含一个 `{{content}}` 正文插槽。布局不能继承其他布局。只有 `view` 可以供路由返回。
- 布局、视图、组件都可以用 `{{component 名称}}` 插入组件。组件可嵌套，禁止直接或间接循环。`ret 200 html` 继续只接受普通标量占位符。
- 默认按同名字段传值。`{{component item label=.first}}` 把当前作用域中的 `first` 传给组件的 `label`。一旦使用映射，需逐一列出组件所需的所有字段，包括嵌套引用所需的字段。多项映射用空格分隔，例如 `{{component card label=.title slug=.id}}`。不允许重复、遗漏、多余字段、常量或表达式。
- 路由一次性提供布局、正文与所有组件需要的字段。重复使用的字段只求值一次，按最终所在的文本、属性或 URL 上下文分别转义。用户输入中的 `{{content}}` 或组件指令按数据处理。
- 每次编译允许最多 32 层组件嵌套、10 万次组件引用展开。参与组合的模板展开后合计最多 16 MiB，包括独立检查的未引用片段。相同外部正文与同一布局的组合只计一次。原始文件读取和响应渲染仍各自受预算约束。

### 模板条件与列表

命名视图、布局和组件都可以使用条件与列表块。外部 HTML 和字符串声明使用相同语法。

```gora
component tag => "<li>{{.label}}</li>"
view tags => "{{if .show}}<ul>{{range .items}}{{component tag label=.}}{{else}}<li>暂无标签</li>{{end}}</ul>{{else}}已隐藏{{end}}"

app 8080 {
    GET "/" => {
        ret 200 view tags, { show: true, items: ["Gora", "A&B"] }
    }
}
```

上例返回 `<ul><li>Gora</li><li>A&amp;B</li></ul>`。将 `items` 改成 `[]` 会显示“暂无标签”。将 `show` 改成 `false` 会返回“已隐藏”。

| 写法 | 规则 |
| --- | --- |
| `{{if .show}}…{{else}}…{{end}}` | 条件必须为布尔值。不能用数字、字符串、数组或 `none` 代替。要按列表长度判断，可在路由传入 `show: len(items) > 0` |
| `{{range .items}}…{{else}}…{{end}}` | 按原有顺序读取一维标量数组，允许重复项和混合标量。空数组执行 `else` 分支 |
| `{{.}}` | 仅在当前列表正文中代表当前元素。空列表分支没有当前元素。`{{if .}}` 要求列表的每一项都是布尔值 |
| `{{.title}}` | 列表内仍按字段名读取模板参数，组件按字段映射查找。字段名不能用于访问当前元素的属性 |
| `{{component tag label=.}}` | 将当前元素传入组件的 `label` 字段。组件中用 `{{.label}}` 读取 |

- `else` 可省略，每个块最多一个。每个块必须在同一份模板中用 `{{end}}` 结束。条件和列表可相互包含，总深度不超过 32 层。同一个列表块中不能再放列表块，包括通过组件引入的列表。
- 只支持上表中的条件和迭代语法。模板不能调用函数、声明变量、执行任意表达式或使用模板管道。复杂判断在路由中计算后作为布尔字段传入。
- 所有分支引用的字段都必须提供，包含不显示的分支和空列表正文。字段表达式在路由中求值一次。同一个字段不能同时作为列表和普通占位符。对象列表、嵌套数组和元素修改均不支持。
- 生成页面前检查所有字段类型和列表工作量。每个 `range` 的工作量按 `列表长度 × (1 + 正文插值次数 + 正文 if 次数)` 计算，按组件展开后的正文统计。所有列表合计上限为 100 万次，包含重复引用和条件未选中的列表。转义后输出仍受 16 MiB 预算约束。静态超限报 E018，动态超限返回完整的 500 JSON 响应。

### 变量与表达式

- `let` 声明不可重新赋值的变量，`let~` 允许同类型赋值。初始化时推断类型。引用前必须先声明，同一作用域不能重复声明。
- 文件级语句按顺序执行。每条路由拥有独立作用域，能读取文件级变量，不能给它们赋值。局部同名声明可遮蔽外层变量，初始化表达式先读取外层值。
- 优先级从高到低为括号、一元运算（`!`、`-`、`<-`）、乘除与取余、加减、比较、`&&`、`||`。二元运算同级左结合。整数使用有符号 64 位，除法向零截断，余数与被除数同号或为零。编译期求值时溢出报 E016，除零或模零报 E015。运行时发生这些错误，命令行程序退出 1，HTTP 请求返回 500。
- `!`、`&&`、`||` 只接受布尔值。先求左侧且只求一次。`false && rhs` 直接得到 `false`，`true || rhs` 直接得到 `true`，其余情况计算右侧一次。未执行的表达式仍检查名字、参数个数与已知类型，但不会产生副作用或触发除零、越界等求值错误。
- `+` 也可以拼接两个字符串。`==` 和 `!=` 要求两侧类型相同，大小比较支持两个整数或两个浮点数。比较结果为布尔值。无隐式类型转换。
- 命令行程序只在运行时初始化。服务的文件级绑定要求编译期可求值。声明请求参数或使用并发操作的路由按请求计算，程序含文件操作或打印语句时所有路由均按请求计算。表达式和条件块嵌套上限为 256 层，函数调用栈最多 128 层。入口与所有依赖共享编译预算。检查与求值合计最多访问 100 万个表达式节点，字符串拼接结果、数组开销、字典写入与响应键名、字符串值累计不超过 16 MiB。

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
- 表达式函数如 `add(a, b) => a + b` 隐式返回表达式。块函数如 `abs(x) => { if x < 0 { ret -x } ret x }` 使用 `ret expr`。可返回整数、浮点数、字符串、布尔值、数组、字典、对象或结果值。
- 实参从左到右求值。参数不可重名或重新赋值。函数可读取文件级变量，不能修改它们，也不能访问调用者的局部变量。
- 每个条件必须为布尔值。分支引入局部作用域，可以遮蔽外层同名变量或修改外层可变局部变量。`ret` 立即退出整个函数或路由。
- 除未标注结果类型的命令行 main 外，函数和路由的所有路径必须返回或显式退出。即使条件恒真，缺少 `else` 的 `if` 后仍需有返回路径。无条件返回后的语句会触发诊断。
- 检查阶段遍历两个分支，检查变量引用、参数数量和已知的类型约束。依赖实参或调用结果的类型在实际求值时检查。未选中的分支不会执行计算。

参见[评分示例](../../examples/functions.gr)。

### 可选函数类型标注

**2.3 版**可为任意参数或返回值单独标注类型。下面的函数跳过负数，遇到零就停止，得到 `12`。

```gora
total(items, factor: int): int => {
    let~ sum = 0
    loop n in items {
        if n < 0 { continue }
        if n == 0 { break }
        sum = sum + n * factor
    }
    ret sum
}
main() => { print(total([2, -1, 4, 0, 8], 2)) }
```

- 可标注 `int`、`float`、`string`、`bool`、本地或导入的命名记录。表达式函数可写 `twice(n: int): int => n * 2`。2.3 中数组、字典和通道使用无标注参数。`result[T, E]` 只用在返回位置。
- 检查器在函数体内使用参数类型，在调用处使用声明的返回类型。即使形参从未读取，也检查对应实参。跨模块记录按声明身份区分。公开签名不得暴露私有记录。
- 类型已知时，非法类型、实参冲突、返回冲突分别报 E095、E096、E097。动态值在静态求值或实际执行时校验，运行时不符报 R001，定位到实参或返回表达式。不会自动转换类型。
- 未标注的参数继续接受动态值，同一个函数仍可处理多种类型。`--warn-types` 只控制可选分析，无法关闭显式约束。普通返回值不能使用 `?` 传播错误。

### 一维数组标注

**2.4 版**在函数参数和普通返回位置支持 `[int]` 与 `[string]`，也可以只标注其中一端。下面的程序输出 `12 a/b`。

```gora
total(items: [int]): int => {
    let~ sum = 0
    loop n in items {
        sum = sum + n
    }
    ret sum
}

words(line: string): [string] => split(line, ",")

main() => {
    print(total([5, 7]), join(words("a,b"), "/"))
}
```

**2.6 版**增加 `[float]`、`[bool]`。四种一维标量数组都可以标注在参数、普通返回、记录字段和 `result` 的成功位置。下面的程序输出 `80.0 true`，去掉 `json.as_floats` 的显式转换，直接构造 `Sample([80], [true])` 会报 E071。

```gora
import json "std/json"

type Sample { celsius: [float], active: [bool] }

read(xs): result[[float], string] => json.as_floats(xs)

main() => {
    read([80, 81.5]) ? {
        ok(values) => {
            let batch = Sample(values, [true, false])
            print(batch.celsius[0], batch.active[0])
        }
        err(reason) => { print(reason) }
    }
}
```

- 每个元素都须符合声明。`[]` 满足任意一维数组标注。`[1.0]`、`["1"]` 和 `[none]` 都不满足 `[int]`。`[1]` 不满足 `[float]`。标注不约束长度、取值范围或多列之间的关系。不能标注嵌套数组或数组形式的错误类型。2.7 起还可标注[命名记录数组](#命名记录数组)。
- 对已标注的数组，索引和遍历得到相应元素类型，切片保留元素类型。直接传入 `total([5, "7"])` 时，E096 指向 `"7"`。已知的普通返回冲突报 E097。对不可变别名，诊断指向当前使用的变量。对 `push` 和数组字面量的常量切片，检查器可直接指出选中的冲突元素。例如 `total(["略过", 5, "7"][1..])` 指向 `"7"`，而 `total(["略过", 5][1..])` 合法。
- 构造记录时按字段检查，已知冲突报 E071。`ok` 载荷或转发的结果签名冲突报 E075。`let values = read(xs)?` 与 `ok(values)` 分支都能保留已声明的数组类型。`result[[int], string]` 与 `result[[float], string]` 是不同的结果签名。
- 只有数组类型信息时，数组可能为空。无法静态确定时按实际值校验。静态路由逐项检查计入求值步数，冲突时按位置报 E071、E075、E096 或 E097。原生程序报 R001，指出构造、实参或返回位置。元素冲突另列出从 0 开始的首个错误下标，不输出元素内容。
- `let~ copy = items` 创建的局部数组仍可改写、追加不同类型的值。再次传给有标注的函数时检查当前内容，先前的快照不受影响。未标注的函数仍可接收混合数组。
- 对 HTTP 请求等外部数据，先校验输入并用 `result` 处理预期错误。违反函数约束属于程序错误，HTTP 仍返回 500。

### 命名记录数组

2.7 版支持 `[Row]` 和 `[model.Row]`。下例输出 `2 7`。把 `rows` 的实现改为返回同形的另一种记录，检查器会指出不匹配的元素。

```gora
type Row { id: int, label: string }
type Page { rows: [Row] }

rows(): [Row] => [Row(7, "A"), Row(9, "B")]

load(xs: [Row]): result[[Row], string] => {
    if len(xs) == 0 {
        ret err("empty")
    }
    ret ok(xs)
}

main() => {
    load(rows()) ? {
        ok(xs) => {
            let page = Page(xs)
            print(len(page.rows), page.rows[0].id)
        }
        err(reason) => {
            print(reason)
        }
    }
}
```

- 以声明所在模块和类型名判断记录身份。两个模块都声明 `Row` 时，`[a.Row]` 与 `[b.Row]` 不能混用非空数据。经库转发仍能检查元素字段，转发函数不会把原类型名导出到自己的模块。JSON 字典须逐行检查并显式构造记录，见[按行采样](../EXAMPLES.md#按行采样)。
- 允许先引用后声明。公开接口不能暴露本地私有记录。数组字段也参与循环引用检查，`type Node { children: [Node] }` 报 E072。`[float]` 始终表示浮点数数组，即使当前文件有同名记录。
- 元素可以有自己的记录或数组字段。`Page.rows` 可以保存 `[Row]`，无标注的记录字段仍只允许标量、`none` 和一维标量数组。返回 `Page` 时，JSON 的 `rows` 是对象数组，保留字段和顺序，省略类型名。容器深度和每次展开的开销按[数组与记录的资源限制](#数组循环和请求内并发)累计。
- 索引、遍历、切片、错误传播和写入后的快照沿用[一维数组](#一维数组标注)的行为。动态检查失败时，R001 指出第一个错误元素的下标和类型。下标从零开始。

### 结果值和匹配

```gora
find_user("1") ? {
    ok(user) => ret 200 user
    err(reason) => ret 404 { error: reason }
}
```

- `ok(value)` 和 `err(message)` 各接受一个参数。通常 `err` 接受字符串。带结果标注的函数可在返回位置构造命名错误。空字符串仍表示失败，成功值可以是零或 `false`。
- `expr ? { ... }` 是匹配语句。左侧表达式只求值一次，必须产生结果值。`ok` 和 `err` 分支各写一次，顺序不限。绑定只在所属分支内可见，不可重新赋值。
- 分支可以直接写 `ret` 或使用语句块。只有两个分支都保证返回时，整个匹配才保证返回。未返回的分支执行完后继续下一条语句。
- `let user = { id: "1", name: "Zack" }` 创建扁平对象。`user.name` 读取字段，字段缺失时报错。字段可使用标量或数组，数组中可包含子数组和命名记录。返回对象的单行函数需写作 `user() => ({ name: "Zack" })`，避免与函数块混淆。
- 对象与结果值均不能直接参与算术或比较。路由可用 `ret 200 user` 返回对象。结果值须先匹配，不能直接写入 JSON。可变绑定保持外层类型，赋新值时允许改变对象字段或成功值类型。

参见[用户查询示例](../../examples/results.gr)。也可使用[动态路由](../../examples/requests.gr)处理不同用户。

### 局部绑定与错误传播

在标注了 `result[T, E]` 的函数内，`let value = expr?` 和 `let~ value = expr?` 对整个右侧求值一次。得到 `ok(v)` 时绑定 `v` 并继续执行。得到 `err(e)` 时立即从当前函数返回原错误，即使位于分支或循环中。被调用函数的成功类型可以与外层不同，错误类型须一致。命名错误按模块和类型名区分，不会转换成字符串。

`?` 在这里仅用于局部声明，不能附在一般表达式、文件级绑定或重新赋值后。路由与无结果标注的函数使用显式匹配。已知的非结果值报 E026，错误类型不匹配报 E075，缺少外层结果标注报 E090。动态值在实际求值时检查。需要改写错误、提供默认值或转换 HTTP 状态时，使用显式分支。参见[配置检查工具](../../examples/config.gr)。

### 函数的结果类型

```gora
type Token { text: string, span: Span }
type Diagnostic { code: string, span: Span }
type Span { start: int, end: int }

word(text, span): result[Token, Diagnostic] => {
    if len(text) == 0 {
        ret err(Diagnostic("empty", span))
    }
    ret ok(Token(text, span))
}

read_word(text, span): result[Token, Diagnostic] => word(text, span)
```

- 参数列表后的 `: result[T, E]` 是可选标注。`T` 支持 `int`、`float`、`string`、`bool`、命名记录和上述类型的一维数组，`E` 支持 `string` 和命名类型。`result` 仍可用作普通标识符。
- 表达式函数和块函数都检查返回值。直接返回 `ok(...)` 或 `err(...)` 时检查对应分支。转发已知签名的调用或其不可变绑定时，成功和错误类型都必须一致。不能直接返回裸值。
- 命名错误只能在声明了相应错误类型的函数里直接写作 `ret err(...)` 或 `=> err(...)`。可把已构造的命名对象绑定到变量后传给 `err`。其他位置的 `err` 仍要求字符串，文件操作仍返回字符串错误。
- 使用 `?` 匹配 `read_word(...)` 时，`ok(t)` 可读取 `t.text`，`err(d)` 可读取 `d.code`，两者都有 `span.start`。未选中的分支也会检查。经未标注函数或 `let~` 转发后，若无法确定分支类型，则在实际求值时检查。动态返回值不满足标注时，HTTP 请求返回 500，命令行程序以 1 退出。

完整示例见 [diagnostics.gr](../../examples/diagnostics.gr)。

### 请求参数与响应

服务开始[优雅关闭](../guides/http.md#优雅关闭与重启)后不再接入新请求。已经取得连接名额的请求和任务继续运行，保留各自的资源与时间限制。服务进程另有共享的关闭期限，默认 5000 毫秒。到期仍有未完成请求时，进程会结束，响应可能中断。

从 2.1 起，重新编译的 HTTP 服务默认允许 12 个活动连接，可用 [`GORA_HTTP_CONNECTIONS`](../guides/http.md#连接上限和过载响应) 在启动时选择 1 至 32。持续满载时，未获名额的请求可能在路由执行前收到空正文的 503 和 `Retry-After: 1`。请求头和按需读取的正文共享从获得名额算起的 10 秒读取预算，超时尝试返回 408。最终响应的头和正文共享 15 秒写入预算。

```gora
POST "/hello/:name" (req) => {
    let greeting = req.json.greeting
    ret 200 { message: greeting + ", " + req.name }
}
```

- 路径参数名使用 ident，单条路由内不能重复。`json` 留给请求体。每个参数匹配单段，在请求对象上读作字符串。静态路径优先于可匹配它的通用模式。相同路径可以分别声明 GET 和 POST。
- 请求对象绑定不可变，名称由路由指定，作用域限于该处理块。第一次执行 `req.json` 或 2.4 版的 [`json.request(req)`](03-api.md#严格-json) 才读取请求体。两者共用原始字节，各自按需解析和缓存，同一请求最多读取一次网络正文。未执行的读取不会触发校验。
- 两种读取方式均限制请求体为 1 MiB（含空白），超限直接返回 413。`req.json` 要求 UTF-8 编码的单个 JSON 对象，允许空对象和尾部空白。格式错误、顶层非对象或无法读取指定的 JSON 字段返回 400。
- `json.request(req)` 接受任意单个 JSON 值，返回 `ok(value)` 或 `err(reason)`。调用限于路由处理块，传入请求绑定或类型已知的别名。在路由中匹配结果后，可把值传给普通函数或请求内任务。见[严格读取请求体](../guides/http.md#严格读取请求体)。
- 可以直接 `ret 200 req.json`，也可将请求 JSON 对象作为响应字段，例如 `ret 201 { received: req.json }`。原样转发支持嵌套数组和对象。逐字段读取支持字符串、布尔值、int64 整数、这些标量组成的一维数组及子对象。null 和非整数数字不能单独取出参与运算。
- 动态类型或算术错误等未能在检查阶段判定的程序错误返回 500。每次请求独立限制函数调用深度 128 层、总调用次数 10 万次，迭代器调用 100 万次，以及数组、字典写入、字符串拼接和构造响应字段的累计预算 16 MiB。

### 数组、循环和请求内并发

- 数组可以为空，也可混合整数、浮点数、字符串、布尔值、`none`、命名记录、数组和字典。字典值支持同样的类型。不能存放匿名对象、请求对象、通道或 `result`。取出记录后仍按定义模块和类型名检查身份。见[跨模块声明树](../../examples/tree.gr)。
- `len(items)` 返回元素数。`items[i]` 和 `items[i] = value` 使用从零开始的整数索引。替换时先求索引再求值，各一次。负数和等于长度的索引均越界，静态求值报 E034，运行时 CLI 退出 1 或 HTTP 返回 500。
- `items[] = value` 只用于追加语句，不能读取 `items[]`。替换和追加均要求局部 `let~` 数组。`push(items, value)` 始终返回一个新数组。允许 `rows[0][1]` 逐层读取。修改内层数组时先绑定 `let~ row = rows[0]`，再修改 `row` 并用 `rows[0] = row` 写回。
- 写入只影响目标绑定。赋值、传参、切片、构造容器、开始遍历和发送到通道时取得的值都保留原内容。`items[] = items` 追加的是写入前的快照，不构造引用环。
- 数组和字典的嵌套深度最多 64 层，最外层计一层，容器中经过的命名记录也计层数。超限时静态求值报 E018，CLI 退出 1 或 HTTP 返回 500。匿名响应对象可包含嵌套数组，命名记录的未标注字段和 HTML 模板列表仍限一维标量数组，请求 JSON 的逐字段读取规则不变。
- 数组每个槽位计 16 字节，复制旧元素时按槽位数计费。嵌入的数组、字典和记录按展开内容计费，重复引用逐次计入。字符串按 UTF-8 字节数计，记录每个字段另计 16 字节及字段名。单次 `print` 中的数组和字典共用 16 MiB 展开预算。
- `loop x in items { ... }` 对右侧求值一次，按数组顺序迭代、按字符串的 Unicode 码点顺序遍历，或按通道接收顺序读到关闭。每轮创建独立的不可变绑定 `x`。循环可能执行零次，因此不能单靠循环体中的 `ret` 保证返回。
- **2.3 版**支持 `loop x in xs { if x < 0 { continue } if x == 0 { break } print(x) }`。`continue` 跳到本层下一轮，`break` 退出最内层循环。两者可放在分支和匹配块里，不能跨函数或 `go` 任务。无循环时报告 E094，同一块中紧随其后的不可达语句报告 E023。中断通道遍历不会关闭通道，仍须安排发送方结束。
- `chan()` 创建无缓冲通道。发送语句写作 `ch <- value`，接收表达式写作 `<-ch`。比较负数请写 `a < -1`，避免将 `<-` 识别为收发符号。发送方完成后用 `close(ch)` 结束遍历，重复关闭无副作用。关闭后单独收发会触发 500。
- `go { ... }` 在路由内启动任务。任务可读取外层不可变绑定和路径参数，不能捕获外层可变局部变量、直接读取请求体、嵌套启动任务或使用 `ret`。在路由中先读取 JSON，再把所需值绑定到 `let`。
- 通道创建、显式收发、关闭和启动任务仅用于路由及其子块。普通函数可以处理传入的数组。文件级通道及常驻任务仍在设计中。
- 每个请求最多启动 64 个任务。通道等待受客户端取消和从处理器启动算起的 5 秒期限限制，等待超时返回 504。响应发出前取消剩余任务并等待退出。需要任务结果时先接收再返回。任务执行失败会取消其他等待，程序错误返回 500。

[完整示例](../../examples/channels.gr) 展示了数组求和、单次收发和关闭通道后的循环退出。

### 带下标的循环

2.8 起，对数组、字符串、字节缓冲区和通道使用 `loop i, x in items` 时，同时绑定从 0 开始的整数 `i` 和当前元素 `x`。只需要元素时仍可写 `loop x in items`。字典的两个变量分别指[键和值](#遍历字典)。

```gora
main() => {
    let names = ["Ada", "", "梅"]
    loop i, name in names {
        if name == "" { continue }
        print(i, name)
    }
    loop i, ch in "泵😀" { print(i, ch) }
}
```

前两行是 `0 Ada`、`2 梅`。`continue` 略过本轮余下的语句，下一项保留原下标。后两行是 `0 泵`、`1 😀`。

| 右侧 | 下标的含义 |
| --- | --- |
| 数组 | 本次遍历开始时的元素位置。修改原数组不改变正在遍历的快照。遍历切片时从切片的 0 开始 |
| 字符串 | Unicode 码点位置。组合字符中的多个码点分别计数 |
| 字节缓冲区 | 字节位置。元素是 0 到 255 的整数 |
| 通道 | 此循环成功接收的次序。多个接收方各自计数，关闭时不会额外产生一项 |

右侧在外层作用域求值一次。`loop i, rows in rows` 右侧的 `rows` 仍指外层变量。每轮创建两个独立的不可变绑定，仅对循环体可见。二者可以遮蔽外层同名变量，不能彼此同名或在本层重复声明（E012）。给任一绑定重新赋值会报告 E013。嵌套循环各自计数，`break` 只退出最内层循环。空输入仍要通过循环体的静态检查。

### 按排序后的下标遍历

从 2.10 起，可将 `sort.indices_desc(totals)` 放在 `in` 后面，按总量从大到小访问关联数据。下例的 `i` 是排序后的位置，`pos` 是原数组中的下标，两者都从 0 开始。

```gora
import sort "std/sort"

main() => {
    let codes = ["B", "A", "泵😀", "D"]
    let totals = [5, 5, 7, 1]
    loop i, pos in sort.indices_desc(totals) {
        print(i, pos, codes[pos], totals[pos])
    }
}
```

第一行输出 `0 2 泵😀 7`。接着是 `1 0 B 5` 和 `2 1 A 5`，B 和 A 同量，仍按原顺序出现。最后是 `3 3 D 1`。要显示并列名次，仅在数量变化时将名次更新为 `i + 1`，见[入库排名](../EXAMPLES.md#入库排名)。

若只需有序值，可使用[稳定排序](03-api.md#稳定排序)的 `asc` 和 `desc`。四个函数名均通过模块别名调用，不增加关键字。

### 遍历字典

从 2.9 起，`loop key, value in d` 按键首次插入的顺序读取字典。键为字符串，值保留本轮条目的实际类型。覆盖已有键使它留在原位置。下面的程序先输出 `2`，再依次输出 `泵 2` 和 `阀 1`。

```gora
import dict "std/dict"

main() => {
    let~ counts = dict.new()
    loop sku in ["泵", "阀", "泵"] {
        counts[sku] = dict.get_or(counts, sku, 0) + 1
    }
    print(len(counts))
    loop sku, qty in counts {
        print(sku, qty)
    }
}
```

- 循环开始前求值一次，保存当时的键和值。在循环体中覆盖、追加或重新绑定原字典，不会改变后续轮次看到的条目。原生执行直接读取快照中的对应位置，静态求值为每个键保留一个 16 字节的引用。
- 名字的作用域、只读约束和 `continue`、`break` 的行为与[带下标的循环](#带下标的循环)相同。只要键列表可用 `dict.keys(d)`。直接写 `loop key in d` 时，已知字典报 E033，动态传入的字典在执行时触发 R001。
- 未标注的形参可以接收字典，也可以接收数组等序列。第一项的类型取决于运行时输入。需要区分时，可先用 `json.kind(x)` 检查 `"dict"` 或 `"array"`。参见[入库汇总](../EXAMPLES.md#入库汇总)。

### 命名类型与缺失值

```gora
type Token { kind, val }
let word = Token("word", "Gora")
let empty = Token { val: none, kind: "empty" }

type Span { start: int, end: int }
type Item { label: string, valid: bool, extra }
let span = Span(0, 3)
let same = Span { end: 3, start: 0 }
let item = Item("abc", true, none)
```

- 声明一个或多个不重复的字段。构造时可以按声明顺序传参，也可按字段名填写，字段必须恰好各出现一次。类型与函数共用名称空间。每个字段的表达式按源码出现顺序求值一次。
- 支持逐字段标注命名类型或基础类型 `int`（有符号 64 位整数）、`float`（2.3 版）、`string` 和 `bool`。从 2.6 起也支持[一维标量数组](#一维数组标注)，2.7 增加[命名记录数组](#命名记录数组)。不做隐式转换，标注字段不接受 `none` 或匿名对象。未标注字段仍接受标量、`none` 和一维标量数组。标注只检查类型，区间顺序等业务约束由程序判断。
- `int`、`string` 和 `bool` 在标注位置表示基础类型，其他位置仍可用作普通名字。为兼容旧代码，有同文件记录 `type float` 时，单独的 `float` 标注仍指向该记录。`[float]` 总是浮点数数组。允许引用后文声明的命名类型，禁止自引用和间接循环。字段 `span: Span` 只接受 `Span` 实例，其他同形类型也会被拒绝。通过 `token.span.start` 或 `token["span"].start` 读取嵌套值。
- 已知类型在检查阶段验证，覆盖未调用的函数和未选中的分支。`Span("0", 3)` 会在 `"0"` 处报告 E071。依赖动态实参的值在构造时验证。命令行程序遇到类型错误以 1 退出。HTTP 请求中，读取不到 JSON 字段仍返回 400，成功读取后与标注不符则返回 500。
- `word.kind` 读取已知字段，`word["kind"]` 使用字符串键。方括号读取不存在的键返回 `none`，点号读取缺失字段会报错。可变绑定保持原类型名。
- `none` 表示缺失值，JSON 输出为 `null`。可通过 `x == none` 判断。它与空字符串、0、false 和错误结果不同。读取 `req.json["key"]` 时，缺失和 JSON null 都得到 `none`。
- 响应可直接返回命名对象，嵌套 JSON 逐层保留字段名，省略类型名。含嵌套记录的响应按展开后的 JSON 字节数计入 16 MiB 预算，每处引用都计费。超限时静态路由报 E018，动态路由返回完整的 500 响应。匿名对象的字段、未标注的记录字段和模板占位符仍不能直接接收命名对象。

参见[字段标注示例](../../examples/fields.gr)和[无标注的文本示例](../../examples/text.gr)。

### 字符串与切片

| 操作 | 语义 |
| --- | --- |
| `len(x)`、`x[i]` | 数组按元素、字符串按 Unicode 码点计数，索引从零开始，字符串索引返回单码点字符串 |
| `byte_len(text)` | 返回字符串的 UTF-8 字节数，结果为整数。只接受一个字符串参数 |
| `x[a..b]` | 半开区间，要求 0 ≤ a ≤ b ≤ len(x)。省略起点、终点或两者分别写作 `x[..b]`、`x[a..]`、`x[..]` |
| `push(xs, item)` | 返回追加了元素的新数组，原数组不变 |
| `split(text, sep)`、`join(xs, sep)` | 拆分和拼接字符串，空分隔符按码点拆分，join 要求字符串数组 |
| `trim(s)`、`upper(s)`、`lower(s)` | 去除首尾空白或转换大小写 |
| `contains(s, part)`、`starts_with(s, prefix)`、`ends_with(s, suffix)` | 判断包含关系、前缀和后缀 |
| `replace(s, old, new)` | 替换全部不重叠的匹配项 |
| `is_alpha(ch)`、`is_digit(ch)` | 仅当输入恰好是一个 Unicode 字母或十进制数字时相应谓词为真 |

`byte_len("中😀")` 返回 7，`len("中😀")` 返回 2。对字符串 `s`，码点索引 `i` 对应的起始字节是 `byte_len(s[..i])`。不要直接用字节偏移切片。示例见 [positions.gr](../../examples/positions.gr)。

`byte_len` 不是保留字。如果同一文件声明了同名函数或命名类型，所有 `byte_len(...)` 调用都使用该声明，包括声明前的调用。参数不匹配时报告原声明的错误。同名变量不影响函数调用。

例如 `"你好😀"[1..]` 得到 `"好😀"`。组合字符可能含多个码点。越界和逆序切片在编译期求值时触发 E034，运行时触发程序错误。参见[文本示例](../../examples/text.gr)。

### 服务可用的标准库

2.3 版允许路由和请求内任务调用[时间、数学与随机数](03-api.md#时间数学与随机数)及[结构化日志](03-api.md#结构化日志)。UTC 转换与数学运算只依赖参数。读时钟、取随机数与写日志必须在运行时执行，不能用于服务的文件级初始化。服务不允许休眠或获取原始随机字节。入口和导入模块受相同限制，随机字节与日志额度按请求共享。

2.4 版支持在路由处理块中调用 [`json.request(req)`](03-api.md#严格-json)。服务及其依赖可用 `json.kind`、`json.get`、`json.at` 和 `json.as_*` 读取已解码的值。`json.decode` 和 `json.encode` 仍限命令行。

2.10 起，服务的文件级初始化、静态路由、请求处理和请求内任务都可以调用 [`std/sort`](03-api.md#稳定排序)。对外部输入排序前，可用 `json.as_ints` 等函数检查元素，避免动态类型错误导致请求失败。

### 命令行与文件 I/O

```gora
main() => {
    let paths = args()
    if len(paths) == 0 { exit(2) }
    read_file(paths[0]) ? {
        ok(text) => { print(text) }
        err(reason) => { print(reason) exit(1) }
    }
}
```

- 入口文件无 `app` 时必须定义 `main() => { ... }` 或等价的表达式函数。入口执行完毕退出码为 0，返回值被忽略。命令行专用的 `exit(code)` 要求 0 至 255 的整数。`args()` 返回不含程序名的字符串数组。
- `print(...)` 将参数用空格分隔，向标准输出写一行。文件路径相对程序工作目录解析，命令行程序也接受绝对路径。
- `read_file(path)` 读取 UTF-8 普通文件并返回 `ok(text)`。`write_file(path, text)` 将完整文本写入同目录临时文件，关闭成功后再重命名到目标，成功返回 `ok(none)`。写入替换已有文件，不追加，不保留原权限。两者限制 16 MiB，失败返回 `err(message)`。
- HTTP 程序调用 `read_file` 或 `write_file` 时只能使用源码中的字符串字面量路径，不能用请求拼接路径。不要在服务中把文件内容或写权限暴露给未经授权的调用者。命令行程序可从参数获取路径。
- 查看[文件复制工具](../../examples/copy.gr)。仅运行时执行文件操作。

### 原始字节

**2.3 版**的命令行工具可用[字节缓冲区](03-api.md#字节缓冲区)处理任意二进制文件。`len`、下标、切片和循环都按字节计数。缓冲区不会隐式转换为文本，即使字节序列恰好是合法的 UTF-8。

### 字符串遍历与标准输出

`loop ch in "中😀" { print(ch) }` 先输出 `中`，再输出 `😀`，各占一行。每轮的 `ch` 是单码点字符串，组合字符按各自的码点处理。空字符串不执行循环体，编译器仍检查其中的代码。命令行入口累计最多遍历 16,777,216 个码点，超限退出 1。HTTP 请求沿用现有迭代预算。`split(s, "")` 仍返回数组。

通过 `import io "std/io"` 导入两个命令行操作。具体用法见[源码扫描示例](../../examples/source.gr)。

| 调用 | 写入位置 | 成功值 |
| --- | --- | --- |
| `io.write_stdout(text)` | 标准输出 | `ok(none)` |
| `io.write_stderr(text)` | 标准错误 | `ok(none)` |

两个操作各接收一个 UTF-8 字符串，不补空格或换行。静态已知的参数类型错误报 E014，运行时发现类型或编码错误、写入失败时返回 `err(message)`。输出流写入失败时可能已有部分内容写出。HTTP 服务通过入口或导入的库调用时均报 E044。`check`、`emit` 和 `build` 不执行程序中的输出操作。

### 按行读写

通过 `import fs "std/fs"` 导入。和整文件操作一样，路径为字符串，相对路径从程序工作目录解析。仅命令行程序可调用这两个接口。HTTP 服务即使使用字面量路径或经库函数间接调用，也会报 E044。`check`、`emit` 与 `build` 不执行程序中的文件读写。

| 调用 | 成功结果 | 限制 |
| --- | --- | --- |
| `fs.read_lines(path)` | `ok(lines)`，载荷为字符串数组 | UTF-8 普通文件，最多 16 MiB、65,536 行。按 LF 或 CRLF 分行，分隔符不进入数组 |
| `fs.write_lines(path, lines)` | `ok(none)` | 数组中每个元素都必须是 UTF-8 字符串。逐个保留原文并补一个 LF，全部字节合计最多 16 MiB |

空文件返回 `[]`，`"a\n\n"` 返回 `["a", ""]`，末行无 LF 也会保留。单独的 CR 属于行内容。写入空数组产生空文件。写入使用与 `write_file` 相同的同目录临时文件替换流程。文件错误、超限、非法编码和写入非字符串元素返回 `err(message)`，不替换原文件。

已知的路径或数组参数类型不符时报 E014。可直接用 `?` 匹配成功和错误分支，也可由无结果标注的函数转发。从 2.6 起可以显式转发字符串数组，例如 `read(file: string): result[[string], string] => fs.read_lines(file)`。`none` 仍不能写入结果签名。完整用例见[类型索引工具](../../examples/symbols/main.gr)。

### 工具程序的文件和数据接口

2.3 版新增 [`std/env`、`std/path` 与 `std/fs` 限量读取](03-api.md#环境变量与路径)和 [`std/json`](03-api.md#严格-json)，在该版本中仅用于命令行程序。2.4 版支持在服务中严格读取 JSON 请求体并提取字段。环境变量缺失与空字符串、对象字段缺失与 `null` 分别处理。读取失败时可用 `?` 传播错误，见[配置工具](../guides/cli.md#读取-json-配置)。

`import fs "std/fs"` 和 `import data "std/data"` 提供以下命令行接口。HTTP 服务直接或间接调用时报告 E044。除 `kind` 外均返回结果，失败时为 `err(message)`。

| 调用 | 成功结果和约束 |
| --- | --- |
| `fs.read_local(root, path)` | `ok(text)`。从可信根目录读取相对路径指向的 UTF-8 普通文件，最多 16 MiB。逐级核对大小写，拒绝符号链接和上级目录 |
| `fs.read_tree(root, dir, excluded)` | `ok(entries)`。按文件名排序深度优先遍历，每项为 `[相对目录的文件名, Base64 文本, 字节数]`。跳过点开头的文件和目录。最多 4096 个普通文件、原始内容合计 16 MiB。拒绝符号链接和指向排除文件的硬链接。排除列表中的路径相对 root |
| `data.kind(value)` | 返回 `int`、`float`、`number`、`string`、`bool`、`none`、`array`、`dict`、`object`、`record` 或 `result` 的类型名字符串 |
| `data.encode(value)` | `ok(text)`。将标量、数组、字典、对象和记录编码为 JSON。字典按对象编码，`none` 对应 null，输出最多 16 MiB |
| `data.decode_string(raw)` | `ok(text)`。解码包含双引号的 JSON 字符串字面量 |
| `data.render_html(pattern, fields)` | `ok(html)`。对可信模板和字段字典执行 HTML 上下文转义。允许字段、条件、单层列表及列表中的根字段引用，禁止调用函数和管道。渲染结果最多 16 MiB |

两个文件接口都使用 `/` 分隔相对路径，构建期间应保持目录内容稳定。模板与用户数据分开传入。组件展开和布局组合由[编译器](../guides/llvm.md)在渲染前完成。

## 2. 词汇与符号

下表列出目标语言的 11 个核心词。当前均已支持，具体边界见第一节。

| 词 | 设计语义 |
| --- | --- |
| `app` | 定义服务，允许端口引用编译期可求值的整数绑定 |
| `let` | 默认不可重新赋值。`let~ count = 0` 允许在同一执行上下文重新赋值 |
| `if`、`else` | 条件分支，条件无需外层括号 |
| `loop` | 遍历集合或通道，可写 `loop item in items { ... }` 或 `loop i, item in items { ... }` |
| `ret` | 普通函数用 `ret expr`，路由用 `ret status expr` 或 HTML 响应。在分支中沿用外层函数或路由的规则 |
| `go` | 启动并发任务 |
| `ok`、`err` | 构造成功值或错误值，也用于匹配相应分支 |
| `type` | 定义复合类型，例如 `type Token { kind, val }` |
| `none` | 表示可选值缺失，区别于错误、零和空字符串 |

`in` 仅在循环头充当上下文关键字。2.3 版的 `break`、`continue` 仅作为独立语句时控制循环，同名变量和函数仍可使用。路由方法单独计数，当前仅支持 `GET` 和 `POST`。内置函数名不计入关键词。

| 符号 | 用途 |
| --- | --- |
| `~` | 紧跟 `let` 声明可变绑定 |
| `=>` | 引出路由、函数或匹配分支。`add(a, b) => a + b` 隐式返回表达式 |
| `?` | 显式匹配结果的两个分支，或在局部声明末尾传播错误 |
| `!`、`&&`、`\|\|` | 布尔取反、短路与、短路或 |
| `<-` | 发送 `ch <- value` 或接收 `<-ch` |
| `:` | 分隔键值，或标记路由参数段 `:id` |
| `//` | 单行注释 |
| `..` | 切片区间，含起点、不含终点 |
