# gorac 发布手册

需要 Git、Go 1.22+、Python 3.9+。远端操作还需有权限的 GitHub 账号。以下命令在仓库根目录执行。先阅读[版本规则](VERSIONING.md)，常规开发见[测试指南](TESTING.md)。

## 1. 确定提交

- 确认目标版本、变更记录、兼容范围与迁移说明一致。把本次发布说明写进候选提交，避免归档包含过期文档。
- 核对 PR 的 DCO 和对应检查。确认目标提交已进入远端主分支，同名标签、草稿和正式版均不存在。
- 记录提交哈希。复用已通过的同一提交的检查结果。只有需要排查差异时才在本机重跑完整矩阵。

## 2. 按需验收候选包

在 [Release 工作流](https://github.com/goralang/Gora/actions/workflows/release.yml) 选择 **Run workflow**、待验收分支及候选序号。手动运行只生成 `-rc.N` 包，Actions 产物保留 7 天，不推标签、不建草稿。新候选会取消同一分支上尚未完成的候选任务。

本地可按需选择一种方式。

```sh
python3 scripts/package.py --native
python3 scripts/package.py --rc 1 --bootstrap
```

第一条只验证本机开发包，结束后清理。第二条在干净提交上生成六个候选归档和 `SHA256SUMS`，保存在 `dist/<版本>/`。交叉编译会检查目标架构、禁用 CGO 并逐文件核对归档。每个目标系统都用归档内的编译器和源码重建三代，要求本机 Go 后端的 G2、G3 和复编结果一致，原生后端的 N2、N3 和复编结果也逐字节一致。每个后端的源码摘要须与 Linux amd64 相同。加 `--bootstrap` 需要可用的 [C++17 工具链](guides/native.md#工具链与边界)和 [Clang](guides/llvm.md)。六个平台分别编译并运行引导编译器和两套第三代编译器生成的 LLVM IR。原生测试范围见[归档验证](TESTING.md#归档验证)。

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
