# LLVM 后端 · v1.6.0

`gorac --backend=llvm` 把 [Gora IR](../design/ir.md) 直接转换成可读的 LLVM IR。`check` 和 `emit` 可离线使用，无需安装 LLVM。`build` 和 `run` 由 Clang 读取 `.ll`、生成机器码并调用系统链接器。生成的程序仅需平台的 C 运行库。1.x 默认后端仍为 Go。

v1.3.0 稳定包没有 LLVM 选项。请使用当前源码或同版候选包。v2.0.0 将只保留由 Gora 实现的 LLVM 工具链，详见[实施与验收](../design/llvm.md)和[旧项目迁移](../MIGRATING.md)。

## 试用

从源码试用时，在仓库根目录执行 `go build -o bin/gorac ./cmd/gorac`，并将下方 `./gorac` 换成 `./bin/gorac`。在候选包解压目录中可直接执行。

```sh
./gorac --backend=llvm check examples/modules.gr
./gorac --backend=llvm emit examples/modules.gr > modules.ll
./gorac --backend=llvm build examples/modules.gr -o modules
./gorac --backend=llvm run examples/modules.gr
```

最后一条命令输出 `42`。可以对照 `./gorac ir examples/modules.gr` 的调用指令，查看 `modules.ll` 中对应的 `call`。命令行程序入口为 `main`，Gora 函数使用模块编号区分同名声明。

构建需要能读取不透明指针 `ptr` 的 Clang、系统链接器及 C 运行库。可将 `CLANG` 设置为编译器的可执行路径。Windows 使用原生架构的 Visual Studio 开发环境与 `clang.exe`。Linux 和 macOS 使用 POSIX 输出接口。生成的 `.ll` 已包含所选系统的运行时，跨系统时需重新生成。编译或链接失败会保留已有目标程序。

## 整数与控制流

将以下程序保存为 `sum.gr`，执行 `./gorac --backend=llvm run sum.gr`，输出 `8`。

```gora
sum(values) => {
    let~ total = 0
    loop n in values {
        if n > 0 {
            total = total + n
        }
    }
    ret total
}

main() => {
    print(sum([3, -2, 5]))
}
```

| 范围 | 当前行为 |
| --- | --- |
| 标量 | int64、布尔值、`none`。支持算术、比较、相等判断与一元负号。除法向零截断。 |
| 函数 | 参数、返回值、跨模块调用、递归、局部和文件级绑定、`let~` 重新赋值。调用深度上限为 128。 |
| 分支与循环 | `if`、`else`、嵌套循环和提前返回。可按码点遍历字符串，按元素遍历数组。重新绑定原变量不会改变当前迭代序列。 |
| 输出和退出 | `print` 从左到右完成实参求值，再写出整行。`exit` 接受 0 至 255。 |

整数溢出、除零、下标越界、错误的动态类型和资源超限会报告运行时错误并退出 1。最小整数除以 `-1` 会溢出，取余结果为 0。

## 值与容器

在解压目录运行 `./gorac --backend=llvm run examples/words.gr`，输出 `中😀 7` 和 `empty 0`。第一个结果保存了单词的 UTF-8 字节范围，第二个结果保留了错误码和位置。

| 能力 | 语义 | 示例 |
| --- | --- | --- |
| 文本 | `len`、下标、切片和循环按 Unicode 码点。`byte_len` 和 `std/text.byte_slice` 按字节处理，切片两端必须是完整码点的边界。支持比较相等、拼接、大小写、分类、查找、替换、拆分、连接和去除首尾空白 | [fields.gr](../../examples/fields.gr) |
| 数组 | 支持嵌套、半开切片、`push`、`xs[] = v` 和 `xs[i] = v`。修改保持别名及迭代中的快照，容器嵌套最多 64 层 | [tree.gr](../../examples/tree.gr) |
| 字典 | `std/dict` 按首次插入顺序枚举键。缺键读取返回 `none`，用 `has` 区分已存入的 `none` | [dict.gr](../../examples/dict.gr) |
| 对象与记录 | 位置或具名构造、字段访问、类型标注、跨模块类型身份和 `std/data.kind` | [words.gr](../../examples/words.gr) |
| 结果 | 支持 `ok`、字符串错误、带签名的结构化错误、匹配、跨函数转发和提前返回 | [diagnostics.gr](../../examples/diagnostics.gr) |

下例中 `saved` 保留原内容。输出为 `[中 😀] [新 😀 值]`。

```gora
main() => {
    let~ xs = split("中😀", "")
    let saved = xs
    xs[0] = "新"
    xs[] = "值"
    print(saved, xs)
}
```

## 当前限制

单个文本结果和输出行上限为 16 MiB，容器按展开大小检查预算。文件、命令行参数、标准流接口、JSON 编解码、模板、HTTP 和并发等仍超出支持范围。未支持的指令会报告双语 E089，包括未调用的函数和未选中的分支。请显式选择 Go 或 C++17 后端运行完整语言示例。

## 自举编译器

[用 Gora 编写的编译器](bootstrap.md)也能检查并输出 LLVM IR。它仍由 Go 或 C++17 后端构建。下例的末尾参数 `.` 指向含 `internal/llvm/` 的同版源码或解压目录，须同时保留 `runtime.ll`、`values.ll` 和对应平台的输出接口。

```sh
./gorac build examples/gorac.gr -o gorac-gr
./gorac-gr --backend=llvm check examples/modules.gr
./gorac-gr --backend=llvm emit examples/modules.gr . > modules.ll
clang -O1 -Wno-override-module modules.ll -o modules
```

`gorac-gr` 默认写出 POSIX 版本，生成 Windows 版本时额外传入 `--target=windows`。引导编译器 `gorac` 自动按自身平台选择。LLVM 原型尚不能编译 `examples/gorac.gr` 自身。
