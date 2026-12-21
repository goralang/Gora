# v0.6.0 本地模块与多文件构建

> 这是 v0.6.0 的设计记录。现行示例见[多文件程序](../guides/modules.md)，LLVM 迁移进度见[开发计划](../../ROADMAP.md)。

**v0.6.0 已实现 P0、P1 和 P2。** 可运行[双文件函数调用](../../examples/modules.gr)和[三文件结果转发](../../examples/words.gr)，也可以[试用多文件服务的自动重启](../EXAMPLES.md)。[多文件定位工具](../../examples/positions/main.gr)使用随编译器分发的 `std/text`。v0.5.0 只能编译单个 Gora 源文件。

本版把定位工具的入口、扫描逻辑和数据类型拆开。使用者仍只需把入口路径交给 gorac。编译出的程序应与单文件版行为一致，编译错误应准确定位到出错的文件。后续词法器的迁移见[前端验收记录](frontend.md)。

## P0 · 从两个文件开始

[命令行测试](https://github.com/goralang/Gora/blob/v0.6.0/cmd/gorac/modules_test.go)在临时目录里创建以下两个文件。

`main.gr` 只负责调用公开函数。

```gora
import helper "lib/helper.gr"

main() => {
    print(helper.twice(21))
}
```

`lib/helper.gr` 可以独立声明函数。

```gora
pub twice(n) => n + n
```

第一个测试从入口目录和另一个工作目录各执行一次。第二次传入入口的绝对路径。`check` 静默成功，`emit` 的两份 Go 源码逐字节一致，`run` 和 `build` 构建的程序都输出一行 `42`，退出码为 0。删除 `helper.gr` 后，`check` 应指出 `main.gr` 第一行缺少的文件。恢复文件并去掉 `pub` 后，错误应指向调用处的 `twice`。

随后让 `lib/helper.gr` 导入同目录的 `base.gr`，验证嵌套路径的解析。再让 `base.gr` 反向导入 `helper.gr`，验证编译器能报告环路并退出。最后用调用同一函数的 HTTP 路由覆盖 `app` 入口。

### 文件与名称

- 一个 `.gr` 文件对应一个模块。导入写在文件开头，每条导入必须给出本文件内的别名和固定字符串路径。别名不能重复或与同一作用域的声明冲突。同一文件不能重复导入同一模块。
- 入口沿用现有的 `main` 或 `app` 规则。库文件只允许导入、函数和类型声明。入口负责全局初始化、视图、静态资源和路由。导入本身不执行用户代码。
- 函数和类型默认仅在本文件可见。`pub` 公开声明，调用方通过 `别名.名称` 访问。导入不会自动转发给其他文件。P0 先实现函数，P1 接入类型。
- 只在导入和公开声明的位置识别新语法。保留 `import(x)`、`pub(x)`、`let import = 41` 等已合法的写法。解析 `x.name` 时先查当前作用域，只有 `x` 绑定到模块别名时才查公开声明，普通字段访问保持原义。

### 找到文件并生成稳定的代码

1. **解析路径。** 以入口文件所在目录为根，按写下导入语句的文件所在目录解析相对路径。使用 `/` 和显式的 `.gr` 后缀。允许根内的 `./` 和 `../`，拒绝越过根目录、绝对路径、反斜杠、符号链接和非常规文件。文件名大小写须与磁盘一致。以 `std/` 开头的导入路径保留给标准库。
2. **遍历依赖。** 用相对根目录的规范路径标识本地模块。按源码中的导入顺序深度优先遍历。遇到遍历中的文件时报出闭环，遇到已完成的文件时复用结果。只读显式依赖，不扫描相邻目录中的源码。当前上限为 32 层导入、128 个依赖文件和 8 MiB 依赖源码，入口不计入。文件数和字节数按模块去重，共享子树的深度按最长路径计算。见[边界测试](https://github.com/goralang/Gora/blob/v0.6.0/internal/modules/load_test.go)。
3. **生成代码。** 按依赖先于调用者的顺序合并为一份 Go 源码。给不同模块的同名声明分配互不冲突且顺序稳定的 Go 名称。生成结果不写入绝对路径、时间戳或随机标识。把整棵目录复制到新位置，再次比较 `emit` 输出。
4. **报告错误。** 每个源码位置保留文件标识和文件内的字节偏移。缺失文件定位到导入路径，循环导入定位到闭环的那条边，并列出如 `a.gr → lib/b.gr → a.gr` 的路径。依赖中的语法或类型错误使用该文件的源码渲染。中英文诊断共用错误码和位置，字节偏移从 0 开始，行与码点列从 1 开始。

## P1 · 让同一种类型穿过多个模块

下面的简化示例把三个文件放在同一目录，验证字符串的字节范围和结果转发。仓库中的[可执行示例](../../examples/words.gr)把两个库放在 `lib/` 下，同时覆盖相对路径和具名构造。`main.gr` 和 `scan.gr` 分别用 `model` 和 `m` 指向同一个文件。即使两个别名不同，`read_word` 也应能直接返回 `scan.word` 的结果。

`model.gr` 定义公开的数据类型。

```gora
pub type Span { start: int, end: int }
pub type Token { text: string, span: Span }
pub type Diagnostic { code: string, span: Span }
```

`scan.gr` 构造带有同一种 `Span` 的成功值和错误值。

```gora
import m "model.gr"

pub word(raw): result[m.Token, m.Diagnostic] => {
    let span = m.Span(0, byte_len(raw))
    if raw == "" {
        ret err(m.Diagnostic("empty", span))
    }
    ret ok(m.Token(raw, span))
}
```

`main.gr` 转发结果并读取嵌套字段。

```gora
import scan "scan.gr"
import model "model.gr"

read_word(raw): result[model.Token, model.Diagnostic] => scan.word(raw)

main() => {
    loop raw in ["中😀", ""] {
        read_word(raw) ? {
            ok(t) => {
                print(t.text, t.span.end)
            }
            err(d) => {
                print(d.code, d.span.end)
            }
        }
    }
}
```

依次输出 `中😀 7` 和 `empty 0`。[跨模块类型测试](https://github.com/goralang/Gora/blob/v0.6.0/cmd/gorac/module_types_test.go)覆盖下列反例。

| 改动 | 预期 |
| --- | --- |
| 复制 `model.gr` 为 `other.gr`，仅让入口改为导入副本 | 类型身份由定义文件和声明名共同确定。即使字段完全相同，也要拒绝转发并指出两处定义 |
| 去掉 `Span` 的 `pub` | 公开字段不能暴露私有类型，错误定位到字段的类型引用。公开的 `result` 两个分支也遵守这一规则 |
| 把 `d.span.end` 改为 `d.span.unknown` | 在入口的错误分支定位到未知字段 |
| 在 `scan.gr` 的中文注释后写错构造参数 | 错误指向 `scan.gr` 中的参数。用含表情的同一行前缀验证列号，避免误用入口源码 |

### 命令行与开发模式

[普通编译](https://github.com/goralang/Gora/blob/v0.6.0/cmd/gorac/main.go)和[开发模式](https://github.com/goralang/Gora/blob/v0.6.0/cmd/gorac/dev.go)共用依赖加载流程。开发模式记录解析器实际读取的内容以及加载失败的路径。每次构建都会重新发现依赖，完成后再次核对文件，避免启动保存过程中的旧版本。

| 命令 | 回归测试 |
| --- | --- |
| `check`、`emit`、`build`、`run` | 对同一错误报告一致的文件和位置。`check` 不运行程序。`build -o` 不得覆盖任何已加载的源码或外部视图，包括指向同一文件的硬链接 |
| `fmt` | 无 `main` 或 `app` 的库也能单独格式化。缺少依赖不妨碍语法格式化。`-w` 和 `--check` 仅处理指定文件，保留注释与导入顺序 |
| `dev` | 用 HTTP 入口调用库函数。修改间接依赖触发重建，删除或写坏依赖保留上次可用服务，修复后自动生效。移除导入后停止监听无关文件。视图和静态资源仍相对入口目录解析 |

## P2 · 用定位工具验收标准库和发布包

首个标准库模块用 `import text "std/text"` 导入，随 gorac 一同分发，离线可用。`std/` 路径不回退到磁盘或网络。先复用已有字符串操作，保留原来的内置函数和同名声明规则。

| 调用 | 契约 | 示例结果 |
| --- | --- | --- |
| `text.byte_len(s)` | 一个字符串，返回 UTF-8 字节数 | `text.byte_len("中😀")` 为 `7` |
| `text.rune_count(s)` | 一个字符串，返回 Unicode 码点数 | `text.rune_count("中😀")` 为 `2` |
| `text.split(s, sep)` | 两个字符串，返回字符串数组。空分隔符按码点拆分 | `text.split("中😀", "")` 为 `["中", "😀"]` |

[标准库测试](https://github.com/goralang/Gora/blob/v0.6.0/cmd/gorac/text_test.go)覆盖未知模块、未知成员、参数数量和类型错误。即使入口另有 `byte_len` 函数，`text.byte_len` 仍调用标准库。标准库模块不占用本地源码预算，也不加入 `dev` 的文件监听清单。

### 可在 v0.5.0 上复现的基线

在仓库根目录用 Go 工具链和 POSIX shell 运行以下命令。换用 v0.5.0 发布包时，在解压目录里把 `go run ./cmd/gorac` 换成 `./gorac`。

```sh
input=$(mktemp) || exit 1
printf '// 中😀\nabc' > "$input"
go run ./cmd/gorac run examples/positions.gr -- "$input"
rm -f "$input"
```

下表的 `\n` 表示一个 LF 字节。退出码取自生成的可执行文件。

| 输入 | 标准输出（每行末尾有换行） | 退出码 |
| --- | --- | --- |
| `// 中😀\nabc` | `word abc 11 14 2 1` | 0 |
| `// 中😀\n  @` | `unexpected @ 13 14 2 3` | 1 |
| `// 中😀\n` | `eof 11 11 2 1` | 1 |

### 验收方法

- [入口](../../examples/positions/main.gr)处理文件与退出码，[扫描模块](../../examples/positions/scan.gr)使用 `std/text`，[类型模块](../../examples/positions/model.gr)保留原示例的全部字段。扫描规则仍只识别跳过空白和行注释后的首个 ASCII 标识符。
- 在仓库根目录运行 `go test ./cmd/gorac -run TestPositionExample -count=1`。两个版本共享[位置对照测试](https://github.com/goralang/Gora/blob/v0.6.0/cmd/gorac/positions_test.go)，对照 Go 词法器和诊断渲染结果，覆盖 CRLF、组合字符、空文件、参数错误和 65,536 字节边界。
- `python3 scripts/check.py --race` 与 `python3 scripts/package.py --native` 共用[入口和依赖清单](https://github.com/goralang/Gora/blob/v0.6.0/scripts/example_files.py)。仅对入口执行 `check`，对所有源码执行 `fmt --check`。解压测试在包外目录关闭 Go 模块下载，分别构建两个版本并核对上述三组输出和退出码。详见[发布手册](../RELEASING.md)。

远程依赖、版本选择和第三方包分发暂不排期。下一阶段用[类型索引工具](containers.md)验证容器和文件处理，继续沿用本地模块与内置标准库。
