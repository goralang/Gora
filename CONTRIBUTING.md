# 参与 Gora

开发重点是[LLVM 工具链](docs/design/llvm.md)。请注明改动对应的里程碑。新增回归要提供独立预期。目前只接受针对受支持 LLVM 工具链的维护 PR，详见[支持范围](SUPPORT.md)。

欢迎修正文档、补充示例、复现缺陷或改进编译器。请遵守[行为准则](CODE_OF_CONDUCT.md)。使用问题见[获取帮助](SUPPORT.md)，漏洞请[私下报告](SECURITY.md)。

## 准备改动

1. 从最新 `main` 创建分支。较大的语法改动先对照[路线图](ROADMAP.md)与[兼容规则](docs/spec/04-compatibility.md)，提交最小程序和预期行为。
2. 先用 `sh toolchain/build.sh`（Windows 用 `.\toolchain\build.ps1`） 构建，再用 `./dist/sdk/gorac fmt -w 文件.gr` 整理源码。新增示例时同步更新[测试输入](toolchain/fixtures.json)与[验收脚本](scripts/check_standalone.py)。涉及编译器源码的改动请核对[引导材料](docs/design/bootstrap.md)。
3. 按[测试指南](docs/TESTING.md)选择检查。提交 PR 时说明目的、验证结果和兼容性影响。第三方内容需注明来源、许可并保留必要声明。

## 每个提交都需作者签署

项目采用 [Apache License 2.0](LICENSE)。先阅读 [Developer Certificate of Origin 1.1](https://developercertificate.org/)。签署表示你确认有权按适用许可提交贡献或符合 DCO 的转交条件，不要求转让版权。姓名、邮箱和签署信息将公开并可能随项目再分发。

核对 Git 身份，暂存改动后使用小写 `-s`。

```sh
git config user.name
git config user.email
git commit -s -m "修复空响应对象的解析"
git log -1 --format=full
```

PR 中每个提交都要有与作者姓名和邮箱一致的 `Signed-off-by: Your Name <you@example.com>`。大写 `-S` 是加密签名，不能代替 DCO。请勿代他人签署。

本人创作且尚未共享的最近一次提交漏签时，可在确认 DCO 后执行 `git commit --amend --no-edit -s`。这会改变提交哈希，已共享的提交需先与协作者协调。可用 `bash scripts/check-dco.sh origin/main HEAD` 本地复核。
