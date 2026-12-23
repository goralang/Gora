# 多模块编译基线

以编译器入口 `examples/gorac.gr` 为真实项目，覆盖前端、LLVM、语言服务、项目和测试工具。固定输入为 [f58de4b](https://github.com/goralang/Gora/commit/f58de4bbabeb00e9c8fe75e0668fd9934fd23050)，使用 Linux amd64 便携版 v2.2.1。Fedora 45，Core Ultra 5 225H，Clang 23.1.8。

| 命令 | 三轮墙钟时间（秒） | 中位数（秒） | 三轮最大 RSS（KiB） |
| --- | --- | ---: | ---: |
| `check` | 1.41 / 1.48 / 1.47 | 1.47 | 54,748 |
| `emit` | 1.78 / 1.88 / 1.78 | 1.78 | 84,684 |
| `build` | 11.72 / 12.15 / 11.81 | 11.81 | 274,312 |

每个命令启动独立进程，按表中顺序执行三轮。使用操作系统现有文件缓存，直接指定入口文件，未使用工作区增量缓存。GNU time 的最大 RSS 取进程及子进程中的峰值，不能当作整个进程树同时占用的内存。

## 前两批改动对照

使用[函数类型约束提交](https://github.com/goralang/Gora/commit/541eace2b864f843637869706ceb706b90bc2592)自举出的编译器，在同一机器重新编译上述固定输入。

| 命令 | 三轮墙钟时间（秒） | 中位数（秒） | 三轮最大 RSS（KiB） |
| --- | --- | ---: | ---: |
| `check` | 1.42 / 1.43 / 1.55 | 1.43 | 55,660 |
| `emit` | 1.82 / 1.83 / 1.87 | 1.83 | 85,528 |
| `build` | 11.79 / 11.85 / 11.83 | 11.83 | 274,148 |

检查与生成 IR 的峰值内存分别增加 912 和 844 KiB。完整构建中位数相差 0.02 秒，落在本机三轮波动范围内。样本只反映旧项目在新编译器上的开销，未测量大量显式标注对运行时的影响。

## 复测

将 `GORAC` 设为待测 SDK 的 `gorac` 绝对路径，在仓库根目录执行以下 Bash 命令。对照两版时只替换 SDK，保留同一份项目源码、Clang 和环境。

```bash
set -eo pipefail
project=$(mktemp -d)
git archive f58de4bbabeb00e9c8fe75e0668fd9934fd23050 examples | tar -x -C "$project"
cd "$project"
"$GORAC" version
for i in 1 2 3; do
    /usr/bin/time -f 'check %e %M' "$GORAC" check examples/gorac.gr
    /usr/bin/time -f 'emit %e %M' "$GORAC" emit examples/gorac.gr >/dev/null
    /usr/bin/time -f 'build %e %M' "$GORAC" build examples/gorac.gr -o probe
done
```

完整构建还包括外部编译和链接。下一步单独记录深层源码、模板与资源变动后的失效范围，参照[工作区对照](workspace.md)复核缓存结果。
