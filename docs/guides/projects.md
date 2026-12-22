# 项目、Git 依赖与原生测试

本页适用于主分支开发包。已发布的 v2.1.1 没有这些命令。先把开发包的 `gorac` 加到 PATH，运行 `gorac version` 核对提交。链接和运行测试需要[本机开发环境](llvm.md)。获取依赖、恢复缺失提交和查询远端标签需要 Git。离线检查与测试不调用 Git。

## 第一个项目

```sh
gorac init demo
cd demo
gorac check
gorac run
gorac test
```

应看到 `Hello, demo!` 和 `passed: 1 failed: 0`。`gorac init demo` 要求新目录。已有目录可在其中执行 `gorac init`，默认包名为 `myapp`，遇到同名项目文件会停止。

| 位置 | 用途 |
| --- | --- |
| `gora.toml` | 项目名称、版本和直接依赖 |
| `gora.lock` | 精确的 Git 提交与源码摘要，和清单一起提交 |
| `src/main.gr` | 默认入口，`check`、`run`、`build`、`dev`、`ir` 和 `emit` 可省略入口路径 |
| `src/lib.gr` | 库的公开入口。只有库的项目也能执行 `gorac check` |
| `tests/main_test.gr` | 对公开接口的测试 |
| `.gora/cache/` | 当前项目的源码缓存，可由锁文件恢复 |
| `vendor/` | 可随项目复制的离线源码，由 `gorac vendor` 生成 |

在项目根目录执行以上命令。仍可给出文件名，例如 `gorac build src/main.gr -o demo`。应用的模板与静态资源路径仍以入口目录为基准。

## 添加一个本地 Git 库

下面的例子只访问本机。假设当前位于新建的 `demo` 中，Git 已配置提交身份。用 POSIX shell 创建相邻的库，提交源码并打一个本地标签。

```sh
cd ..
gorac init mathlib
cd mathlib
printf 'pub twice(x) => x + x\n' > src/lib.gr
git init
git add gora.toml src/lib.gr
git commit -m "Add twice"
git tag v1.0.0
cd ../demo
gorac add '../mathlib@^1.0.0' --as calc
```

将 `demo/src/main.gr` 改为以下内容。

```gora
import math "pkg/calc"

main() => {
    print(math.twice(21))
}
```

执行 `gorac run`，输出 `42`。`calc` 是当前清单中的依赖名，`math` 只在该文件里有效。`import lib "pkg/demo"` 引用项目自己的 `src/lib.gr`。库可以用相对路径导入自己的其他文件，也可以从自己的清单导入依赖。

## 清单和版本选择

```toml
[package]
name = "demo"
version = "0.1.0"

[dependencies]
calc = "../mathlib@^1.0.0"
```

目前支持以上 TOML 子集。仅有 `[package]` 与可选的 `[dependencies]`，每行一项，键使用 ASCII 字母、数字、下划线或连字符，值为双引号字符串，允许空行和整行 `#` 注释。名称最长 80 字节，不能以连字符开头，依赖名不能和项目名相同。依赖的来源支持 HTTPS、`file:///`、本机绝对路径以及以 `./` 或 `../` 开头的项目相对路径。`gorac add github.com/组织/仓库@v1.0.0` 会展开为 HTTPS 地址。请通过 Git 自身配置凭据，清单与锁文件会保存来源地址。

| 版本写法 | 选择方式 |
| --- | --- |
| `@v1.2.3` 或 `@1.2.3` | 标签名精确匹配，含不含 `v` 取决于仓库 |
| `@^1.2.3` | 不低于 1.2.3，主版本保持为 1。`^0.2.3` 固定到 0.2，`^0.0.3` 只接受 0.0.3 |
| `@~1.2.3` | 不低于 1.2.3，固定主、次版本 |
| `@latest` 或省略 | 选择数值最大的稳定标签 |
| `@` 加 40 位小写十六进制提交号 | 获取指定的 Git 提交 |

版本范围仅考虑三段数字的稳定标签，可带 `v`。不解析分支、预发布或构建后缀。用引号包住含 `^` 的参数。每个来源和版本要求分别锁定，可以保留同一仓库的多个版本。传递依赖按各包清单处理。需要下载的本地或跨主机依赖必须在根清单中显式声明，同一 HTTPS 主机上的传递依赖可随父包获取。

## 锁定、更新和离线构建

- 首次加入依赖后检查 `gora.toml` 和 `gora.lock` 的差异。在新环境执行 `gorac install --locked`，只接受原锁定结果，缺少源码时按提交获取。
- 手工编辑依赖声明后执行 `gorac install`。未改动的版本要求优先使用已有提交。`gorac update calc` 重新解析该要求，`gorac update` 重查全部要求。`gorac remove calc` 删除直接依赖并清理不可达的锁定记录。
- 在有缓存时执行 `gorac vendor`，把清单、锁文件、源码、测试与 `vendor/` 一起复制。新目录执行 `gorac install --locked --offline`、`gorac check`、`gorac test`。离线缺少源码时会失败。`vendor` 不会自动清除旧版本目录。
- 编译、编辑器和测试只从本地读依赖。缓存优先，缺少库入口时回退到 `vendor`。已锁定的源码按原始 UTF-8 字节校验 SHA-256。注意版本控制软件的换行转换。摘要能发现本地内容变化，仍需审查来源和锁文件本身。

