# 查看词法单元和语法树

[全部示例](../EXAMPLES.md) · [安装与构建](../../README.md)

## 查看编译器词法单元

[frontend.gr](../../examples/frontend.gr) 只输出词法单元、语法树和诊断。查看语义分析后的程序请用 `gorac ir`。

用包内的 `gorac` 和 Clang 构建一次，即可单独运行这个工具。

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

工具跳过空白和注释，保留字符串的引号与转义拼写。最后的空串表示文件结尾，偏移等于原文件字节数。只扫描指定文件，不检查语法或加载导入。需要查看空白、注释和行列时使用[词法查看工具](tools.md#查看词法单元与还原原文)。

成功返回 0。读取、扫描失败或结果超过 16 MiB 时返回 1，诊断写到标准错误。参数错误返回 2。失败时不会输出部分 JSON 或修改输入。

## 查看入口和库的语法树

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

可以用同一个工具查看[站点示例](../../examples/site.gr)的路由。下面的命令不启动服务，也不读取模板或静态文件。以下示例使用 2.2 新增的 `data.decode` 提取第二条路由的模式和参数。

```sh
"$work/frontend" --ast examples/site.gr > "$work/site.json"
cat > "$work/route.gr" <<'GORA'
import data "std/data"
import io "std/io"

main() => {
    io.read_line() ? {
        ok(line) => {
            data.decode(line) ? {
                ok(ast) => {
                    let route = ast["Routes"][1]
                    print(route["Pattern"], route["Params"])
                }
                err(reason) => {
                    print(reason)
                }
            }
        }
        err(reason) => {
            print(reason)
        }
    }
}
GORA
./gorac run "$work/route.gr" < "$work/site.json"
```

输出为 `GET /hello/{name} [name]`。把同一个路径注册两次可验证错误定位。以下命令的最后一步预期退出 1，标准输出为空。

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

2.9 的 `./gorac ir examples/receiving/main.gr` 保留双变量循环的第三项。`loop sku, total in counts` 的第三项为 `"sku"`，在已知字典上读取该绑定得到字符串。输入未标注时，调试 IR 的 `kind` 可能为空，执行时由实际容器决定。

2.10 可运行 `./gorac ir examples/receiving/rank.gr`，搜索 `std/sort.indices_desc`。它是参数个数为 1、结果为 `[int]` 的 `intrinsic`。调试 IR 仍用字节偏移，语言服务按编辑器的 UTF-16 坐标返回[选区范围](lsp.md#逐层扩大选区)。

也可以用 `./gorac ir examples/inventory/main.gr` 查看[带下标的循环](../spec/01-language.md#带下标的循环)在校验库中的表示。`loop i, row in doc` 对应的动作数组中，第一项的 `op` 是 `loop`、`name` 是 `row`，第二项包含右侧表达式，第三项是下标名 `"i"`。单变量循环仍只有前两项。

这里的 JSON 仅供调试，字段可能随实现调整。验证名称、类型和导入关系请使用 `gorac check`。
