# 运行 Gora 示例

先按[快速开始](../README.md)准备 Go 1.22+ 和编译器。下面的命令在解压目录中执行，使用 POSIX shell。从源码构建时将 `./gorac` 换为 `./bin/gorac`。

## 查看编译器词法单元（v0.9.0）

v1.0.0 发布包附带[实验性前端](../examples/frontend.gr)源码。用包内的 `gorac` 和本机 Go 工具链离线构建后，生成的 `frontend` 可独立运行。

```sh
work=$(mktemp -d)
./gorac build examples/frontend.gr -o "$work/frontend"
printf '// 中😀\r\nmain()=>{}' > "$work/input.gr"
"$work/frontend" --tokens "$work/input.gr"
```

标准输出是一个 JSON 数组，每对元素分别表示词法单元的原文和从 0 开始的 UTF-8 字节偏移。

```json
[["main",12],["(",16],[")",17],["=>",18],["{",20],["}",21],["",22]]
```

工具跳过空白和注释，保留字符串的引号与转义拼写。最后的空串表示文件结尾，偏移等于原文件字节数。只扫描指定文件，不检查语法或加载导入。需要查看空白、注释和行列时使用下方的词法查看工具。

成功返回 0。读取或扫描失败、结果超过 16 MiB 时返回 1，诊断写到标准错误。参数错误返回 2。两种失败都不会输出部分 JSON 或修改输入。上限和对照方法见[前端设计](design/frontend.md)。

## 查看入口和库的语法树（v0.9.0）

在发布包解压目录构建前端。`--ast` 用于命令行入口或 HTTP 服务，`--ast --library` 用于单个库文件。两种模式都不会执行用户代码或加载导入。

```sh
work=$(mktemp -d)
./gorac build examples/frontend.gr -o "$work/frontend"
printf 'main()=>{}' > "$work/main.gr"
printf 'pub type T{x}' > "$work/model.gr"
"$work/frontend" --ast "$work/main.gr"
"$work/frontend" --ast --library "$work/model.gr"
```

两个命令分别输出一行 JSON。`Offset` 是从 0 开始的 UTF-8 字节偏移，`Body.End` 指向右花括号。

```json
{"Functions":[{"Name":"main","Offset":0,"Public":false,"Body":{"End":9}}]}
```

```json
{"Types":[{"Name":"T","Offset":9,"Public":true,"Fields":[{"Name":"x","Offset":11,"Kind":"","KindOffset":0}]}]}
```

把上面的 `model.gr` 当作入口会在 `pub` 处报告 E076。工具不会改用另一种模式重试。

可以用同一个工具查看[站点示例](../examples/site.gr)的路由。下面的命令不启动服务，也不读取模板或静态文件。最后一行用 Python 3 提取第二条路由的模式和参数。

```sh
"$work/frontend" --ast examples/site.gr > "$work/site.json"
python3 -c 'import json, sys
route = json.load(open(sys.argv[1]))["Routes"][1]
print(route["Pattern"], route["Params"])' "$work/site.json"
```

输出为 `GET /hello/{name} ['name']`。把同一个路径注册两次可验证错误定位。以下命令的最后一步预期退出 1，标准输出为空。

```sh
printf 'app 80{GET "/"=>{}GET "/"=>{}}' > "$work/input.gr"
(cd "$work" && ./frontend --ast input.gr)
```

标准错误为 `[E009] input.gr:1:23 [22, 25)`。字节范围包含第二个路径的引号，结束位置不包含在内。

要验证工具能解析自己的源码，继续运行以下命令。两个文件分别记录入口和解析模块的抽象语法树。

```sh
"$work/frontend" --ast examples/frontend.gr > "$work/entry.json"
"$work/frontend" --ast --library examples/frontend/parser.gr > "$work/parser.json"
```

JSON 用于[前端对照测试](design/frontend.md)，字段仍可能随开发调整。需要验证名称、类型和导入关系时使用 `gorac check`。

## 用 gorafmt 格式化单个文件（v0.8.0）

发布包包含 [gorafmt](../examples/gorafmt/main.gr) 的入口和库源码。以下命令在 v1.0.0 解压目录执行，需要本机 Go 1.22+。在源码仓库可将 `./gorac` 换成 `go run ./cmd/gorac`。构建完成后，`gorafmt` 可以单独复制到其他目录运行。

