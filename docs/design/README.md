# Gora 设计索引

| 状态 | 设计 | 关注点 |
| --- | --- | --- |
| v0.3.0 已实现 | [命名视图](views.md) | 内联 HTML 与命名视图的对照程序和回归测试 |
| v0.4.0 已实现 | [外部 HTML 视图](external-views.md) | 文件加载、布局与组件、条件与列表渲染、开发模式重启 |
| v0.5.0 已实现 | [类型与结果](types-and-results.md) | 字段标注、嵌套命名类型、跨函数结果检查与 UTF-8 源码定位 |
| v0.6.0 已实现 | [本地模块与多文件构建](modules.md) | 文件查找、公开声明、跨模块类型检查、文本标准库与定位示例 |
| v0.7.0 已实现 | [容器与文件处理](containers.md) | 用类型索引工具验证有序字典、嵌套容器、数组更新与按行读写 |
| v0.8.0 已实现 | [用 Gora 编写 gorafmt](gorafmt.md) | 已验证语法与排版、逐字节对照和离线分发，附扫描和格式化测量结果 |
| v0.9.0 已实现 | [用 Gora 实现编译器前端](frontend.md) | 已按示例清单核对词法单元、语法树和首个诊断，附性能测量、资源边界与离线分发结果 |
| v1.0.0 已发布 | [1.x 核心兼容规则](../spec/04-compatibility.md) | 自举子集、标准库、诊断位置与版本演进 |
| v1.1.0 已发布 | [用 Gora 编译 Gora](../guides/bootstrap.md) | 语义分析、生成 Go 源码和三代重建 |
| v1.2.0 已发布 | [干净重建与回退](../guides/bootstrap.md#干净重建与回退) | 自举复编、诊断、边界及恢复验证 |
| v1.3.0 已发布 | [原生后端与连续重建](../guides/native.md) | C++17 命令行程序、双后端自举与[六平台验收](https://github.com/goralang/Gora/actions/runs/50721425124) |
| v1.4.0 已验收 | [原生 HTTP](../guides/native.md#原生-http-服务) | 请求内并发、模板与静态站点 |
| v1.5.0 开发中 | [Gora IR](ir.md) | 表达式指令、控制流、校验、Go、C++17 与 [LLVM 原型](../guides/llvm.md) |
| 长期规划 | [编译器自举与移除 Go 依赖](bootstrap.md) | 前端对照、连续重建、独立后端与无 Go 环境验收 |

开发顺序见[路线图](../../ROADMAP.md)，当前可运行代码见[示例指南](../EXAMPLES.md)。以下两项为尚未排期的设计草案，代码用于说明设计。

## 服务级通道和后台任务

当前仅支持请求内并发，下面的文件级通道与常驻任务无法编译。采纳前需要确定服务停止时由谁关闭通道、如何取消阻塞的发送方，以及如何等待后台任务退出。测试应覆盖并发请求、任务失败和停机期间的资源回收。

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

## 静态类型映射设想

当前动态表达式使用 `any` 和运行时检查。[v0.5.0 设计](types-and-results.md)优先在现有 Go 表示上验证类型约束。下表和后面的泛型 `Result` 仅适用于过渡期的 Go 后端，尚未排期。

| Gora | 计划生成的 Go | 约束 |
| --- | --- | --- |
| `let port = 8080` | `port := 8080` | 在 main 内初始化，由语义检查拒绝重新赋值 |
| `let~ count = 0` | `count := 0` | 只允许局部修改。拒绝处理器或并发任务捕获共享可变状态 |
| `let ch = chan()` | `ch := make(chan any)` | 默认无缓冲，收发可能阻塞 |
| `let items = [1, 2]` | `items := []any{1, 2}` | 动态元素参与运算前需要类型检查 |
| `src[a..b]` | `[]rune(src)[a:b]` 再转回 string | 字符串采用码点区间，数组直接切片 |
| `type` 与已知字段的对象 | 带 JSON 标签的 Go struct | 导出字段，保留原 JSON 键名，并检查转换后重名 |
| 动态字典 | `map[string]any` 配合键序列 | 按[字典设计](containers.md)保存插入顺序，区分缺键和显式 `none` |

生成器须区分包级函数与 main 内的初始化语句。只导入实际使用的包，按需创建请求变量，并为 Go 保留字、运行时辅助函数和临时变量分配无冲突名称。

### Result 和分支

让成功类型贯穿函数的全部返回路径。下例用具名结构体表示上文用户查询示例中的已知对象。此例只讨论错误为字符串的情况，调用 `Err` 时必须显式给出成功类型。

```go
type Result[T any] struct {
    Val T
    Err string
    IsOK bool
}

func Ok[T any](v T) Result[T] { return Result[T]{Val: v, IsOK: true} }
func Err[T any](s string) Result[T] { return Result[T]{Err: s} }

type User struct {
    ID   string `json:"id"`
    Name string `json:"name"`
    Role string `json:"role"`
}

func findUser(id string) Result[User] {
    if id == "1" {
        return Ok(User{ID: id, Name: "Zack", Role: "admin"})
    }
    return Err[User]("user not found")
}
```

`res ? { ... }` 先把结果保存到局部变量，再按 `res.IsOK` 分支。成功值 `u := res.Val` 的类型为 User，因此 `u.name` 可转成 `u.Name`。若成功类型只能确定为 any，两条路径分别使用 `Ok[any](v)` 和 `Err[any](msg)`，不得直接访问 any 的字段。
