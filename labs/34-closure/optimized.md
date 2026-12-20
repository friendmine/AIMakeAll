# 实验 34 工程复验记录

## 来源和复验边界

- 起点为 Unix 秒 `1797735411`。本次两版顺序运行，折叠 `RUN_2026-12-20_10-56-51`，流式 `RUN_2026-12-20_10-59-48`。原始文件在本工作区 `build/studio/34/reference/{fold,stream}/word_dma/runs/`，终点为 OpenROAD.STAPostPNR。
- **布线进程**从 `138d7dc` 启动。内联 Python 调用实验 26 的 `route.route` 和实验 34 的 `reference.recipe`，没有加载后来新增的 `optimize.py`。当次启动脚本如下。临时 `$LIBRELANE` 包装器执行 `~/asic-lab/toolchain/bin/librelane -j 2 "$@"`，设 `OMP_NUM_THREADS=2`。折叠版 TritonRoute 日志仍显示 16 线程，流式启动前在包装器补充 `_OPENLANE_MAX_CORES=2`，流式日志确认 2 线程。复验脚本默认给两版都设后者。
- **后处理进程**使用 `bcbc9f4`，在布线结束后通过 `--cached-only` 检查配置、提取结果、执行 RV32 RTL、计算功耗并生成报告。`6f96ca4` 相对 `5e18325` 增加离线格式检查及诊断，`recipe`、`audit`、`probe`、`measure` 的 Python 语法树完全相同。`bcbc9f4` 将输入清单集中到生成和离线校验共用的函数，增加全量源码哈希校验，未调整布线逻辑。自 `138d7dc` 起，实验 26、28、实验 34 的 `reference.py` 与 `run.py` 和硬件 RTL 均未改变。报告内 `optimize.py` 摘要对应后处理版本。
- 实验 31 来自同一工作区的 `make -j1 lab31`。输入为 `Th`，三步，KV 头数 2。使用 Python 3.11.7、PyTorch 2.14.1、NumPy 2.4.2，LibreLane 3.0.17、sky130A、sky130_fd_sc_hd，PDK 和三个 Liberty 摘要与历史报告一致。

```python
# 布线启动时的内联程序，PYTHONPATH=labs/26-postroute:labs/34-closure
import route,runpy
for name in ['fold','stream']:
 route.OUT=route.ROOT/'build/studio/34/reference'/name
 r=runpy.run_path("labs/34-closure/reference.py")['recipe']()
 if name=='fold': r.update(GRT_DESIGN_REPAIR_MAX_CAP_PCT=50,GRT_DESIGN_REPAIR_MAX_SLEW_PCT=50)
 print(name,r)
 route.route('word_dma',repair=r,folded=route.ROOT/'labs/28-folded/reference.sv' if name=='fold' else None)
```

## 单网定位

[原报告](verified-run.json)仅在 `max_ss_100C_1v60` 计入折叠版电容 1、转换 5。按网表追踪 `_07980_/Y` 到 `_03555_`。三只逻辑负载和一个二极管都在这条网上。新布局保留二极管，实例编号发生变化。用 SS Liberty、max SPEF 和原 SDC 读取 `report_net`、`report_check_types` 和各引脚 `report_slews`，得到下表。

| 引脚 | 指标 | 上限 | 原值 | 新值 |
|---|---|---:|---:|---:|
| _07980_/Y | 电容 pF | 0.063181 | 0.066235 | 0.062136 |
| _07980_/Y | 转换 ns | 1.487656 | 1.538980 | 1.445689 |
| _07983_/B | 转换 ns | 1.500000 | 1.539227 | 1.445913 |
| _07984_/A1 | 转换 ns | 1.500000 | 1.539227 | 1.445912 |
| _07982_/B | 转换 ns | 1.500000 | 1.539222 | 1.445909 |
| ANTENNA_10/DIODE → ANTENNA_8/DIODE | 转换 ns | 1.500000 | 1.539222 | 1.445908 |

全局布线后的修复日志显示调整 266 个实例大小、插入 35 个缓冲器。新驱动为 `nand3_1`，最大引脚电容合计 0.011700 pF，线电容 0.050436 pF，距上限仅 0.001045 pF。上述统计反映整个设计的修复，无法仅由此归因于这条网的驱动变化。再次改版后仍须重布线、提取及九角复验。

## 首轮结果和独立对照

[首轮报告](first-measurement.json)逐字节保留 `build/studio/34/reference/optimized.json`。严格比较流式余量时收到 `stream setup`，状态为 `incomplete`。模型线 `f15b147` 的 `check_recipes()` 校验通过，`physical()` 拒绝该状态。实验 31 的 `report.json`、`kv2.pt` 和 `rv2/model.bin` 保留在 `build/studio/31/reference/`。两版请求均与原版完全相同，折叠 13,936,193 拍、流式 13,932,161 拍，logits SHA-256 一致。

