# 项目、Git 依赖与原生测试

项目工具从 2.2 起提供。精确选择、列出测试和结构化报告需要 2.5 或更高版本。v2.1.1 不支持项目命令。先[把 SDK 目录加入 PATH](llvm.md#设置环境变量)，运行 `gorac version` 核对提交。链接和运行测试需要[本机开发环境](llvm.md)。获取依赖、恢复缺失提交和查询远端标签需要 Git。离线检查与测试不调用 Git。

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

版本范围仅考虑三段数字的稳定标签，可带 `v`。不解析分支、预发布或构建后缀。用引号包住含 `^` 的参数。每个来源和版本要求分别锁定，可以保留同一仓库的多个版本。传递依赖按各包清单处理。本地或跨主机来源需在根清单中声明，或在[远端求解](#从远端求解版本)与安装时显式授权。同一 HTTPS 主机上的传递依赖可随父包获取。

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

## 多项目工作区

在一个新的空目录试用。工作区用 `gora.work` 显式列出成员，成员各自保留清单、锁文件、缓存和构建产物。

```sh
gorac init api
gorac init client
gorac work init api client
gorac work list
gorac work check
gorac work test --cover-all --coverprofile workspace.info
gorac work --package api run
```

两个示例共通过两个测试，行覆盖率为 `2/2`。工作区根目录的 `workspace.info` 各有一条 `api/src/lib.gr` 和 `client/src/lib.gr` 记录。编辑任一项目仍按它自己的清单解析 `pkg/`。加入工作区不会自动替换 Git 依赖，也不会让一个项目直接导入另一个项目的私有文件。

| 操作 | 用法和作用域 |
| --- | --- |
| 声明成员 | `gorac work init PATH...` 写入 `{"format":1,"members":["api","client"]}`。`work add PATH...` 增加已有项目，`work remove NAME` 按包名移除成员，保留项目文件 |
| 批量执行 | 在工作区根目录运行 `gorac work check`、`build`、`test`、`install`、`vendor`、`verify`、`deps`、`outdated`、`update` 或 `resolve`。批量构建使用各项目默认应用入口和默认输出 |
| 选择项目 | 在子命令前加 `--package NAME`，名称来自成员的 `[package]`。`run` 和项目的 `add`、`remove` 必须指定成员，例如 `gorac work --package api add '../mathlib@^1.0.0' --as calc`。依赖路径相对于该成员 |
| 检查依赖 | `gorac work deps --json` 按包名返回成员根路径和依赖图。`gorac work verify --strict` 跨成员检查同一来源的提交 |
| 汇总测试 | `gorac work test --filter greeting` 按名称筛选，汇总所有成员的通过和失败数。覆盖率以工作区相对路径区分同名文件，按总命中数和总点数计算。门槛只检查汇总结果 |

成员应为 1 到 64 个非重叠子目录，使用相对路径和唯一包名。拒绝上级路径、隐藏目录、`vendor`、符号链接和重复成员。批量检查、构建和测试默认并行，依赖管理命令仍按声明顺序处理。普通失败不阻止其余成员执行，最终返回非零。`install` 和 `update` 等按项目独立写入，已完成的成员不会因其他成员失败而回滚。仅在可信工作区运行构建和测试。

### 并行执行与增量编译

重复运行下列命令。第二次执行时观察标准错误中的 `hits`，再修改 `api/src/lib.gr`，查看哪些工作需要重做。

```sh
gorac work check --stats
gorac work build --jobs 2 --stats
gorac work test --cover-all --coverprofile workspace.info --stats
gorac work test --jobs 1 --no-cache
```

- **调节并行度**　每个成员独立运行，默认最多同时处理 4 个成员，并受逻辑 CPU 数和成员数限制。`--jobs N` 接受 1 到 32，超过成员数时按成员数执行。输出在批次结束后按成员声明顺序回放。若多个项目会写同一个数据库或争用同一端口，请用 `--jobs 1`。
- **查看统计**　例如 `{"hits":1,"jobs":2,"misses":1}` 表示并行上限为 2，复用一次，另一次未复用。检查和构建按成员计，测试按实际选中用例的测试文件计。成员执行出错且无法交回统计时记一次未命中。诊断仍会写到标准错误，统计是单独一行 JSON。
- **检查**　只复用成功的默认检查。按内容核对实际导入的本地源码、涉及成员的清单与锁、工作区配置、编译器版本及语言。入口变化、缺少锁文件、服务、Git 或 `vendor` 导入、显式文件和 `--warn-types` 都会重新检查。
- **构建与测试**　每次重新分析源码并生成 LLVM IR。按 IR、编译器、Clang 文件信息、链接环境与所需宿主对象决定能否跳过机器码生成和链接。构建仍校验输出保护和输入一致性。删除或改写已有程序会重新构建。测试程序按文件和插桩模式分开保存，执行前核对文件摘要。**每个选中的用例都会重跑**，覆盖率从本轮记录重新计算。
- **排查缓存**　`--no-cache` 跳过本次批量缓存的读写，适合更换系统链接器或 SDK 后复核。它不会清除依赖源码。单项目 `gorac check`、`build`、`test` 不使用批量缓存。

默认缓存目录为 Linux 和 macOS 的 `$HOME/.cache/gorac-work-v1`、Windows 的 `%LOCALAPPDATA%/gorac-work-v1`。可将 `GORA_CACHE_DIR` 指向专用的绝对路径，父目录需存在。只使用自己控制的目录，缓存内含可执行程序。Unix 要求目录属于当前用户且组和其他用户没有权限。目录不符合要求时跳过复用。停止相关命令后可以删除这个专用目录，下一次按需重建。

### 引用本地成员

在上面的工作区执行 `gorac work link api client --as peer`。这会在 `gora.work` 增加 `"links":{"api":{"peer":"client"}}`。省略 `--as` 时别名就是目标包名。将 `api/src/main.gr` 改为

```gora
import lib "pkg/peer"

main() => {
    print(lib.greeting())
}
```

运行 `gorac work --package api run` 会输出 `Hello, client!`。编辑 `client/src/lib.gr` 后再运行，输出随源码变化，无需提交、打标签或更新锁文件。`work list` 显示别名指向，`work deps --json` 在引用方增加 `links`。要解除关系，先移除源码里的导入，再执行 `gorac work unlink api peer`。

- 引用只公开目标的 `src/lib.gr`。目标可以继续引用其他成员，自己的 Git 依赖仍由自己的清单与锁文件决定。不能用相对路径跨成员导入。工作区拒绝环、未知目标、同名别名和遮蔽已有 Git 依赖的引用。移除成员前先解除所有相关引用。
- 编译器和语言服务按项目上方最近的 `gora.work` 解析成员。单独复制调用方或执行 `vendor` 都不会带上本地成员。共享开发环境时请保留工作区文件和成员目录。独立分发时可改用已发布的 Git 依赖。
- 工作区测试按成员路径合并本地库的行和分支命中。同一库被多个项目导入时，覆盖率分母只计算一次。

## 处理依赖版本冲突

默认允许同一来源使用多个提交。需要统一时先预览，再决定是否写入。

```sh
gorac work verify --strict
gorac work resolve --dry-run
gorac work resolve
gorac work verify --strict
```

单项目使用相同命令并去掉 `work`。严格检查会列出冲突来源、项目路径、直接别名或父依赖、版本要求和锁定提交，存在多提交时退出 1。加 `--vendor` 可只校验离线副本。相对 Git 路径按成员目录展开并归一化，其他来源按地址原文比较。

- `resolve` 只在本地已锁定且校验通过的候选中选择满足各方要求的最高稳定标签。假设两个成员分别锁定了 `^1.0.0` 的 `v1.4.0` 和精确的 `v1.2.0`，会选 `v1.2.0`。统一版本可能降级，请审查预览和测试结果。
- `--dry-run` 不写锁文件和缓存。实际应用先准备缓存，再写入有变化的锁文件，不更改清单。普通写入错误时尝试恢复先前锁文件，跨文件写入无法保证断电原子性。变更后重新执行 `vendor` 才会更新离线副本。
- 遇到不兼容约束、同一标签对应不同提交、候选的传递依赖声明发生变化或缺少共同候选时停止。先核对来源，按需调整要求或用 `update` 获取候选，再预览。完整提交固定不允许漂移。此流程不搜索远端历史，也不自动放宽约束。

### 从远端求解版本

当本地锁里没有共同版本，或新标签改变了传递依赖，可以显式查询 Git。检查预览中的 `selected` 行后再应用。单项目去掉 `work` 即可。`work --package NAME resolve --remote` 只求解指定成员的 Git 依赖。要统一所有成员，请在工作区根目录执行

```sh
gorac work resolve --remote --dry-run
gorac work resolve --remote
gorac work verify --strict
gorac work test
```

例如，应用要求 `base@~1.4.0`，另一个成员引用 `parent@latest`。如果 `parent@v1.2.0` 需要 `base@^2.0.0`，求解器会退回尝试 `parent@v1.1.0`。假如该版本只要求 `base@^1.0.0`，两者就能共用 `base@v1.4.0`。若强制指定 `parent@v1.2.0`，命令会报告 `version conflict`，列出成员、引入路径和版本要求，保留原锁文件。此时应核对上游兼容性，再调整清单。

- **选择规则**　按来源统一到一个提交，枚举远端所有符合语法的稳定标签，支持轻量标签和附注标签。按候选版本从高到低尝试，读取对应的清单，发生冲突时撤销该选择引入的依赖，直到找到首个可行组合。完整提交号始终固定。不接受分支名和预发布标签。
- **来源授权**　同一项目直接声明的来源及其 HTTPS 同主机来源可以获取。额外的本地或跨主机来源需逐一传入 `--allow-source URL`，仅本次有效。例如在工作区根目录用 `gorac work resolve --remote --allow-source ./base`，在其子项目中恢复缓存用 `gorac install --locked --allow-source ../base`。清单中的相对来源始终按消费它的项目根目录解释。仅授权确认可信的来源。
- **写入范围**　`--dry-run` 在临时仓库检查版本与文件，不改项目缓存和锁。实际执行可从清单创建缺失的锁或更新过期的锁，审查旧锁中相同标签的提交和相同提交的摘要，先准备缓存再写入锁文件。不会更新 `vendor`。预览与执行之间远端可能变化，请复核实际差异。
- **边界**　每个项目最多锁定 128 条依赖规格，单次最多尝试 65,536 次候选选择。超限、无解、检测到标签改指或下载失败时停止，不放宽约束。检查、编译、测试和编辑器不会自动启动远端求解。

### 增量求解与缓存复用

`resolve --remote` 每次仍查询涉及稳定标签的来源，能发现新版本。若已锁定的提交仍排在首位且满足所有已知约束，可以先沿用它，等出现冲突时再展开旧版本。锁定完整提交且缓存齐全时，无需查询标签或启动 Git。

在工作区中修改一个版本要求后，可以先预览再应用。统计写到标准错误，原有的选择结果仍在标准输出。

```sh
gorac work resolve --remote --dry-run --stats
gorac work resolve --remote --stats
gorac work verify --strict
```

- **跨次复用**　按来源和提交查找选中成员的 `gora.lock`，用锁中的 SHA-256 校验 `.gora/cache` 或 `vendor`。只读预览不写入文件。实际执行可从已校验的其他成员恢复缺失文件，拒绝覆盖被修改的文件。单独指定 `--package` 时只使用该成员。
- **强制复核**　锁文件是本地信任依据。接收他人修改的锁时，先审查地址和依赖，再用 `gorac work resolve --remote --refresh --dry-run` 从 Git 重新获取候选并对照旧锁。`--refresh` 跳过已有源码复用，保留摘要、标签和来源授权检查，不清空缓存。
- **本次求解**　只重新扫描能到达变更依赖的成员。叶子库不改变约束。出现冲突时按引入路径回溯，跳过无关的版本组合。未选中的候选只保留在临时仓库，下次仍可能下载。没有新增持久化索引或锁文件格式。

成功时 `--stats` 输出一行 JSON，计数只覆盖本次命令，不含源码、路径或来源地址。

| 字段 | 含义 |
| --- | --- |
| `catalogs`、`fetches` | Git 标签查询次数、获取候选提交的次数。两者分开统计 |
| `cache_hits` | 首次读取某个来源和提交时，成功复用本地已校验副本的次数 |
| `decisions`、`replayed` | 尝试的版本选择总数，以及其中沿用锁定的最高稳定版本、推迟展开其他候选的次数 |
| `backtracks`、`skipped` | 触发回溯的冲突次数，以及回溯时直接跳过的无关选择数 |
| `project_scans` | 初始扫描和后续重新计算的成员依赖图数量之和 |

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

自动发现仅扫描 `tests/`、`src/` 和当前目录的直接子文件，文件名以 `_test.gr` 结尾。用例是私有、无参数、名称以 `test_` 开头的函数，返回布尔值。可定义私有辅助函数，不要声明 `main`、`pub` 或名为 `args` 的函数或类型。`--filter` 按函数名子串匹配。

同一文件的用例共用一个测试程序，各用例在单独进程中按声明顺序执行。返回 `false`、断言失败和运行时错误都会计为失败。`T001` 附带源码位置，其他用例继续运行。编译失败的文件计一次失败。未找到匹配测试或存在失败时命令退出 1，用法错误退出 2，全部通过退出 0。只运行可信项目，子进程仍能访问当前目录和系统资源。

### 单独运行一个测试

**从 2.5 开始**，可以先查看用例名和声明位置，再选择要执行的函数。以下命令仍在示例项目根目录运行。

```sh
gorac test --list
gorac test tests/math_test.gr --exact test_twice
gorac test --exact test_negative --exact test_twice --cover
gorac test --list --json
gorac test --json --timeout 5000 > results.json
```

- `--list` 只解析受选文件的语法，检查测试声明并输出 `文件:行:列 名称`。不解析导入、不检查函数体语义、不链接、不执行。缺少依赖也能找到测试。一个文件有语法错误时，继续列出其他文件，最后退出 1。无匹配的列表为空，退出 0。
- `--exact NAME` 区分大小写，参数是完整函数名。可重复给出不同名称，仍按文件顺序和源码声明顺序运行。若多个文件定义了同名函数，会全部选中。只要一个用例时，同时指定文件和名称。指定多个名称时，漏掉任一名称都不能得到成功的运行。`--list` 仅显示交集。
- `--filter` 和 `--exact` 二选一。`--list` 不能与超时、覆盖率、门槛或 LCOV 参数组合。重复指定同一精确名称、缺少值或参数组合错误时退出 2。
- `--json` 将一份[版本 1 报告](../spec/02-compiler.md#结构化报告)写到标准输出。测试打印的文字、断言详情和链接器日志走标准错误。CI 要同时读取退出状态和报告，分别保存两个流。合并 `2>&1` 会破坏 JSON。

在工作区根目录使用 `gorac work test --list --json`，或用 `gorac work --package api test tests/math_test.gr --exact test_twice --json` 限定项目。列出用例时无需 Clang，不创建增量缓存。执行时即使缓存命中也会重新运行每个受选用例。`gorac work check --json --warn-types` 可以同时查看不同成员的错误和可选警告。

## 统计行覆盖率和限制耗时

```sh
gorac test --cover
gorac test --coverprofile coverage.info --cover-min 80 --timeout 5000
```

`--cover` 输出各文件的行覆盖率与分支覆盖率、未命中的位置和整体比例。`--coverprofile` 将 LCOV 行记录写入指定的 `.info` 文件，会替换同名文件。`--cover-min` 接受 0 到 100 的整数，按整体行数精确比较，低于门槛返回 1。`--branch-min` 按同样规则设置分支门槛。任一选项都会启用覆盖率。

- 默认统计范围为所选测试文件直接和间接导入的本地库。统计函数体中可执行语句对应的源码行，包括从未调用的函数。测试文件、生成的入口、标准库、第三方缓存与 `vendor` 依赖、没有被导入的源码不参与统计。
- 同一行有多条语句，只要进入其中一条就算命中。驱动先逐例校验命中记录并合并位图，再按文件映射到源码行和分支。不同测试文件按路径、行号和分支位置取并集。LCOV 的 `DA` 值为 0 或 1，表示是否命中。没有符合条件的行时显示 `0/0 (n/a)`，正数门槛会失败。
- `--cover-all` 额外扫描当前项目 `src/` 下未导入的本地 `.gr` 库，排除 `src/main.gr` 和 `*_test.gr`。它们走同一套语义分析和位置映射，按零命中计入行和分支总数，不链接执行。未导入的库有错误时命令失败。目录扫描遵循 `fs.read_tree` 的限制，最多 4096 个文件、16 MiB，不跟随符号链接。
- `if`、结果匹配、循环条件、短路运算符和 `?` 传播各有两个出口。循环记录进入和结束，短路记录左操作数的真假，结果匹配记录首个匹配臂和另一臂。同一行多个判断分别计数。`BRDA` 使用行号、块编号、出口编号和命中标记，`-` 表示判断从未执行，`0` 或 `1` 表示该出口是否走过。`BRF` 和 `BRH` 给出分支总数与命中数。
- `--timeout` 给每个用例单独计时，单位为毫秒，范围 1 到 86400000，默认不设时限。编译和链接不计入。超时终止当前用例，输出 `TIMEOUT` 并继续。没有有效记录时输出 `coverage unavailable`，该例不贡献命中数。编译或链接失败的文件没有完整统计，CI 应同时检查退出码。

上面的示例项目仅有 `src/lib.gr` 的 `greeting` 一行本地库代码。三个测试全部运行时为 `1/1`。仅运行 `tests/math_test.gr` 时只使用 Git 依赖，结果为 `0/0`。可在 `src/lib.gr` 加入一行未调用的 `pub unused() => 0`，重新执行 `gorac test --cover-min 80`，确认显示 `1/2` 并退出 1。

## 常见问题

| 现象 | 处理 |
| --- | --- |
| E091 | 核对 `pkg/` 名称和清单，检查是否缺少或需要更新锁文件，执行 `gorac install` |
| E092 或 checksum mismatch | 核对锁文件，移走损坏的对应提交目录，再从可信仓库或 `vendor` 恢复 |
| E093 | 检查测试文件是否含公开声明、带参测试或保留名称 |
| 编辑器仍显示旧版本 | 确认[编辑器](lsp.md)使用同一套 SDK。保存入口重新检查，或让客户端发送文件变化通知 |