Git 获取在独立裸仓库中进行。只提取 `gora.toml`、`src/` 下的 `.gr` 文件及兼容入口 `lib.gr`，优先使用 `src/lib.gr`。每个包最多 128 份输入、8 MiB，依赖图最多 128 个来源和版本组合。编译时还受[模块上限](../spec/01-language.md#本地模块)约束。源码缓存不包含第三方许可文件，向外分发前请另行核对并随附所需许可。

## 查看依赖和升级风险

在上面的 `demo` 目录执行以下命令。前三条只读本地文件，最后一条查询直接依赖的 Git 标签。它们都保留清单、锁文件和缓存原样。

```sh
gorac deps
gorac deps --json
gorac verify
gorac outdated calc
```

`deps` 先列出根项目的别名，再按依赖列出版本、提交、源码目录和该包的子依赖。多个版本共用一个来源时，`multiple commits` 提醒你核对各自的约束。`--json` 输出的 `dependencies` 是根别名映射，`packages` 按完整来源和版本要求索引，每个节点内的 `dependencies` 指向同一张表，`multiple` 列出锁定到多个不同提交的来源。输出可能包含本机路径，分享前先检查。

`verify` 和 `deps` 都检查清单与锁文件是否一致、所有传递依赖是否可达、锁定文件是否完整且 SHA-256 相符。只要本地缓存中存在库入口，就检查该缓存。向离线机器复制前另执行 `gorac vendor` 和 `gorac verify --vendor`，强制只校验将要携带的副本。两种校验都不修复文件，也不清除多余目录。

`outdated` 省略名称时检查所有直接依赖。输出依次为别名、锁定版本、符合约束的最高稳定标签、最高稳定标签与状态。没有候选时显示 `-`。

| 状态 | 下一步 |
| --- | --- |
| `current` / `pinned` | 已是最新，或按完整提交固定。后者不查询 Git |
| `update` | 有兼容候选。运行 `gorac update calc`，检查锁文件差异并重新测试 |
| `constrained` | 更高版本超出当前约束。先阅读上游迁移说明 |
| `moved` / `removed` | 原标签改指其他提交或已消失。先核实上游，再决定是否更改锁文件 |

查询成功时即便有更新或标签异常也返回 0。查询失败返回 1。标签状态仅供审查，仍需自行判断来源是否可信。

## 编写和定位测试

在 `tests/math_test.gr` 中加入以下测试，保留上文的 `calc` 依赖。

```gora
import math "pkg/calc"
import t "std/test"

test_twice() => t.equal(math.twice(21), 42)

test_negative() => {
    let result = math.twice(-1)
    ret t.assert(result < 0, "应保留负号")
}
```

```sh
gorac test
gorac test tests/math_test.gr
gorac test --filter negative
```

自动发现仅扫描 `tests/`、`src/` 和当前目录的直接子文件，文件名以 `_test.gr` 结尾。用例是私有、无参数、名称以 `test_` 开头的函数，返回布尔值。可定义私有辅助函数，不要声明 `main`、`pub` 或名为 `args` 的函数或类型。筛选按函数名子串匹配。

每个文件编译一次，各用例在单独进程中按声明顺序执行。返回 `false`、断言失败和运行时错误都会计为失败。`T001` 附带源码位置，其他用例继续运行。编译失败的文件计一次失败。未找到匹配测试或存在失败时命令退出 1，用法错误退出 2，全部通过退出 0。只运行可信项目，子进程仍能访问当前目录和系统资源。

## 统计行覆盖率和限制耗时

```sh
gorac test --cover
gorac test --coverprofile coverage.info --cover-min 80 --timeout 5000
```

`--cover` 输出各文件的已覆盖行数、总行数、未命中的行号和整体比例。`--coverprofile` 将 LCOV 行记录写入指定的 `.info` 文件，会替换同名文件。`--cover-min` 接受 0 到 100 的整数，按整体行数精确比较，低于门槛返回 1。任一选项都会启用覆盖率。

- 统计范围为所选测试文件直接和间接导入的本地库。统计函数体中可执行语句对应的源码行，包括从未调用的函数。测试文件、生成的入口、标准库、第三方缓存与 `vendor` 依赖、没有被导入的源码不参与统计。
- 同一行有多条语句，只要进入其中一条就算命中。不同用例和测试文件按路径、行号取并集。LCOV 的 `DA` 值为 0 或 1，无法推导执行次数或分支覆盖率。没有符合条件的行时显示 `0/0 (n/a)`，正数门槛会失败。
- `--timeout` 给每个用例单独计时，单位为毫秒，范围 1 到 86400000，默认不设时限。编译和链接不计入。超时终止当前用例，输出 `TIMEOUT` 并继续。没有有效记录时输出 `coverage unavailable`，该例不贡献命中数。编译或链接失败的文件没有完整统计，CI 应同时检查退出码。

上面的示例项目仅有 `src/lib.gr` 的 `greeting` 一行本地库代码。三个测试全部运行时为 `1/1`。仅运行 `tests/math_test.gr` 时只使用 Git 依赖，结果为 `0/0`。可在 `src/lib.gr` 加入一行未调用的 `pub unused() => 0`，重新执行 `gorac test --cover-min 80`，确认显示 `1/2` 并退出 1。

## 常见问题

| 现象 | 处理 |
| --- | --- |
| E091 | 核对 `pkg/` 名称和清单，检查是否缺少或需要更新锁文件，执行 `gorac install` |
| E092 或 checksum mismatch | 核对锁文件，移走损坏的对应提交目录，再从可信仓库或 `vendor` 恢复 |
| E093 | 检查测试文件是否含公开声明、带参测试或保留名称 |
| 编辑器仍显示旧版本 | 确认[编辑器](lsp.md)使用同一套开发包。保存入口重新检查，或让客户端发送文件变化通知 |