首轮流式最差建立余量下降 0.060396 ps，保持下降 0.265343 ps。比较使用未舍入数值。最差建立仍是 `max_ss_100C_1v60` 的 `array4.activation[19]` 到 `array4.acc[10][31]`，最差保持仍是 `max_ff_n40C_1v95` 的 `write_en` 到 `state[0]`。全局各层拥塞、面积、输入和工艺哈希不变，线长减少 19 µm。历史报告没有记录实际线程数或种子，无法直接证明历史环境。

**一次独立流式对照**于 Unix 秒 `1797736510` 启动，代码为 `bcbc9f4`。假设仅恢复本机默认详细布线线程数能重现历史线长和余量。事先记录的假设、判据与起点见 `build/studio/34/stream-recheck/{plan.txt,start.txt}`。该目录仅有流式 `RUN_2026-12-20_11-15-12`。与首轮同样以实验 26 的 `route.route("word_dma", repair=...)` 传入原始流式配方，设 `OMP_NUM_THREADS=2`、`_OPENLANE_MAX_CORES=2`、`nice -n 16`，LibreLane 包装器使用 `-j 2 -c DRT_THREADS=16`。两次均使用本机 LibreLane 3.0.17 的 `drt.tcl` 固定 `-or_seed 42`。该版 LibreLane 在加载步骤配置前打印默认线程数 2，实际传给 OpenROAD 的 `45-openroad-detailedrouting/_env.tcl` 显示首轮 2、对照 16，后者进程 CPU 占用曾达 1389%。两轮 `resolved.json` 排除工作目录和路径后仅 `DRT_THREADS` 不同，第 41、43 步的 DEF 分别逐字节相同。

对照的后处理使用独立脚本，禁止启动布线，重新编译流式 RTL、执行请求、提取九角数据和三档功耗。对照与首轮分开保存，不构成同轮双阵列交付。

```sh
# 仅当本机保留对照目录和原始产物时运行
python3 labs/34-closure/stream_control.py
# 离线检查首轮失败原因与折叠通过证据
python3 -m unittest discover -s tests -p test_closure.py -v
```

## 同口径结果

时钟 50 ns，边界 422,500 µm²，九角最差余量取未舍入值。功耗用 TT、nom SPEF，活动率按每周期 0.01、0.10、0.25 次翻转排列。能量为中档活动率下的整请求估算。

| 指标 | 折叠历史 | 折叠首轮 | 流式历史 | 流式首轮 | 流式独立对照 |
|---|---:|---:|---:|---:|---:|
| 标准单元面积 µm² | 101074 | 100495 | 167164 | 167164 | 167164 |
| 线长 µm | 365322 | 365182 | 543873 | 543854 | 543851 |
| 建立 ns | 22.728360282 | 22.852186568 | 12.681113407 | 12.681053011 | 12.681120513 |
| 保持 ns | 0.385667953 | 0.311076007 | 0.355995465 | 0.355730122 | 0.356017448 |
| 电容 / 转换 | 1 / 5 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| 全局使用率 % | 18.30 | 18.30 | 27.33 | 27.33 | 27.33 |
| 溢出 / 详细布线错误 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| 天线违规网 / 引脚 | 未记录 | 0 / 0 | 未记录 | 0 / 0 | 0 / 0 |
| 低档 mW | 1.36573601 | 1.36532413 | 1.34689896 | 1.34688430 | 1.34687300 |
| 中档 mW | 1.51512201 | 1.51383702 | 1.38604804 | 1.38603349 | 1.38602091 |
| 高档 mW | 1.76294078 | 1.76021073 | 1.45127741 | 1.45126344 | 1.45124819 |
| 能量 µJ | 1055.752 | 1054.856 | 965.532 | 965.522 | 965.513 |

[独立对照](stream-control.json)满足逐项无退化要求，但未精确重现历史线长。第 45 步 DEF 与首轮不同，说明详细布线结果发生变化，不能从单次对照推断每次结果必然相同。流式两轮天线修复均从 21 网、25 引脚降至零。原始分析仅涵盖数字子模块，不含整芯片电源、LVS 或制造签核。

本节存档的脚本和哈希以本次证据提交为准。要在后续版本中按当时的来源核验，请在该提交的独立检出中执行 `python3 labs/34-closure/stream_control.py --check labs/34-closure/stream-control.json`。首轮的失败状态必须保留。
