# 批量检查、构建与测试对照

2026-12-22，在 Linux x86-64、Intel Core Ultra 5 225H 和 Clang 23.1.8 上，对比[原版 7d2c0e2](https://github.com/goralang/Gora/commit/7d2c0e21d3f630ea2682b5114618f9fd3b7f033a)和[增量实现 bdbc07e](https://github.com/goralang/Gora/commit/bdbc07e5c8441d44cf84fc8782386103385c3760)。两者都使用经过优化的自举编译器。以下数据来自本机合成项目，不能直接推算真实项目或其他平台的耗时。

## 32 个成员与 256 个用例

每个成员有一个入口、一个带分支的库、一个未导入的库和一个含 8 个用例的测试文件。原版按成员串行，新版用 `--jobs 4 --stats`。每轮交替两个版本的先后顺序，独立设置缓存目录，每个命令先冷启动，再原样重跑，最后只改末尾成员的库。冷启动指没有可复用的批量记录，操作系统文件缓存未清空。

下表给出三轮墙钟中位数，单位为毫秒。箭头左侧是原版，右侧是新版。[逐轮耗时、计数和输出摘要](workspace.json)

| 命令 | 首次运行 | 无改动 | 修改一个成员 |
| --- | ---: | ---: | ---: |
| `work check` | 327.39 → 21.15 | 327.90 → 12.39 | 328.35 → 13.22 |
| `work build` | 5441.97 → 1376.21 | 5456.45 → 219.36 | 5467.08 → 367.13 |
| `work test` | 9352.76 → 1800.43 | 9358.13 → 288.23 | 9334.56 → 464.78 |
| `work test --cover-all --coverprofile result.info` | 9387.09 → 1835.79 | 9391.68 → 302.34 | 9375.25 → 499.76 |

- 12 种场景逐项比对标准输出。每轮运行全部构建产物并核对输出，修改后的程序从 11 变为 12。两类测试均执行全部 256 例，覆盖率场景还比对 LCOV 字节。上述校验全部一致，运行构建产物和比较摘要的时间不计入命令耗时。
- 新版每轮的命中数依次为 0、32、31。检查复用已通过的源码集合。构建和测试仍生成 IR，未变的编译单元跳过 Clang。机器码复用单位是成员程序或单个测试文件，不拆分函数。流程还缩短了短进程退出后的轮询等待。表中的总耗时同时受这些改变和并行度影响。
- 这里的成员相互独立。[跨平台回归](../../scripts/check_batch.py)另行验证共享库编辑会使引用方和库一起失效，同时保留无关成员的命中。

## 覆盖率的额外耗时

单独运行 `gorac test` 和 `gorac test --coverprofile cost.info`，两者都不使用批量缓存或并行调度。单个库分别顺序执行 96 或 512 条加法语句，64 个用例各自启动一个进程。五轮交替执行顺序，逐轮核对用例数、输出和 LCOV。[96 条逐轮数据](coverage.json) · [512 条逐轮数据](coverage-dense.json)

| 编译器 | 普通测试中位数（毫秒） | 开启覆盖率中位数（毫秒） | 同轮差值中位数（毫秒） |
| --- | ---: | ---: | ---: |
| 96 条，原版 | 1018.17 | 1021.51 | -4.42 |
| 96 条，新版 | 441.23 | 442.41 | 0.11 |
| 512 条，原版 | 1281.17 | 1311.21 | 32.89 |
| 512 条，新版 | 694.62 | 714.20 | 21.29 |

96 条的同轮差值正负交错，无法分辨稳定收益。扩大到 512 条后，汇总成本更容易观察。差值按同一轮的覆盖率耗时减去普通测试耗时计算，包含插桩、链接、逐例写入、汇总和生成报告。新版先验证每个用例的完整记录，在内存中合并命中，再按测试文件映射到源码行和分支。用例之间仍隔离，超时或不完整的记录不产生额外命中。短时间差值易受系统调度影响，CI 只校验计数和结果。

## 复测

分别在两个检出目录运行 `python3 scripts/build.py`，保留基线 SDK。从新版目录执行[基准脚本](../../scripts/bench_workspace.py)。

```sh
python3 scripts/bench_workspace.py dist/sdk/gorac --baseline ../baseline/dist/sdk/gorac --members 32 --cases 8 --jobs 4 --rounds 3 --out dist/workspace.json
python3 scripts/bench_workspace.py dist/sdk/gorac --baseline ../baseline/dist/sdk/gorac --coverage-points 96 --cases 64 --rounds 5 --out dist/coverage.json
python3 scripts/bench_workspace.py dist/sdk/gorac --baseline ../baseline/dist/sdk/gorac --coverage-points 512 --cases 64 --rounds 5 --out dist/coverage-dense.json
```

省略 `--baseline` 可单独运行新版。指定 `--coverage-points` 时只运行单项目对照，忽略成员数和并行度。
