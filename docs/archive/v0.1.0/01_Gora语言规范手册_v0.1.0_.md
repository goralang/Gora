# 01_Gora 语言规范手册（v0.1.0）

- **语言名称**：Gora（后缀名 `.gr`）
- **所属组织**：`goralang`（`github.com/goralang/gora`）
- **定位**：极简、低英语门槛、融合 Go 与 Rust 优点、面向后端与全栈演进的编程语言。

## 一、设计原则

1. **视觉极简**：无分号 `;`，条件判断不强制加括号，去掉冗长样板代码。
2. **Go + Rust 融合**：
   - 借鉴 Go：极简语法、`go` 协程与 `<-` Channel 并发。
   - 借鉴 Rust：变量默认不可变（可变用 `~`）、用 `ok` / `err` 与 `?` 模式匹配替代 `if err != nil` 和空指针。
3. **纯英文极简词汇**：取消中文关键字别名，所有核心关键词均为 2~4 个字母的常见英文词。

## 二、核心关键词表（共 10 个）

| 作用 | 关键词 | 写法示例 | 说明 |
| :--- | :--- | :--- | :--- |
| 启动服务 | `app` | `app 8080 { ... }` | 后端服务入口，监听指定端口 |
| 定义变量 | `let` | `let x = 10` | 默认不可变；可变加 `~`（`let~ x = 10`） |
| 条件分支 | `if` / `else` | `if x > 5 { ... }` | 不强制加括号 |
| 循环 | `loop` | `loop item in list { ... }` | 统一所有 `for` / `while` |
| 返回 | `ret` | `ret 200 { msg: "ok" }` | 单行函数也可直接用 `=>` |
| 开协程 | `go` | `go { save_log(msg) }` | 启动异步并发任务 |
| 成功状态 | `ok` | `ok(user)` | 对应成功结果分支 |
| 失败状态 | `err` | `err("not found")` | 对应失败结果分支 |
| 定义结构体 | `type` | `type Token { kind, val }` | 描述自定义复合数据结构 |
| 空值占位 | `none` | `let next = none` | 仅用于底层可选字段缺失 |

> 注：HTTP 协议词 `GET`、`POST`、`PUT`、`DEL` 直接沿用标准大写词，不计入额外关键词。

## 三、核心符号表（共 6 个）

| 符号 | 含义 | 示例 | 说明 |
| :--- | :--- | :--- | :--- |
| `~` | 可变标记 | `let~ count = 0` | 标记变量可变 |
| `=>` | 定义函数 / 箭头 | `add(a, b) => a + b` | 省掉函数关键字与显式返回 |
| `?` | 模式匹配 / 分支分流 | `res ? { ok(u) => ... }` | 对 `ok` / `err` 结果进行分流 |
| `<-` | Channel 收发 | `ch <- "data"` | 通道消息发送与接收 |
| `:` | 键值 / 路径参数 | `"/user/:id"` | 统一 JSON 字典与路由参数 |
| `//` | 单行注释 | `// comment` | 单行注释 |

## 四、索引、切片与内置核心能力

为支撑命令行工具与未来自举（使用 Gora 重写编译器），核心语言预留以下最小集合：

- **数据结构**：动态数组 `[...]`、字典 `{...}`、`type` 结构体。
- **索引与切片**：`src[pos]`、`list[0]`、`map["key"]`、`src[start..end]`。
- **CLI 与文件 I/O**：`args()`、`read_file(path)`、`write_file(path, text)`、`exit(code)`。
- **字符串与容器**：`len(x)`、`push(list, item)`、`join(list, sep)`、`is_alpha(ch)`、`is_digit(ch)`。

## 五、标准示例程序（`main.gr`）

```gora
let port = 8080
let~ visits = 0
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
        visits = visits + 1
        ret 200 { status: "ok", visits: visits }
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