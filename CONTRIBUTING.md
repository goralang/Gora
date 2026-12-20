# 参与 Gora

欢迎参与 [goralang 社区](https://github.com/goralang)。报告编译器问题时，请附上最小的 `.gr` 示例、执行命令、Go 版本、预期结果和实际输出。提交前请移除密钥和私人数据。

## 选择任务与验证

从[开发路线](ROADMAP.md)了解当前优先级和验收条件。

- 修改[实验性前端](docs/design/frontend.md)时，先用 `go test ./internal/parser ./internal/formatter -count=1` 和 `go test ./cmd/gorac -run "TestGora(Frontend|Lexer|Formatter)" -count=1` 检查现有基线。提交差异样例时注明入口或库、原始输入字节、首个不同的词法单元或 AST 字段路径。失败样例附上词法或语法阶段、错误码、字节偏移和行列。
- 新增入口或库后更新[示例清单](https://github.com/goralang/Gora/blob/main/scripts/example_files.py)。`python3 scripts/check.py` 和 `python3 scripts/package.py --native` 逐文件核对前端输出。改动前端开销时，在装有 GNU time 的 Linux 上运行 `python3 scripts/bench_frontend.py`，复测[相同输入与资源边界](docs/design/frontend.md#开销与复测)。
- 修改 `gorafmt` 时，按[格式化器设计](docs/design/gorafmt.md)验证正确性。用 `go test ./cmd/gorac -run "TestGora(Lexer|Formatter)" -count=1` 核对原文、排版、位置和诊断。提交格式化改动时，请附上最小输入与预期输出，分别核对标准输出、标准错误和退出码。用现有 `gorac fmt` 对照结果，并验证再次格式化后内容不变。涉及性能时，可在装有 GNU time 的 Linux 上运行 `python3 scripts/bench_gorafmt.py`，同时报告多行程序与单行注释的结果。
- 修改容器和文件处理功能时，按[容器与文件处理设计](docs/design/containers.md)验证[字典](examples/dict.gr)、[声明树](examples/tree.gr)和[类型索引工具](examples/symbols/main.gr)。用相同输入核对编译期求值和生成程序的行为，运行 `go test ./internal/... ./cmd/gorac`。涉及文件写入时，用临时目录验证失败后原文件内容不变。
- 修改模块加载或跨文件检查时，先运行 `go test ./internal/modules ./cmd/gorac`，再按[本地模块设计](docs/design/modules.md)验证[跨文件类型与结果转发](examples/words.gr)。修改 `std/text` 时同时验证[多文件定位工具](examples/positions/main.gr)和[单文件基线](examples/positions.gr)。新增多文件示例时在[示例清单](https://github.com/goralang/Gora/blob/main/scripts/example_files.py)登记入口与依赖。
- 修改命名类型或结果检查时，对照[类型与结果设计](docs/design/types-and-results.md)中的旧语法和[字段标注示例](examples/fields.gr)，保留两种构造方式和字符串错误的兼容测试。每项约束都要覆盖编译期已知值和运行时输入。
- 修改视图功能时，先运行[命名视图对照程序](docs/design/views.md)，再按[外部视图设计](docs/design/external-views.md)补充回归测试。
- 参与编译器迁移时，请参考[自举与独立构建方案](docs/design/bootstrap.md)。用 `.gr` 输入、预期输出和诊断描述语言行为，便于不同后端复用同一套测试。将生成的 Go 源码单独放在 Go 后端测试中检查。

尚在讨论的语法放在设计草案中，实现并通过测试后再更新[当前规范](docs/spec/01-language.md)。

在源码仓库根目录运行 `python3 scripts/check.py`。涉及并发时，在支持竞态检测的环境中运行 `python3 scripts/check.py --race`，同时检查编译器和生成服务。集成测试用 `httptest` 验证路由，无需占用固定端口。打包和发布见[发布手册](docs/RELEASING.md)。

## 贡献声明

Gora 采用 [Apache License 2.0](LICENSE)。社区使用 [Developer Certificate of Origin 1.1（DCO 官方原文）](https://developercertificate.org/) 确认贡献来源和提交权限。DCO 不改变项目许可证，也不要求贡献者转让版权。

请先阅读 DCO 全文。签署表示你确认有权按适用许可证提交这份贡献，或符合原文规定的转交条件。提交记录及其中的姓名、邮箱和签署信息会公开、长期保存，并可能随项目再分发。

## 签署提交

代码、文档和示例均适用。从本规则生效起，拉取请求引入的每个提交都需要作者本人的签署。请先核对 Git 使用的身份，选择可公开且能代表你本人的姓名和邮箱。

```sh
git config user.name
git config user.email
```

确认符合 DCO 后，暂存改动并使用小写 `-s` 提交。

```sh
git commit -s -m "修复空响应对象的解析"
git log -1 --format=full
```

[Git 的 --signoff 选项](https://git-scm.com/docs/git-commit) 会根据提交者身份在消息末尾添加一行，格式如下。

```text
Signed-off-by: Your Name <you@example.com>
```

检查时要求至少一条签署记录与该提交的作者姓名和邮箱完全一致。大写 `-S` 用于加密签名，不能替代 DCO 声明。请勿代他人签署。

如果最近一次提交由你本人创作、尚未共享且漏签，确认符合声明后可执行以下命令。该操作会改变提交哈希。

```sh
git commit --amend --no-edit -s
```

涉及他人的提交或已共享的分支时，请先与作者和维护者协调。

## 提交拉取请求

1. 从最新主分支创建开发分支。修改语法时同步更新 [语言规范](docs/spec/01-language.md)、示例及测试。
2. 修改的 Gora 文件可用 `gorac fmt -w 文件.gr` 整理，Go 代码请用 `gofmt -w cmd internal` 整理。
3. 说明改动目的、验证方式和兼容性影响。如引入第三方内容，请注明来源和许可证，并保留必要声明。
4. 查看 DCO 检查结果。检查仅核对提交元数据，贡献者本人负责确认声明内容。
