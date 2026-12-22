# gorac 发布手册

下列四步适用于 2.x 工具链。发布前必须通过[独立构建验收](design/bootstrap.md#独立构建验收)。

当前需要 Git、Python 3.10+、Clang 和[系统链接工具](../INSTALL.md)。远端操作还需有权限的 GitHub 账号。以下命令在仓库根目录执行。先阅读[版本规则](VERSIONING.md)，常规开发见[测试指南](TESTING.md)。

## 1. 确定提交

- 先按[版本增量规则](VERSIONING.md#选择版本增量)判断是否需要单独发布。日常验证用 `dev`，无需改动 `VERSION` 或预留新标签。
- 确认目标版本、变更记录、兼容范围与迁移说明一致。把本次发布说明写进候选提交，避免归档包含过期文档。
- 核对 PR 的 DCO 和对应检查。确认同名标签、草稿与正式版均不存在。分支可先运行候选，创建标签前必须确认验收提交在远端主分支上。
- 记录提交哈希。若文档合入后 `main` 已前移，为原候选发版时从已验收的提交干净检出。若要包含新文档，则递增候选序号并重新验收。只复用同一提交的检查结果。合入后如哈希改变，重新运行候选工作流。只有需要排查差异时才在本机重跑完整矩阵。

## 2. 按需验收候选包

在 [Release 工作流](https://github.com/goralang/Gora/actions/workflows/release.yml) 选择 **Run workflow**、待验收分支及候选序号。输入正整数生成 `-rc.N` 候选包，默认 `dev` 仅验证开发包。手动运行时，Actions 产物保留 7 天，不推标签、不建草稿。新候选会取消同一分支上尚未完成的候选任务。

本地运行 `python3 scripts/standalone.py` 验收开发包，或用 `python3 scripts/standalone.py --rc 1` 在干净提交上构建本机候选包。加 `--installers` 同时打包并验证[原生安装包](guides/llvm.md#系统安装包)。Linux 需要 dpkg-deb、rpmbuild、rpm2cpio 和 cpio，macOS 需要 pkgbuild、productbuild 和 pkgutil，Windows 使用 Inno Setup 6.7.3 的 ISCC.exe，可用 `ISCC` 指定路径。输出和用例见[归档验证](TESTING.md#归档验证)。

手动候选还会在配置维护用 Python 前分别运行两套平台的源码冷启动入口，并执行模块示例。六个原生任务分别自举、打包、解压、注入故障并恢复。安装包复用通过清单校验的 SDK，临时展开后逐文件比对，再通过安装入口核对版本并运行模块示例。汇总任务复核源码、归档、每代 IR、L3 二进制和提交，生成 `gorac-packages`。下载后在同一提交验证，`run` 替换为工作流编号。

```sh
gh run download "$run" -n gorac-packages -D dist/packages
gh run download "$run" -p 'llvm-*' -D dist/evidence
python3 scripts/standalone.py --rc 1 --collect dist/packages --evidence dist/evidence --verify
```

## 3. 创建正式标签

仅在确认发版后执行。核对当前提交与已验收哈希一致。若标签检查失败，先查明原因，禁止移动已发布的标签。

```sh
tag=$(cat VERSION)
git status --short
git log -1 --oneline
git tag -a "$tag" -m "Gora $tag" && \
  python3 scripts/standalone.py --tag "$tag" --print-version && \
  git push origin "refs/tags/$tag"
```

标签触发同一套六平台原生构建和汇总。全部成功后，仅草稿任务获得仓库写权限，复核 SHA-256 并创建未公开的 GitHub Release。失败时先查看任务日志及同名草稿，避免重复创建。

## 4. 公布与复核

在标签对应的干净检出上使用 GitHub CLI。将 `run` 设为标签工作流编号。验证后按[包内说明](../INSTALL.md)在本机解压复测。

```sh
tag=$(cat VERSION)
dir=$(mktemp -d)
gh release download "$tag" --dir "$dir"
(cd "$dir" && sha256sum -c SHA256SUMS)
gh run download "$run" -p 'llvm-*' -D dist/tag-evidence
python3 scripts/standalone.py --tag "$tag" --collect "$dir" --evidence dist/tag-evidence --verify
```

macOS 可用 `shasum -a 256 -c SHA256SUMS`，Windows 可用 `Get-FileHash -Algorithm SHA256`。检查六个归档、八个安装包和同一份 SHA256SUMS，确认版本、提交与平台。包未做系统代码签名或 macOS 公证。

维护者补齐草稿中的改动、迁移、示例和限制后手动公开。公开后从[稳定版入口](https://github.com/goralang/Gora/releases/latest)匿名下载，对比校验文件，运行快速开始并确认文档链接。发现问题时说明受影响版本和回退办法，在新修订版中修复。