```sh
work=$(mktemp -d)
./gorac build examples/gorafmt/main.gr -o "$work/gorafmt"
printf '// 中文😀\r\nmain()=>{let~ n= - 2 // 数值\r\nprint("a // b",n+1)}' > "$work/input.gr"
"$work/gorafmt" "$work/input.gr" > "$work/formatted.gr"
cat "$work/formatted.gr"
"$work/gorafmt" --check "$work/formatted.gr"
"$work/gorafmt" --check examples/gorafmt/main.gr
```

预期输出如下，两个检查命令都应静默退出并返回 0。

```gora
// 中文😀
main() => {
    let~ n = -2 // 数值
    print("a // b", n + 1)
}
```

`--check` 遇到格式差异时只输出输入路径并返回 1。语法错误或读取失败也返回 1，诊断写入标准错误，标准输出为空。参数错误返回 2。两种模式均只读，重定向时请使用不同的输出路径。批量检查和原地写回继续使用 `gorac fmt`。

## 查看词法单元与还原原文（v0.8.0）

在发布包解压目录构建[词法查看工具](../examples/gorafmt/tokens.gr)。它用 [Gora 词法器](../examples/gorafmt/lexer.gr)扫描单个 UTF-8 文件，不解析语句，也不加载被扫描文件的依赖。

```sh
work=$(mktemp -d)
./gorac build examples/gorafmt/tokens.gr -o "$work/tokens"
printf '// 中😀\r\nlet~ a="a // b"' > "$work/input.gr"
"$work/tokens" "$work/input.gr"
```

各列依次为种类、起始字节、结束字节（不含）、起始行、起始列和原文。最后一列用竖线标出边界，反斜杠、CR、LF 和制表符以转义形式显示。

```text
comment 0 11 1 1 |// 中😀\r|
space 11 12 1 7 |\n|
word 12 15 2 1 |let|
symbol 15 16 2 4 |~|
space 16 17 2 5 | |
word 17 18 2 6 |a|
symbol 18 19 2 7 |=|
string 19 27 2 8 |"a // b"|
eof 27 27 2 16 ||
```

`--restore` 按顺序拼回所有片段，保留原始字节。下面的 `cmp` 成功时没有输出。

```sh
"$work/tokens" --restore examples/gorafmt/lexer.gr > "$work/copy.gr"
cmp examples/gorafmt/lexer.gr "$work/copy.gr"
```

两种模式均不修改输入。成功退出 0，参数错误退出 2。读取或扫描失败时退出 1，标准输出为空。词法错误写入标准错误，例如 `[E001] input.gr:1:22 [26, 27)`。原型的资源上限与对照方法见[格式化器设计](design/gorafmt.md)。

## 原样输出源码和查看码点位置（v0.8.0）

在解压目录运行[源码扫描示例](../examples/source.gr)，测试输入放在临时目录。

```sh
work=$(mktemp -d)
printf '中😀\r\nx' > "$work/input.gr"
./gorac run examples/source.gr -- "$work/input.gr" > "$work/copy.gr"
cmp "$work/input.gr" "$work/copy.gr"
./gorac run examples/source.gr -- --spans "$work/input.gr"
```

默认模式保留 CRLF 和末尾无换行的状态，`cmp` 成功时没有输出。`--spans` 模式按顺序输出每个码点的起始字节、结束字节（不含）、行和列，最后显示 EOF。

```text
char 0 3 1 1
char 3 7 1 2
char 7 8 1 3
char 8 9 1 4
char 9 10 2 1
eof 10 10 2 2
```

输入必须是最多 16 MiB 的 UTF-8 普通文件。读取失败时标准输出为空，原因写入标准错误，退出码为 1。参数数量错误退出 2。此示例只验证文本和位置，尚不判断语法或调整格式。

## 从源码生成类型索引（v0.7.0）

在 v1.0.0 发布包解压目录执行以下命令。请选择可替换的输出文件，示例会在成功时覆盖 `index.txt`。

```sh
./gorac check examples/symbols/main.gr
./gorac run examples/symbols/main.gr -- examples/positions/model.gr index.txt
cat index.txt
```

```text
Span start end line column
Token text span
Diagnostic code text span
```

[入口](../examples/symbols/main.gr)调用 `fs.read_lines` 读取[输入文件](../examples/positions/model.gr)，[解析模块](../examples/symbols/parse.gr)用[词法单元和节点](../examples/symbols/model.gr)表示声明。工具按源码顺序遍历声明树，最后用 `fs.write_lines` 写出索引。

