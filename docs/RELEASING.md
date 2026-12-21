# gorac 发布手册

下列四步适用于当前 1.x 工具链。v2.0.0 必须先通过[独立构建验收](design/bootstrap.md#独立构建验收)，再执行[切换与清理](#v200-切换与清理)。

当前需要 Git、Go 1.22+、Python 3.9+。远端操作还需有权限的 GitHub 账号。以下命令在仓库根目录执行。先阅读[版本规则](VERSIONING.md)，常规开发见[测试指南](TESTING.md)。

## 1. 确定提交

- 确认目标版本、变更记录、兼容范围与迁移说明一致。把本次发布说明写进候选提交，避免归档包含过期文档。
- 核对 PR 的 DCO 和对应检查。确认目标提交已进入远端主分支，同名标签、草稿和正式版均不存在。
- 记录提交哈希。若文档合入后 `main` 已前移，为原候选发版时从已验收的提交干净检出。若要包含新文档，则递增候选序号并重新验收。只复用同一提交的检查结果。只有需要排查差异时才在本机重跑完整矩阵。

## 2. 按需验收候选包

在 [Release 工作流](https://github.com/goralang/Gora/actions/workflows/release.yml) 选择 **Run workflow**、待验收分支及候选序号。手动运行只生成 `-rc.N` 包，Actions 产物保留 7 天，不推标签、不建草稿。新候选会取消同一分支上尚未完成的候选任务。

本地可按需选择一种方式。

```sh
python3 scripts/package.py --native
python3 scripts/package.py --rc 1 --bootstrap
```

第一条只验证本机开发包，结束后清理。第二条在干净提交上生成六个候选归档和 `SHA256SUMS`，保存在 `dist/<版本>/`。交叉编译会检查目标架构、禁用 CGO 并逐文件核对归档。每个目标系统都用归档内的编译器和源码重建三代，要求本机 Go 后端的 G2、G3 和复编结果一致，原生后端的 N2、N3 和复编结果也逐字节一致。LLVM 路径要求 L2、L3 和复编 IR 逐字节一致。每个后端的编译器主体摘要须与 Linux amd64 相同，LLVM 比较前先校验并剥离平台运行时前缀。加 `--bootstrap` 需要可用的 [C++17 工具链](guides/native.md#工具链与边界)和 [Clang](guides/llvm.md)。六个平台分别编译并运行引导编译器和三套第三代编译器生成的 LLVM IR。每个平台的 `llvm-*` 验收附件保留 7 天，包含各代 IR、复编、差异文件与构建清单。原生测试范围见[归档验证](TESTING.md#归档验证)。

## 3. 创建正式标签

仅在确认发版后执行。核对当前提交与已验收哈希一致。若标签检查失败，先查明原因，禁止移动已发布的标签。

```sh
tag=$(cat cmd/gorac/VERSION)
git status --short
git log -1 --oneline
git tag -a "$tag" -m "Gora $tag" && \
  python3 scripts/package.py --tag "$tag" --print-version && \
  git push origin "refs/tags/$tag"
```

标签触发源码检查和打包，两者并行。Linux amd64 构建并运行本机包，其余五个平台下载同一批归档，校验后在对应架构运行。全部成功后，仅草稿任务获得仓库写权限，复核 SHA-256 并创建未公开的 GitHub Release。失败时先查看任务日志及同名草稿，避免重复创建。

## 4. 公布与复核

在标签对应的干净检出上使用 GitHub CLI。以下操作会运行下载的程序，仅用于可信的本仓库产物。

```sh
tag=$(cat cmd/gorac/VERSION)
dir=$(mktemp -d)
gh release download "$tag" --dir "$dir"
(cd "$dir" && sha256sum -c SHA256SUMS)
python3 scripts/package.py --tag "$tag" --verify "$dir" --bootstrap
```

macOS 可用 `shasum -a 256 -c SHA256SUMS`，Windows 可用 `Get-FileHash -Algorithm SHA256`。检查六个包和校验文件，确认版本、提交与平台。包未做系统代码签名或 macOS 公证。

维护者补齐草稿中的改动、迁移、示例和限制后手动公开。公开后从[稳定版入口](https://github.com/goralang/Gora/releases/latest)匿名下载，对比校验文件，运行快速开始并确认文档链接。发现问题时说明受影响版本和回退办法，在新修订版中修复。

## v2.0.0 切换与清理

本节只在 v2.0.0 切换时执行一次。1.x 发版、候选工作流、创建标签和草稿均不触发历史清理。当前 1.x 工作流还不能交付独立 LLVM 工具链。

### 切换前

1. 在隔离环境演练[完整验收](TESTING.md#v2-验收)，使用独立 LLVM 引导材料做恢复测试。确认新工具链、CI 和文档都不依赖旧 Release。公布[迁移说明](MIGRATING.md)，提醒用户提前保存仍需的旧版附件。
2. 按已验收提交构建 v2.0.0，复核六份归档、校验清单、引导材料、许可和安装说明。确认旧工具链、旧后端及其回退入口已移除，`emit` 和所有命令的文档与交付物一致。
3. 在测试仓库用模拟数据演练清理与中断恢复。覆盖旧正式版、预发布、草稿、同名标签、仅有标签的版本、新版和无法归类的条目。演练不得修改正式仓库。

### 正式公开后

1. 正式公开 v2.0.0，宣布早期版本全部停止维护。确认 `releases/latest` 指向 v2.0.0，匿名下载并验证每个新归档和校验清单，完成安装、运行和引导复测。**验证未通过时暂停清理。**
2. 记录全部远端标签及其对象 ID，分页列出 Release、草稿和预发布，保存 ID、标签、时间和附件清单。在仓库根目录确认 `origin` 指向 `goralang/Gora`，用以下只读命令将清单保存到新的临时目录。

```bash
set -eo pipefail
snapshot=$(mktemp -d)
git ls-remote --tags origin | LC_ALL=C sort > "$snapshot/tags.before"
gh api --paginate repos/goralang/Gora/releases --jq '.[] | [.id,.tag_name,.draft,.prerelease,.created_at,([.assets[].name]|join(","))] | @tsv' > "$snapshot/releases.before"
```

3. 按版本和发布记录逐项确认此前所有 Release 的 ID，包括早期草稿和预发布。排除 v2.0.0 正式版和更新版本。对指向不明或状态变化的条目先核实。禁止按名称字符串排序或仅凭创建日期批量删除。
4. 只按已核对的 ID 删除旧 GitHub Release 及其附件。**全部 Git 标签及其原始指向必须保留。** 禁止连带删标签、移动标签或改写 Git 历史。记录每项结果，遇到失败暂停，重新读取清单后只处理剩余条目。
5. 复用 `$snapshot`，再次执行上面两条查询，将输出分别写入 `tags.after` 和 `releases.after`。用 `diff -u "$snapshot/tags.before" "$snapshot/tags.after"` 确认标签无变化。核对旧记录已清空，v2.0.0 下载、校验文件、源码标签、支持与安全入口有效。保留前后清单和验证记录。
