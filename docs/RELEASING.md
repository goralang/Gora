# gorac 发布手册

当前目标版本由 [cmd/gorac/VERSION](https://github.com/goralang/Gora/blob/main/cmd/gorac/VERSION) 指定。源码构建的版本带 `-dev` 后缀。发布流程不会自动创建标签或公开发布。

## 1. 发布前检查

在 Git 工作区根目录运行。打包需要 Git、Go 1.22+ 和 Python 3.9+，Python 脚本仅使用标准库。

```sh
python3 scripts/check.py --race
python3 scripts/package.py
```

第一条命令检查 Go 格式、静态分析、测试、示例格式、编译和文件复制。竞态检测需要本机支持 Go race 和 C 工具链，普通检查可省略 `--race`。第二条命令交叉编译 gorac，核对 Go 构建信息，并解包比对归档内容。工作区有未提交改动时，开发包版本额外带 `-dirty`。

| 平台 | 架构 | 归档 |
| --- | --- | --- |
| Linux | amd64、arm64 | tar.gz |
| macOS（darwin） | amd64、arm64 | tar.gz |
| Windows | amd64、arm64 | zip |

输出目录为 `dist/<版本>/`。每个归档包含可执行文件、示例、许可证、NOTICE 和说明文档。校验文件 `SHA256SUMS` 与六个归档放在同一目录。交叉编译只验证目标文件和构建元数据。原生测试覆盖 GitHub Actions 实际使用的运行器架构，其他架构需另行冒烟验证。当前包不含系统代码签名或 macOS 公证。

### 本机解压测试

`python3 scripts/package.py --native` 只打包本机目标，测试结束后清理临时归档。默认的六平台打包也会对支持的本机目标执行同一测试。

测试先核对本机归档的 SHA-256，再解压到临时目录。使用包内编译器检查版本、提交和平台，核对示例清单、格式与语义。随后分别复制 `main.gr` 和 `site.gr` 换用临时端口，从解压目录外构建，移除解压副本中的 HTML 和 CSS 后在独立目录运行。验证 `/ping`、`/api/ping`、首页与问候页的正文一致性、动态转义、文章列表卡片、详情页的标签列表，以及各页与 404 页共享的导航、页脚及 CSS 文件内容。运行 `copy.gr` 逐字节比对文件。

[示例清单](https://github.com/goralang/Gora/blob/main/scripts/example_files.py)区分程序入口与库文件。打包时核对所有源码，格式化检查覆盖两类文件，语义检查只传入入口。解压测试在包外目录设置 `GOPROXY=off`、`GOWORK=off` 和 `GOTOOLCHAIN=local`，分别构建 `positions.gr` 与 `positions/main.gr`。验证中文和表情注释后出现标识符、非法字符和文件结尾时的标准输出、标准错误与退出码。

离线构建 `source.gr`、`gorafmt/tokens.gr` 和 `gorafmt/main.gr`。核对源码输出与码点位置，用 `tokens --restore` 还原词法器源码。运行[格式化对照](https://github.com/goralang/Gora/blob/main/scripts/check_gorafmt.py)时切换到新的临时目录，清空 `PATH`，对解压出的全部 `.gr` 源码逐字节比较 `gorafmt` 与包内 `gorac fmt` 的输出，再检查重复格式化、`--check`、诊断、退出码和输入文件内容。包中提供 `gorafmt` 源码，构建需要本机 Go 工具链，运行构建好的工具无需安装 `gorac` 或 Go。

从 v0.9.0 起，解压测试还会在包外离线构建 `examples/frontend.gr`。[前端检查](https://github.com/goralang/Gora/blob/main/scripts/check_frontend.py)切换到独立临时目录，清空工具进程的 `PATH`，按清单对解压出的全部示例运行 `--tokens` 和 `--ast`，库文件追加 `--library`。测试机另从当前检出的仓库构建 [Go 对照程序](https://github.com/goralang/Gora/blob/main/internal/frontendtest/verify/main.go)，逐项校验原文、偏移和 AST 字段。对照程序不进入发布包，前端运行时也不调用它。

固定样例用 `--tokens` 核对包含中文、表情和 CRLF 的输入，检查 JSON 中的起始字节、EOF 与非法字符的首个诊断。用 `--ast` 和 `--ast --library` 核对命令行入口和库的语法树，交换这两个样例时要求报告 E076。服务样例用 `--ast` 核对路由模式、请求参数、响应和规范化的 CORS 来源。重复路由须报 E009，定位到第二个路径，标准输出为空。另核对词法错误优先、文件末尾缺少分隔符、前导零和 256 层 `if` 超限。所有模式均需保留输入原文，失败时禁止输出部分 JSON。

再离线构建 `symbols/main.gr`。[索引检查](https://github.com/goralang/Gora/blob/main/scripts/check_symbols.py)用包内的 `positions/model.gr` 逐字节核对索引，再输入重复类型，要求退出 1、报告 `duplicate type Span 4 10`、旧索引不变且无临时文件残留。

`python3 scripts/package.py --verify dist/<版本>` 可复测同一提交和工作区状态生成的开发包。正式包在对应标签的干净检出上追加 `--tag <版本>`。此操作会执行包内程序，仅用于可信来源的归档。

## 2. 确认候选提交

向 `release/<版本>` 分支推送候选提交（例如 `release/v1.0.0`），版本必须与 `cmd/gorac/VERSION` 一致。[候选归档工作流](https://github.com/goralang/Gora/blob/main/.github/workflows/candidate.yml)只有仓库读取权限。它在 Linux amd64 构建六个开发包，核对 SHA-256 并测试本机包。其余五个运行器分别检查 Go 宿主平台，下载同一批归档并运行 `--verify`。产物保留 7 天，不创建标签或发布草稿。

源码检查和解压测试都运行 [1.x 兼容回归](spec/04-compatibility.md)，包括多文件命令行程序、运行时错误和中英文首个诊断。

- 核对目标版本和 [CHANGELOG](../CHANGELOG.md)，明确发布内容、兼容性变化及限制。
- 在拉取请求中确认 Linux 的 Go 1.22 与稳定版、macOS 和 Windows 的稳定版检查通过，确认 DCO 检查通过。
- 确认三个系统的稳定版 Go 任务均通过本机解压测试，并核对同一候选提交的六个归档均已在对应平台通过测试。
- 确认要发布的提交已在远端主分支，并且没有同名发布或标签。

## 3. 生成 GitHub Release 草稿

仅在维护者确认发版后，为已验证的提交创建并推送与 VERSION 完全相同的 Git 标签。以下命令会更新远端，日常开发无需执行。

```sh
tag=$(cat cmd/gorac/VERSION)
git tag -a "$tag" -m "Gora $tag"
git push origin "refs/tags/$tag"
```

[发布工作流](https://github.com/goralang/Gora/blob/main/.github/workflows/release.yml) 复用 CI。全部通过后，打包脚本校验标签、提交和工作区，生成正式版本包。Linux、macOS 和 Windows 运行器分别下载同一批归档，执行本机解压测试。全部通过后，独立的草稿任务下载产物、复核 SHA-256，并通过 GitHub CLI 创建未公开的草稿。只有该任务具有仓库内容写权限。

本地复核正式包时，在该标签的干净检出上运行 `python3 scripts/package.py --tag "$(cat cmd/gorac/VERSION)"`。脚本不会上传文件。

## 4. 核验与公开

下载草稿附件，在包含所有归档和校验文件的目录运行 `sha256sum -c SHA256SUMS`。macOS 可运行 `shasum -a 256 -c SHA256SUMS`。Windows 可用 `Get-FileHash -Algorithm SHA256` 逐件核对。解压后确认版本号和提交短哈希，补齐草稿中的使用说明与限制，再由维护者手动公开。

若工作流失败，先查看失败步骤和已有草稿，再决定是否重跑。不要移动已经发布的标签。发版后更新下一开发周期的 VERSION 和变更记录。