工具只接受单行的 `[pub] type 名称 { 字段: 类型, ... }`，忽略空行与整行 `//` 注释。一个类型至少有一个字段，每个字段都需要类型名。只识别 ASCII 标识符，不解析函数、导入或多行声明，也不检查类型引用是否存在。

在输入副本第四行重复第一行，会打印 `duplicate type Span 4 10`。行列从 1 开始，列按 Unicode 码点计。参数数量错误退出 2，文件或声明错误退出 1，成功退出 0。失败后原有索引保持不变，空输入成功生成空文件。

## 按写入顺序读取字典（v0.7.0）

在 v1.0.0 发布包解压目录运行[字典示例](../examples/dict.gr)。

```sh
./gorac fmt --check examples/dict.gr
./gorac check examples/dict.gr
./gorac run examples/dict.gr
```

```text
2 4 Token,Span
true false true
```

`Token` 的行号从 2 改为 4，先前保存的字典仍读到 2。覆盖不会把 `Token` 移到 `Span` 后面。`Span` 显式存了 `none`，`Other` 从未写入，只有前者通过 `dict.has` 检查。

## 按节点编号遍历声明树（v0.7.0）

[tree.gr](../examples/tree.gr) 从[节点库](../examples/lib/node.gr)读取两个字段节点。`fields[] = len(nodes)` 先记下下一个节点的编号，`nodes[] = node` 再加入节点。`fields` 是子列表的局部副本，完成后用 `children[0] = fields` 写回。

```sh
./gorac fmt --check examples/tree.gr examples/lib/node.gr
./gorac check examples/tree.gr
./gorac run examples/tree.gr
```

输出应为 `Token text span`。把 `fields` 改成只读的 `let` 后，追加语句会报 E013。数组追加、替换和快照规则见[语言规范](spec/01-language.md)。

## 在两个文件之间调用函数

[modules.gr](../examples/modules.gr) 通过 `import helper "lib/helper.gr"` 加载[库文件](../examples/lib/helper.gr)，调用 `helper.twice(21)` 并打印 `42`。这个示例需要 v0.6.0。在发布包解压目录运行。

```sh
./gorac fmt --check examples/modules.gr examples/lib/helper.gr
./gorac check examples/modules.gr
./gorac run examples/modules.gr
```

编译时只传入口文件。库中的 `pub twice(n) => n + n` 去掉 `pub` 后，入口的 `twice` 调用处会报告 E083。导入路径和限制见[语言规范](spec/01-language.md)。

## 跨模块转发成功值和错误值

在 v0.6.0 发布包解压目录运行[三文件示例](../examples/words.gr)。[扫描模块](../examples/lib/scan.gr)和入口分别用 `m` 和 `model` 导入[同一个类型库](../examples/lib/model.gr)。`read_word` 直接转发 `scan.word` 的结果，入口再读取成功值或错误值的 `span.end`。

```sh
./gorac check examples/words.gr
./gorac run examples/words.gr
```

```text
中😀 7
empty 0
```

第一行的 `7` 是字符串占用的 UTF-8 字节数。第二次传入空字符串，扫描模块返回 `Diagnostic`，错误分支输出错误码和结束偏移。

### 试用多文件服务的自动重启

在发布包解压目录新建 `preview.gr`，写入下面的服务。示例需要 v0.6.0 和空闲的 8080 端口。

```gora
import scan "examples/lib/scan.gr"

app 8080 {
    GET "/:text" (r) => {
        scan.word(r.text) ? {
            ok(t) => ret 200 t
            err(d) => ret 400 d
        }
    }
}
```

