# 版本与维护周期

[cmd/gorac/VERSION](https://github.com/goralang/Gora/blob/main/cmd/gorac/VERSION) 是当前构建的唯一目标版本来源。文件只写一行 `v主版本.次版本.修订号`，数字不带前导零。路线图中的版本用于规划，候选序号、提交和日期不写入该文件。

| 变更 | 规则 |
| --- | --- |
| 修订版 | 修复偏离规范的行为，补充最小回归 |
| 次版本 | 兼容地增加功能。1.x 的 LLVM 实验范围逐步扩大，稳定行为遵守[核心兼容规则](spec/04-compatibility.md) |
| 主版本 | 移除接口或改变约定行为。v2.0.0 退役旧编译器和 Go、C++17 后端，更新 `emit` 输出约定并提供[迁移说明](MIGRATING.md) |

## 构建标识

以目标 `v1.5.0` 为例。独立包 `gorac version` 显示完整提交、LLVM 和目标平台。旧入口显示 Go 版本。

| 来源 | 示例 | 条件 |
| --- | --- | --- |
| 开发构建 | `v1.5.0-dev+g0123456789ab` | `g` 后为提交前 12 位，有未提交改动时追加 `.dirty` |
| 无 VCS 信息 | `v1.5.0-dev` | 提交显示 `unknown` |
| 候选包 | `v1.5.0-rc.1` | 干净工作区，序号从 1 开始。候选输入变化后递增 |
| 正式包 | `v1.5.0` | 干净工作区，标签名等于 VERSION，标签指向已验收提交 |

`+` 后的构建信息不参与版本优先级比较。复现时以完整提交和工具链版本为准。以下命令只查看 1.x 的构建标识。

```sh
python3 scripts/package.py --print-version
python3 scripts/package.py --rc 1 --print-version
```

## 切换版本

准备下一版本时，在同一 PR 中同步 VERSION、[变更记录](../CHANGELOG.md)和受影响的规范。已验收的候选只对应原提交。若选用更新的提交，重新验收并记录新的候选序号。

v2.0.0 正式公开时结束所有旧版维护。按[发布手册](RELEASING.md#v200-切换与清理)删除此前的 GitHub Release 及附件。保留所有 Git 标签及其原始指向，禁止重用标签。历史引用使用标签源码链接，稳定版下载使用 [releases/latest](https://github.com/goralang/Gora/releases/latest)。
