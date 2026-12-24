# 实验 27–36 的快测与专机复现

从仓库根目录运行。个人作业与换题流程见[独立设计手册](learn/STUDIO.md)。除正式评审外，以下命令使用参考实现。原有 `make` 默认仍运行 `test`。

## 怎样选择证据

| 命令 | 实际执行 | 证据边界 |
| --- | --- | --- |
| `make studio-check-archive` | 离线检查 28–36 的 18 份公开与换题记录、源码摘要、负例字段、物理门槛和作业入口 | 只核对已发布的实验数据 |
| `make studio-check` | 包含上一层，另核对冻结摘要、交付拒绝路径与修复参数，运行 27 软件对照及独立黑盒快测 | 需 Git 检出、Python 3.10+、GNU Make、Node 和 POSIX shell，无 RTL、训练或布线 |
| `make studio-check-strict` | 独立验收 `--records --rtl`，在临时副本运行 Chrome 记录恢复、整机与迁移 | 还需 Chrome/Chromium、Verilator、C++ 和 RV32 工具链，任一门槛失败返回非零 |
| `make studio-check-model` | 用 CPU 执行 29 的手写梯度、中心差分、PyTorch 对照、AdamW 和故障注入 | 只覆盖 29，输出 `build/studio/29/reference/report.json` |
| `make doctor-lab27` | 编译运行微型 Verilator 模型，交叉链接并转换 RV32IM 固件，读回符号 | 工具链自检，未执行整机推理 |
| `make lab27-reference` | 参考调度器、阵列、RV32 CPU/NPU 与总线审计 | 结果在 `build/lab27/teacher/public/report.json` |
| `make studio-preflight` | 执行 doctor，检查专机工具路径、工艺库和 Python 模块 | 不启动训练或布线，不验证整个物理流程 |
| `make studio-reproduce` | 专机串行执行 28–35，34 运行优化流程，36 构建当轮交付并重放 | 只接收本轮优化报告，换题、独立评审和七天复验另做 |

推送和 PR 的 [CI](../.github/workflows/ci.yml) 保留原有 reference、rtl 和 rv32-inference 流程。reference 加离线快测，rv32-inference 在安装 xPack 后先跑 doctor，独立 studio-model 作业使用 Python 3.11、NumPy 2.2.6 和 PyTorch 2.7.1 CPU。全量复现只在专机显式启动，共享 CI 不执行布局布线。

快测需要同时集成独立验证、模型和芯片脚本，缺失时直接失败。严格入口单独运行，不能用快测通过替代。在教育修复前的组合副本中，严格入口发现四项失败。恢复备份使同一条记录计为两次，公开的 Chip/8427/17 被当作新题，成功重试覆盖首次失败，失败重试又覆盖成功记录。组合教育提交 `3d0afc7` 后，同一[独立验收脚本](../tests/verification/README.md)的四项门槛及整机检查均在本机通过。后续变更仍需重跑并保留完整日志。

## 实验 27 正式评审

先完成 `make lab27`，确认个人实现及报告。下例中的题面、预测路径和编号由评审人替换。有外部依赖时在 freeze 后补 `--dep 路径`。先冻结后揭题，提交预测后执行。两个入口都不隐式构建 RTL。

```sh
make lab27-review REVIEW_ARGS='freeze --learner S01 --attempt r1 --file labs/my_solutions.py'
make lab27-review REVIEW_ARGS='reveal --learner S01 --attempt r1 --question question.json'
make lab27-review REVIEW_ARGS='run --learner S01 --attempt r1 --prediction prediction.json'
make lab27-blind BLIND_ARGS='--learner S01 --attempt r1 --mode middle'
```

盲测模式可选 middle 或 tail。复算时单独使用 `--learner S01 --attempt r1 --replay`，仅向学习者提供 observations.json，详见[评审手册](../labs/27-scheduler/exam.md)。需要私有整数时，将含 `--secret` 和整数的 BLIND_ARGS 通过私有环境传入，执行 `make lab27-blind`。Make 不回显该命令，避免在共享终端记录明文或启用 shell 跟踪。

## 工具链排错

`make doctor-lab27` 将检查结果写到 `build/lab27/doctor.json`，任一必需项失败时命令返回非零。Python 本身无法启动时不会生成新报告。检查终端退出码后再读 JSON。配置可执行文件时只填路径或命令名。

