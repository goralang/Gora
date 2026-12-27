# Gora 语法教程

每节都是一个完整文件。把当前代码保存为 `demo.gr`，先执行 `./gorac check demo.gr`，再用 `./gorac run demo.gr` 运行。最后一节使用 `dev`。安装包用户可用 [gorac 的安装路径](guides/llvm.md)，Windows 使用 `gorac.exe`。

## 1. 绑定、函数与分支

```gora
double(n) => n * 2

main() => {
    let scores = [4, 7, 10]
    let~ total = 0
    loop score in scores {
        if score >= 7 {
            total = total + double(score)
        }
    }
    print(total)
}
```

输出 `34`。`double` 的函数体只有一个表达式，结果直接返回。块函数要返回值时写 `ret 值`。`loop` 依次取出每一项，`if` 只让 7 和 10 参与计算。试把 `let~ total` 改成 `let total`，检查器会指出后面的重新赋值。

## 2. 字符串、数组与切片

```gora
main() => {
    let word = "中😀"
    print(len(word), byte_len(word), word[1])
    let~ items = ["a", "b"]
    items[] = "c"
    print(join(items[1..3], "/"))
}
```

依次输出 `2 7 😀` 和 `b/c`。字符串下标按 Unicode 码点计算，`byte_len` 才计算 UTF-8 字节数。`items[] = value` 追加一项。切片 `[1..3]` 包含下标 1 和 2，省略右端点可写成 `[1..]`。

还可以写 `type BookList { titles: [string], checked: [bool] }`，用 `BookList(["Gora"], [true])` 构造。2.6 会检查两个字段的元素类型，列表长度是否相同由程序判断。详见[一维数组标注](spec/01-language.md#一维数组标注)。

2.7 也可以把同一本书的信息放在一起。先声明 `type Book { title: string, checked: bool }`，再写 `type Shelf { books: [Book] }`。用 `let shelf = Shelf([Book("Gora", true)])` 构造书架，第一本书的标题是 `shelf.books[0].title`。参见[命名记录数组](spec/01-language.md#命名记录数组)。

2.8 可以用 `loop i, book in shelf.books { print(i, book.title) }` 同时取到下标和元素。跳过某本书不会让后面的书重新编号。只需要书名时可以省略 `i,`。更多例子见[带下标的循环](spec/01-language.md#带下标的循环)。

## 3. 记录、字典与缺失值

```gora
import dict "std/dict"

type Book { title: string, pages: int }

main() => {
    let book = Book("Gora", 80)
    let~ index = dict.new()
    index[book.title] = book.pages
    print(index["Gora"], index["Other"] == none)
}
```

输出 `80 true`。记录的字段固定，构造时检查标注的类型。字符串键在运行时才确定时可以用字典。缺键返回 `none`。若字典可能显式存入 `none`，用 `dict.has(index, key)` 区分两种情况。

2.9 还可用 `len(index)` 取得键数，或写 `loop key, value in index { print(key, value) }`，按[键的首次插入顺序](spec/01-language.md#遍历字典)读取。

从 2.10 起，在文件顶部导入 `import sort "std/sort"` 后，`sort.asc([3, 1, 3])` 返回 `[1, 3, 3]`，`sort.indices_desc([3, 1, 3])` 返回 `[0, 2, 1]`。两个 3 的原下标 0 和 2 顺序不变。参见[按排序后的下标遍历](spec/01-language.md#按排序后的下标遍历)。

`import` 必须写在其他声明前。标准库以 `std/` 开头。本地导入如 `import helper "lib/helper.gr"`，相对当前源文件解析，库用 `pub` 公开成员。对照[入口](../examples/modules.gr)和[库文件](../examples/lib/helper.gr)阅读。

## 4. 成功与失败

```gora
half(n): result[int, string] => {
    if n % 2 != 0 {
        ret err("odd")
    }
    ret ok(n / 2)
}

main() => {
    loop n in [8, 9] {
        half(n) ? {
            ok(value) => { print(value) }
            err(reason) => { print(reason) }
        }
    }
}
```

依次输出 `4` 和 `odd`。`result[int, string]` 约定成功时带整数，失败时带字符串。显式匹配对左边求值一次，必须写全两个分支。分支内的变量只在本分支可见。参见[文件读写](guides/cli.md)。

从 2.1 起，在文件开头写入 `import num "std/num"` 后，可以在返回 `result[int, string]` 的函数里写 `let n = num.parse_int(text)?`。解析成功后，`n` 就是整数。失败时函数直接返回原错误。若要在本层处理失败，仍用上面的双分支写法。

[配置检查工具](guides/cli.md#检查端口配置)展示了如何组合这两种写法。输入校验时还可以写 `len(parts) == 2 && parts[1] != ""`。只有字段数正确时才读取第二项。`||` 在左侧为真时跳过右侧，`!` 对布尔值取反。详见[语言规范](spec/01-language.md#变量与表达式)。

## 5. 路由、任务与响应

```gora
app 8080 {
    GET "/hello/:name" (req) => {
        let replies = chan()
        let name = req.name
        go {
            replies <- "Hello, " + name
        }
        let message = <-replies
        ret 200 { greeting: message }
    }
}
```

执行 `./gorac dev demo.gr`，在另一个终端运行 `curl http://127.0.0.1:8080/hello/Ada`。响应为 `{"greeting":"Hello, Ada"}`。按 Ctrl+C 停止服务。

`:name` 匹配一段路径。`go` 启动请求内任务，`replies <- 值` 发送，`<-replies` 接收。这里用通道演示结果传递，简单拼接也可直接在路由中完成。任务不能直接读取请求体，需要时先在路由里取值。每条路由的所有路径都必须返回响应。

接下来可以[构建站点](guides/site.md)、查阅[语法和运行时边界](spec/01-language.md)，或根据[错误码](spec/02-compiler.md)定位问题。
