# 独立引导与故障恢复

## 信任起点

[引导清单](../../toolchain/seed.json)固定编译器 LLVM 主体的大小、压缩前后摘要、生成命令与来源。2.0 初始主体来自已验收的 v1.9.0-rc.2 独立 LLVM 编译器对当时源码执行 `gorac emit examples/gorac.gr` 的结果，剥离三个运行时前缀后压缩。主分支更新生成器后，使用上一个种子引导新编译器，将复编一致的主体和生成它的提交一起登记在清单中。候选流程直接读取仓库中的材料，不访问历史 Release。

## 从源码冷启动

Linux 和 macOS 使用 [build.sh](../../toolchain/build.sh)，Windows 使用 [build.ps1](../../toolchain/build.ps1)。只在可信的 Git 检出中执行。启动器核对种子压缩包摘要，拼接宿主 IR，调用 Clang 编译宿主对象与 Stage 0。启动器把版本和 Git 提交写入宿主对象。Stage 0 运行 Gora 重建驱动，核对运行时前缀与解压主体摘要，编译三代并重放，核对版本和各代结果后才安装到 `dist/sdk`。开发构建允许前两代 IR 演进，L2 与 L3 二进制必须相同，L2、L3 和重放 IR 也必须相同。

仓库将 Python 限定在 `scripts/`。它用于生成运行时、外部回归、性能测量、制作安装包和独立核验，不能成为源码构建、编译器命令或 SDK 的运行依赖。旧 `scripts/build.py` 只转发到原生入口。仓库检查会拒绝目录外的 Python 源文件，并扫描原生路径中的解释器引用。验收在不含 Python、Go 或预装 gorac 的工具路径下运行 SDK 自举和恢复，另用[独立检查](../../scripts/evidence.py)复核输入、二进制和每代 IR。离线包用户按[自举说明](../guides/llvm.md#自举编译器)操作，无需源码仓库或维护脚本。

### 工作区并行化后的引导

引入并行调度时，驱动扩展触及旧编译器的循环次数上限。为保持上限不变，先在 [7d2c0e2](https://github.com/goralang/Gora/commit/7d2c0e21d3f630ea2682b5114618f9fd3b7f033a) 的源码中仅替换 `examples/gorafmt/lexer.gr`、`examples/frontend/scan.gr` 和 `examples/compiler/source.gr` 三处前端实现，采用 [bdbc07e](https://github.com/goralang/Gora/commit/bdbc07e5c8441d44cf84fc8782386103385c3760) 的版本。用原编译器生成这份过渡编译器，再由它编译完整的新驱动。过渡阶段使用新宿主对象。新驱动连续复编两代，比较二进制与输出的 IR，取最后一代输出去除运行时前缀后固定种子。日常构建从仓库的固定种子开始，无需过渡步骤。

### 引入浮点数时的引导

旧种子尚不识别 `std/num` 的浮点接口。先在[过渡提交](https://github.com/goralang/Gora/commit/bbfb321383318695679f8314b63d31fb955c9077)执行 `sh toolchain/build.sh`。用所得编译器执行 `gorac emit examples/gorac.gr`，核对输出与 L2 一致，去掉运行时前缀后临时保存主体及校验清单，主体 SHA-256 为 `5a35da42d2ed73cf8fc3c9f32d72be510b5aaca4febf2dbe375610b2847eec1c`。

再对[完整实现](https://github.com/goralang/Gora/commit/48afde60d37a45e6bd8379e0d859357b74424040)使用这份临时主体与清单作为构建脚本的种子输入，沿用该提交的运行时前缀。验证 L2、L3 与重放一致后，按同样方式固定最终主体。常规构建直接使用仓库里的最终种子。

### 引入服务标准库时的引导

旧种子无法解析用于静态求值的 `std/time` 和 `std/math`。沿用浮点数的两步流程，在[过渡提交](https://github.com/goralang/Gora/commit/20a78ac53af615b376b299c17ef8aefc7f0feb6b)构建并复核输出，临时主体 SHA-256 为 `0ad00e08637e1e575ccdfbccbea2c07366f00806da2eedd05a35f86a31dea51a`。用这份主体和校验清单引导[完整实现](https://github.com/goralang/Gora/commit/e1efc19d77c2cf5b00c2a6b4acab9fceec44ab4c)，使用该提交的运行时前缀，验证 L2、L3 与重放后固定新种子。

### 引入工作区搜索时的引导

使用 [04ca6cd](https://github.com/goralang/Gora/commit/04ca6cd2cd48478d55dbb7a86894007a2c1bdb50) 构建的编译器对第五批源码执行 `gorac emit examples/gorac.gr`。该编译器已经识别所用的驱动调用。旧编译器输出使用旧运行时前缀，新编译器输出使用含输入轮询的新前缀。分别核对并剥离各自的前缀后，旧编译器生成的主体与新构建的 L1、L2、L3 和重放主体相同。清单的 `base` 和 `producer` 记录旧编译器来源。

### 引入一维数组标注时的引导

2.4 第二阶段的编译器源码仍可用 2.3 语法解析。在 Linux amd64 上先以旧种子执行 `sh toolchain/build.sh`，验证 L1、L2、L3 和重放 IR 逐字节相同。再用 [v2.3.0 正式 SDK](https://github.com/goralang/Gora/releases/tag/v2.3.0) 对同一份开发源码执行 `gorac emit examples/gorac.gr`。分别核对并移除各自的运行时前缀后，两条路径生成的主体完全相同，SHA-256 为 `2c071e003b70cdb2756a8aef03b834f3bdb233c90f50bc4dcd0eb6bf78423676`。

清单的 `base` 和 `producer` 记录正式编译器来源，`compiler_sha256` 对应该 SDK 中的 Linux amd64 可执行文件。更新的主体配合当前运行时提供数组检查。

### 引入严格请求读取时的引导

第三阶段的编译器在静态求值时只使用 2.3 已有的 JSON 访问器。以第二阶段种子和新的运行时前缀重建，L1、L2、L3 与重放 IR 一致。用 Linux amd64 的 v2.3.0 正式 SDK 再次对第三阶段源码执行 `gorac emit examples/gorac.gr`，核对并剥离相应的运行时前缀，得到相同的主体。当时的主体 SHA-256 为 `470f5ff7be6b11dbb03c314a338397d02a3d1e98b5a163f41f626c48732cd598`。

### 改进诊断和编辑器时的引导

第四阶段沿用第三阶段的运行时，用第三阶段种子重建编译器。Linux amd64 的 L1、L2、L3 与重放 IR 完全一致。再次用清单中固定的 v2.3.0 正式编译器输出同一份源码的 IR，分别核对并剥离运行时前缀，得到相同的主体。当时的主体 SHA-256 为 `2f8dbe191c8a340f6f60bcca8859b7db535b577794a52b6513d179f7c24674ba`。

### 测试工具更新时的引导

2.5 复用 2.4 的运行时。先在带有旧种子的源码树运行 `sh toolchain/build.sh`，核对 L1、L2、L3 与重放。再用 [v2.4.0 正式包](https://github.com/goralang/Gora/releases/tag/v2.4.0)的 Linux amd64 编译器对同一份源码执行 `gorac emit examples/gorac.gr`。五份 LLVM 完全相同。移除 `runtime.ll`、`values.ll`、`posix.ll` 的连续前缀后得到 5,376,238 字节，主体 SHA-256 为 `bc65e2708a839fa72ba40aa8052abbbd4357f4a3d80633489e9d485da7941140`。固定种子直接来自正式包，不依赖开发中用于定位迭代预算的过渡构建。

### 扩展数组与批量读取时的引导

2.6 的编译器仍使用 2.5 可读的语法。静态求值按顺序调用既有的 JSON 单值读取函数，原生程序使用新的运行时。先用旧种子配合新运行时冷启动，验证 L1、L2、L3 和重放 IR 完全一致。再用 [v2.5.0 正式包](https://github.com/goralang/Gora/releases/tag/v2.5.0)的 Linux amd64 编译器对同一份源码执行 `gorac emit examples/gorac.gr`。分别核对并去掉各自的 `runtime.ll`、`values.ll` 和 `posix.ll` 前缀，两份主体相同，共 5,481,538 字节，SHA-256 为 `2409a8ee4188ca40e44a9bff4ec1d197db9572a7cd31a91dcc17c992d5313076`。固定来自正式编译器的主体后，再次冷启动，四份输出与固定前完全一致。

### 增加记录数组时的引导

2.7 的编译器可以由 2.6 直接编译。先保留旧种子，在新运行时上冷启动。再用 [v2.6.0 正式包](https://github.com/goralang/Gora/releases/tag/v2.6.0)的 Linux amd64 编译器对同一份源码运行 `gorac emit examples/gorac.gr`。分别校验两套工具各自的 `runtime.ll`、`values.ll` 和 `posix.ll` 前缀，去掉前缀后比较主体。两份主体逐字节一致，共 5,693,818 字节，SHA-256 为 `a444a5ab83e49d3b23392bc0053cdf3f0477a3998b445838f60045a8e2067bc8`。固定来自正式包的主体后再次冷启动。前后两次的 L1、L2、L3 和重放 IR 全部相同。

### 增加带下标循环时的引导

2.8 保持编译器源码可由 [2.7.0 正式版](https://github.com/goralang/Gora/releases/tag/v2.7.0)编译。使用旧种子冷启动新运行时，并在同一台 Linux amd64 机器上用 2.7 独立生成 `examples/gorac.gr` 的 LLVM。分别校验并去掉两版的运行库前缀，主体均为 5,812,933 字节，SHA-256 为 `82e79fb0e27c3b3bf4e296422a5fe67d2e4246662c344686ba400fee78785e9b`。固定由 2.7 生成的主体后重新冷启动。前后两次的 L1、L2、L3 和重放 IR 共八份，SHA-256 均为 `5da30d99cef89d2c4be61a971d5a6ee4e5a87dd1b0d7e761e53eb381c69f24b5`。

### 引入字典键值遍历时的引导

编译器源码保留 2.8 兼容写法。为在现有迭代预算内完成自举，把 IR 结构检查与操作检查合并到一次遍历。对同一份 2.9 源码，在 Linux amd64 的临时测量构建中，2.8 编译器执行 999,772 次非字符串循环迭代，2.9 执行 932,903 次。限额仍为 1,000,000。测量构建没有参与引导。

先用 2.8 仓库中的种子和新版运行时冷启动，再独立用 [v2.8.0 正式包](https://github.com/goralang/Gora/releases/tag/v2.8.0)执行 `gorac emit examples/gorac.gr`。移除各自运行时前缀，主体均为 5,958,625 字节，SHA-256 为 `e6c9ddf66f78e17144b283bfd3c5c198adf91ed1e65edef0fb4695e082830c42`。按[清单](../../toolchain/seed.json)固定后再次冷启动，两轮 L1、L2、L3 与重放的 IR 共八份，SHA-256 均为 `bb3f16233d01dcc830464ef3d115610c36e1df27e8f5f4938647514abf98fe72`。

### 引入稳定排序时的引导

2.10 的编译器用 Gora 编写静态排序，保持源码能由 [v2.9.0 正式包](https://github.com/goralang/Gora/releases/tag/v2.9.0) 编译。原生程序使用运行时的迭代归并。编译器需要源码位置时，在检查语法的同一轮中建立字节偏移到词元位置的映射。在 Linux amd64 的独立测量构建中，针对同一份 2.10 编译器源码，2.9 执行 961,535 次数组等容器的循环迭代，2.10 执行 856,595 次。上限仍为 1,000,000，测量构建没有参与引导。

先用 2.9 仓库中的种子和新运行时冷启动。再用 2.9 正式编译器独立执行 `gorac emit examples/gorac.gr`。去掉各自运行时前缀后，两份主体均为 6,137,562 字节，SHA-256 为 `9a46ee08c3a8c4495bd06265c227ad5108fceee16c29b3b8300e44a393ab09a4`。按[清单](../../toolchain/seed.json)固定新主体后再次冷启动。两轮 L1、L2、L3 和复编输出共八份 IR，SHA-256 均为 `123eb15407393dc258a668d330d1e44bd53ec6b35ed53f941fbc013344ffc2bd`。

## 独立构建验收

1. `bootstrap/manifest.json` 记录归档输入、目标、版本和提交。先在包外核对可信 `SHA256SUMS`，再校验包内清单及种子。
2. [打包脚本](../../scripts/standalone.py)校验压缩包，拼接[宿主运行时](llvm.md)和 LLVM 主体，生成 `bootstrap/seed.ll`，将版本和提交写入 `bootstrap/host.c`。用户只需 Clang 与平台开发环境即可链接 Stage 0。
3. [Gora 重建驱动](../../toolchain/rebuild.gr)记录各代的 `emit` 与构建命令。固定种子使用 `stage0 bootstrap` 校验 IR 并生成第一代，后续由 `build` 接力，以同一份 `examples/gorac.gr` 生成下一代。L3 再次输出 IR。候选与正式包要求 L1、L2、L3、复编和固定输入逐字节相同。开发构建允许修改编译器源码，要求 L2、L3 与复编一致。
4. [验收脚本](../../scripts/standalone.py)在另一目录破坏种子，确认旧编译器未受损。重新解压可信副本，移走编译器和宿主对象，换用新临时目录和缓存，从头恢复。两轮六份同平台二进制必须相同。跨平台比较去除前缀后的主体。

## 维护引导材料

保留上一份经验证的离线副本。修改前端或生成器后先执行 `sh toolchain/build.sh`（Windows 用 `.\toolchain\build.ps1`），复核 `dist/build-evidence` 中 L2、L3 和复编差异。更新主体前核对当前宿主三个前缀与复编文件完全匹配，只压缩余下主体，使用 gzip 的 `mtime=0`。更新来源、摘要、大小及必要的固定预期，提交审查后重新跑六平台验收。禁止在候选任务中自动接受差异。

日常恢复见[离线重建](../guides/llvm.md#自举编译器)。如果归档本身损坏，从另存的可信副本恢复。