- 用 `PYTHON` 选解释器，确保 PATH 提供 GNU Make、C++ 和 Verilator。可用 `CXX`、`VERILATOR` 覆盖 Lab 27 工具。28 和 33 直接从 PATH 调用 verilator。
- `RISCV_CC` 默认为 riscv64-unknown-elf-gcc。需要 rv32im/ilp32 多库、math.h、libm、newlib、libgcc 和 libnosys。doctor 与实验共用固件构建函数。链接器可能提示未实现系统调用，以链接结果和符号检查为准。
- nm 由 GCC 的 `-print-prog-name=nm` 定位，objcopy 同理，也可单独设置 `RISCV_OBJCOPY`。仅安装交叉编译器可执行文件可能仍缺运行库。示例工具链和校验值见 CI 的 rv32-inference 作业。

可单独验证缺项退出，再恢复正常探测。

```sh
make doctor-lab27 RISCV_CC=/missing/riscv-gcc   # 预期失败
make doctor-lab27
```

## 专机一次复现

使用可信提交的独立干净检出，准备充足磁盘，避免在同一目录并发运行。按[环境配置](learn/STUDIO.md#配置与运行)准备 PyTorch、NumPy、Yosys、OpenSTA、LibreLane 配套 OpenROAD 和 SKY130A。可通过 STA、LIBRELANE、PDK_ROOT、AIM_LIBERTY 指定绝对路径。28 的 TT 库路径独立于 PDK_ROOT。工具版本变化可能改变周期、训练和物理结果，记录实际版本。

```sh
set -e
export PYTHON=/absolute/path/to/python3
make studio-preflight
mkdir -p build
git rev-parse HEAD > build/studio-revision.txt
make studio-reproduce > build/studio-reproduce.log 2>&1
```

脚本拒绝已有的 `build/studio`，包括之前运行 29 或冻结作业留下的目录。请保留旧证据，另用干净检出。脚本在首章前保存 Unix 秒到 `build/studio/round-start`，全程使用相同 Python 和工具链，31 只执行一次。保留 `build/studio/31/reference/` 下的 report.json、kv2.pt、rv2/model.bin。参考环境使用 Python 3.11.7、PyTorch 2.14.1、NumPy 2.4.2、LibreLane 3.0.17。

34 在空工作目录运行 `labs/34-closure/optimize.py --work build/studio/34/reference`，随后对 optimized.json 执行 `--check`。stream 沿用原配方，fold 仅将布线后电容与转换时间修复百分比改为 50。保留两版 runs、工具日志与报告，任何阶段失败即停。缓存复核不能证明本轮发生过布线。原 `make lab34` 的 report.json 与 `make lab36` 的归档演练不进入当轮交付。

## 已有同轮产物时复验

V3 开发分支的正式交付为实验 36 的主机隔离检查提供独立逻辑时钟。每次读数推进 100,000 ns，等待请求时直接推进等待时长。两次执行使用相同时间规则，主机负载变化不会改变批次划分。报告中 `results.host_clock` 标明逻辑时间，`host_peak_KV` 仍须满足 16 KiB 上限，重放仍逐项比较完整报告。这个时钟仅用于验证请求、取消与缓存隔离。实际延迟和吞吐请用 `make lab35` 测量。RV32 周期仍来自固件计数器。

在安装了 CPU PyTorch 的环境运行 `python3 -m unittest discover -s tests -p test_delivery_replay.py -v`，检查时钟隔离、调度重放和超预算拒绝。没有 PyTorch 时会跳过实际模型测试。V2 交付包留在 V2 检出下复验，新版本需重新生成交付包。

若已有同环境 31 和当轮 34 产物，无需重新布线。使用布线前保存的真实起点，保留报告原始修改时间。以下命令不启动物理流程，36 构建和重放都会执行数字训练与仿真，应在专机串行运行。

```sh
set -e
ROUND_START=$(cat build/studio/round-start)
REPORT34=build/studio/34/reference/optimized.json
export ROUND_START REPORT34
"$PYTHON" labs/34-closure/optimize.py --check "$REPORT34"
# 已有 build/studio/36/fresh 时跳过创建，只执行复验。
make -j1 lab36-fresh
make -j1 verify-delivery
```

两条 Make 命令都把同一组 `--since` 与 `--physical` 参数交给 tools/delivery.py。缺参、报告缺失或过期、归档复制、源码或逐版配置摘要错配均拒绝。验收时保存 `build/studio/36/fresh/` 下的报告和交付清单。时间戳和摘要无法独立证明报告来源，仍需可信的原始布线记录。