运行 `./gorac --lang=zh dev preview.gr`，看到 `serving` 后访问 [http://127.0.0.1:8080/abc](http://127.0.0.1:8080/abc)。响应中 `span.end` 为 `3`。在 `examples/lib/model.gr` 中把 `Span` 暂时改为私有类型，保存后会出现 E086，已有服务仍然可用。恢复 `pub type Span` 并保存，等待新的 `serving` 提示。无需修改 `preview.gr`。按 Ctrl+C 停止服务。

## 从一条路由到并发请求

下表中的七个示例都监听 8080 端口。每次用 `./gorac run examples/main.gr` 的形式启动一个文件，在另一个终端运行 `curl -i http://127.0.0.1:8080/ping`，按表替换文件名和路径。切换前按 Ctrl+C 停止服务。

| 文件 | 练习内容 | GET 路径 | 预期结果 |
| --- | --- | --- | --- |
| [main.gr](../examples/main.gr) | 返回 JSON | `/ping` | 200，`{"status":"ok"}` |
| [expressions.gr](../examples/expressions.gr) | 变量与编译期求值 | `/sum` | 200，`{"result":30}` |
| [functions.gr](../examples/functions.gr) | 函数与分支 | `/score`、`/missing` | 得分 75，等级 `pass`。第二条返回 404 |
| [results.gr](../examples/results.gr) | 匹配 `ok` 和 `err` | `/user/1`、`/user/2` | 200 返回用户，404 返回访客名 `guest` |
| [requests.gr](../examples/requests.gr) | 读取路径参数 | `/user/1`、`/user/2` | 同一条动态路由分别返回 200 和 404 |
| [channels.gr](../examples/channels.gr) | 遍历数组和通道 | `/numbers`、`/stream` | 两次求和分别为 10 和 6 |
| [text.gr](../examples/text.gr) | Unicode 切片与拼接 | `/sample` | `prefix` 为 `你好`，`joined` 为 `two/three/four` |

## 验证 POST 和错误分支

启动 `examples/requests.gr`。下面三次请求只改变 JSON 请求体。

```sh
url=http://127.0.0.1:8080/hello/Gora
curl -i -H 'Content-Type: application/json' -d '{"greeting":"你好"}' "$url"
curl -i -H 'Content-Type: application/json' -d '{}' "$url"
curl -i -H 'Content-Type: application/json' -d '{"greeting":42}' "$url"
```

三次请求依次返回 200、400、500。第一条返回 `{"message":"你好, Gora"}`。第二条读取不到字段。第三条能够读取数字，但数字与字符串拼接时出现运行时类型错误。首次读取 `req.json` 时，单个 JSON 对象连同空白最多为 1 MiB，超限返回 413。

切换到 `examples/channels.gr`，向服务提交一组整数。路由启动请求内任务求和，通过通道取回结果，响应中 `sum` 为 10，`count` 为 3。

```sh
curl -i -H 'Content-Type: application/json' -d '{"numbers":[2,3,5]}' http://127.0.0.1:8080/sum
```

切换到 `examples/text.gr`，传入空白字符串。命名类型 `Token` 的字段 `kind` 为 `empty`，`none` 序列化为 JSON 的 `null`。

```sh
curl -i -H 'Content-Type: application/json' -d '{"text":" "}' http://127.0.0.1:8080/token
```

## 试用字段标注

[fields.gr](../examples/fields.gr) 需要 v0.5.0 或更高版本。在发布包解压目录运行。

```sh
./gorac check examples/fields.gr
./gorac run examples/fields.gr
```

两行输出分别是 `你好 2 false` 和 `Gora 4 false`。`Span(0, 2)` 按声明顺序传参，`Span { end: 6, start: 2 }` 按字段名传参。区间按码点计数。`Token` 同时使用三种标注和未标注的 `note`，只有 `note` 可以接收 `none`。把副本中的 `Span(0, 2)` 改为 `Span("0", 2)`，运行 `check` 可看到 E071 定位到 `"0"`。

## 传递带位置的诊断

[diagnostics.gr](../examples/diagnostics.gr) 需要 v0.5.0 或更高版本。它通过 `read_word` 转发 `word` 的结果。成功值 `Token` 和错误值 `Diagnostic` 都包含一个 `Span`，用于保存调用者提供的字节范围。

```sh
./gorac check examples/diagnostics.gr
./gorac run examples/diagnostics.gr
```

```text
abc 11 14
empty 缺少单词 11 11
```

在副本中将 `t.text` 改为 `t.message`，运行 `check` 会得到 E029。将 `read_word` 的错误类型单独改为 `string`，它转发的错误与声明不符，检查会报告 E075。这里使用固定位置。下面的例子从文本中计算位置。

## 从文件计算 UTF-8 字节范围

[positions.gr](../examples/positions.gr) 需要 v0.5.0 或更高版本。在发布包解压目录构建后运行。

```sh
work=$(mktemp -d)
./gorac build examples/positions.gr -o "$work/positions"
printf '// 中😀\nabc' > "$work/input.txt"
"$work/positions" "$work/input.txt"
# word abc 11 14 2 1
```

末尾四个数字依次是起始字节、结束字节（不含）、起始行和起始列。注释连同换行占 11 个字节，`abc` 的字节范围是 `[11, 14)`。行列从 1 开始，列按码点计算。下面两个例子都返回退出码 1。

```sh
printf '// 中😀\n  @' > "$work/input.txt"
"$work/positions" "$work/input.txt"
# unexpected @ 13 14 2 3
printf '// 中😀\n' > "$work/input.txt"
"$work/positions" "$work/input.txt"
# eof 11 11 2 1
```

### 用多文件版本复现同一结果

在 v0.6.0 发布包解压目录运行下列命令。[入口](../examples/positions/main.gr)读取文件并设置退出码，[扫描模块](../examples/positions/scan.gr)导入 `std/text` 并返回 `result[model.Token, model.Diagnostic]`，[类型模块](../examples/positions/model.gr)定义两种结果共用的 `Span`。

```sh
work=$(mktemp -d)
./gorac build examples/positions/main.gr -o "$work/positions"
printf '// 中😀
abc' > "$work/input.txt"
"$work/positions" "$work/input.txt"
# word abc 11 14 2 1
```

可以用上面的 `unexpected` 和 `eof` 输入继续测试。列号按 `text.rune_count` 计算，字节范围按 `text.byte_len` 计算，`text.split` 用于拆分行和单个码点。标准库随编译器提供，构建时只需本地 Go 工具链和三个 `.gr` 文件。

两个版本都接受一个不超过 64 KiB 的 UTF-8 文件。它跳过空格、制表符、回车、换行和 `//` 行注释，读取第一个 ASCII 标识符后停止。首字符必须为英文字母或下划线，后续还可包含数字。只检查这一种词法单元，数字开头、标点和引号等字符都按 `unexpected` 报告。找到标识符返回 0，遇到意外字符、文件结尾、输入过大或读取失败返回 1，参数数量错误返回 2。

## 运行命令行工具

[copy.gr](../examples/copy.gr) 将 `--` 后的两个路径作为输入和输出。用临时目录验证按码点计数和文件内容。

```sh
work=$(mktemp -d)
printf '你好Gora' > "$work/input.txt"
./gorac run examples/copy.gr -- "$work/input.txt" "$work/output.txt"
cmp "$work/input.txt" "$work/output.txt"
```

程序应报告复制了 6 个码点，`cmp` 成功时没有输出。省略两个路径会打印用法并返回退出码 2。文件读写失败返回 1。

## 保存并自动重启

从 v0.4.0 起支持 `gorac dev`。从仓库根目录执行下面的命令。若使用已解压的发布包，直接运行 `./gorac --lang=zh dev examples/site.gr`。

```sh
go build -o bin/gorac ./cmd/gorac
./bin/gorac --lang=zh dev examples/site.gr
```

1. 看到 `serving` 后，打开[首页](http://127.0.0.1:8080/)和[文章列表](http://127.0.0.1:8080/articles)。开发模式只绑定本机 IPv4 地址。
2. 在 [nav.html](../examples/views/components/nav.html) 中将“文章”改为“站点文章”并保存。等终端出现新的进程号，再刷新两页。修改 [site.css](../examples/assets/site.css) 也会触发重建。
3. 试着把 [greeting.html](../examples/views/greeting.html) 的 `{{.name}}` 改成 `{{.missing}}`。此时终端应报告 E047，原服务仍能响应。还原该占位符并保存后，新进程会自动启动。
4. 还原示例文件，按 Ctrl+C 停止服务。监听范围和端口冲突处理见[编译器手册](spec/02-compiler.md)。

## 在同一个服务提供 HTML、静态资源和 JSON

当前 [site.gr](../examples/site.gr) 需要 v0.4.0 或更高版本。停止其他服务后，从仓库根目录运行 `go run ./cmd/gorac run examples/site.gr`。在发布包解压目录运行 `./gorac run examples/site.gr`。v0.3.0 包内的旧示例使用[字符串视图](https://github.com/goralang/Gora/blob/v0.3.0/examples/site.gr)。

`site.gr` 声明了 `view greeting layout base => file "views/greeting.html"`。编辑 [greeting.html](../examples/views/greeting.html) 中的标题即可同时修改两条路由。不要将模板放进公开的 `assets` 目录。访问 `/views/greeting.html` 会返回 404。

首页传入固定的 `"Gora"`，问候页传入 `req.name`，两条路由都引用文件顶部的 `greeting`。可先比较 `/` 和 `/hello/Gora` 的响应正文，再试带特殊字符的名字。

```sh
curl -i http://127.0.0.1:8080/
curl -i 'http://127.0.0.1:8080/hello/%3Cb%3E%26'
curl -i http://127.0.0.1:8080/api/ping
```

前两个响应的类型均为 `text/html; charset=utf-8`。首页显示“你好，Gora”。第二个请求把 `<b>&` 作为名字传入，页面包含 `<h1>你好，&lt;b&gt;&amp;</h1>`，浏览器会显示名字中的尖括号。第三个响应仍为 JSON，内容是 `{"status":"ok"}`。

### 验证布局和组件复用

站点的[共享布局](../examples/views/layouts/base.html)使用 `{{content}}` 放入正文，前后分别引用[导航](../examples/views/components/nav.html)和[页脚](../examples/views/components/footer.html)。[列表模板](../examples/views/articles.html)两次引用[卡片组件](../examples/views/components/card.html)，分别传入两组标题和路径字段。两篇文章复用同一个[详情模板](../examples/views/article.html)。

```sh
curl -i http://127.0.0.1:8080/articles
curl -i http://127.0.0.1:8080/articles/layouts
curl -i http://127.0.0.1:8080/articles/components
curl -i http://127.0.0.1:8080/articles/missing
```

前三个请求返回 200，最后一个返回带导航和页脚的 404 页面。将 `nav.html` 中的“文章”改成“站点文章”，使用 `dev` 时等待自动重启，使用 `run` 时停止并重新运行服务。确认首页与以上四个页面的导航同步更新。

### 预览文章的标签列表

[文章模板](../examples/views/article.html) 根据 `showTags` 决定是否显示标签区。`range` 将每个标签传给 `tag` 组件，空列表使用 `else` 提示。运行示例站点后，向 `/preview` 发送以下请求即可预览 HTML，服务不会保存文章。

```sh
curl -i -H 'Content-Type: application/json' \
  -d '{"title":"第一篇文章","body":"正文","showTags":true,"tags":["Gora","A&B"]}' \
  http://127.0.0.1:8080/preview
```

| 修改请求字段 | 预期响应 |
| --- | --- |
| 按原样发送 | 200，正文包含 `<li>Gora</li><li>A&amp;B</li>` |
| `"tags":[]` | 200，标签区显示“暂无标签” |
| `"showTags":false` | 200，正文中没有标签区。仍需提供 `tags` 字段 |
| `"showTags":"false"` | 500，字符串不能作为模板布尔条件 |
| `"tags":[{"name":"Gora"}]` | 400，逐字段读取 JSON 数组只接受支持的标量 |

### 静态资源与独立部署

首页和问候页都通过 `/assets/site.css` 加载[样式表](../examples/assets/site.css)。`static "/assets" => "assets"` 左边是 URL 前缀，右边是相对于 `site.gr` 的目录。下面三次请求应分别返回 200 和 CSS 正文、200 和响应头、404。

```sh
curl -i http://127.0.0.1:8080/assets/site.css
curl -I http://127.0.0.1:8080/assets/site.css
curl -i http://127.0.0.1:8080/assets/missing.css
```

在源码仓库运行 `go run ./cmd/gorac build examples/site.gr -o bin/site` 后，可以将 `bin/site` 单独复制到其他目录运行。修改 HTML 或 CSS 后重新构建，使用 `gorac run` 时停止并重新运行即可。

## 验证跨域 JSON 请求

保持 [site.gr](../examples/site.gr) 运行。示例允许 `http://localhost:5173`。先模拟浏览器在发送 JSON 前的预检，再验证实际请求。

```sh
url=http://127.0.0.1:8080/api/echo
curl -i -X OPTIONS "$url" \
  -H 'Origin: http://localhost:5173' \
  -H 'Access-Control-Request-Method: POST' \
  -H 'Access-Control-Request-Headers: content-type'

curl -i "$url" \
  -H 'Origin: http://localhost:5173' \
  -H 'Content-Type: application/json' \
  -d '{"name":"Gora"}'
```

第一次返回 204，允许的方法是 POST，允许的请求头是 Content-Type。第二次返回 200 和 `{"received":{"name":"Gora"}}`。两次响应都应包含 `Access-Control-Allow-Origin: http://localhost:5173`。

只把来源端口改为 5174，再次预检。

```sh
curl -i -X OPTIONS "$url" \
  -H 'Origin: http://localhost:5174' \
  -H 'Access-Control-Request-Method: POST' \
  -H 'Access-Control-Request-Headers: content-type'
```

预期返回 403，响应中没有跨域许可头。`curl` 不执行浏览器的跨域限制，直接发出 POST 仍可能得到 200。可用[语言规范](spec/01-language.md)核对允许来源和请求头的规则。
