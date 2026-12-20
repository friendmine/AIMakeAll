# 实验 27–36 的快测与专机复现

从仓库根目录运行。个人作业与换题流程见[独立设计手册](learn/STUDIO.md)。以下命令只用参考实现，不读取个人提交。原有 `make` 默认仍运行 `test`。

## 怎样选择证据

| 命令 | 实际执行 | 证据边界 |
| --- | --- | --- |
| `make studio-check-archive` | 离线检查 28–36 的 18 份公开与换题记录、源码摘要、负例字段、物理门槛和作业入口 | 只核对已发布的实验数据 |
| `make studio-check` | 包含上一层，另重算冻结摘要，测试工具缺失、调度器负例并运行 27 软件对照 | Python 3.10+ 和 GNU Make 即可，无 RTL、训练或布线 |
| `make studio-check-model` | 用 CPU 执行 29 的手写梯度、中心差分、PyTorch 对照、AdamW 和故障注入 | 只覆盖 29，输出 `build/studio/29/reference/report.json` |
| `make doctor-lab27` | 编译运行微型 Verilator 模型，交叉链接并转换 RV32IM 固件，读回符号 | 工具链自检，未执行整机推理 |
| `make lab27-reference` | 参考调度器、阵列、RV32 CPU/NPU 与总线审计 | 结果在 `build/lab27/teacher/public/report.json` |
| `make studio-preflight` | 执行 doctor，检查专机工具路径、工艺库和 Python 模块 | 不启动训练或布线，不验证整个物理流程 |
| `make studio-reproduce` | 专机串行执行公开参考题 28 至 36，强制 34 重布线 | 36 参考版仍读取 34 归档，换题、独立评审和七天复验另做 |

推送和 PR 的 [CI](../.github/workflows/ci.yml) 保留原有 reference、rtl 和 rv32-inference 流程。reference 加离线快测，rv32-inference 在安装 xPack 后先跑 doctor，独立 studio-model 作业使用 Python 3.11、NumPy 2.2.6 和 PyTorch 2.7.1 CPU。全量复现只在专机显式启动，共享 CI 不执行布局布线。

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

脚本拒绝已有的 `build/studio`，包括之前运行 29 或冻结作业留下的目录。请保留旧证据，另用干净检出。脚本按编号串行执行，限制 BLAS 线程，设置 `REROUTE=1`，逐章检查新报告的编号、角色、通过状态和负例，首个错误停止。EDA 工具内部并行度由专机环境管理。保留日志、doctor.json、各章 `build/studio/<编号>/reference/` 及 34 的 runs、36 的 delivery。失败时检查首个错误，未运行的章节没有新结论。

36 的参考流程会校验并使用 `labs/34-closure/verified-run.json`，即使本轮 34 已重新测量也要分别报告。预留的 `lab27-review`、`lab27-blind`、`verify-delivery` 和 `lab36-fresh` 在对应脚本接口接入前均明确失败。
