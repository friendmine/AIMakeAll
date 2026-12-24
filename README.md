# AIMakeAll · 芯片设计、模型研发与推理实验课

在自己的电脑上设计一块 **4×4 INT8 数字 NPU**，从随机权重训练一个小型 Transformer，再让同一份 RISC-V 固件带着模型在 QEMU 和 PicoRV32 上生成。沿着一个输出字节，你可以回查它的预测分数、产生分数的投影，以及电路在哪一拍等待读取权重。

**第一次来，先试着解释一个字节。** 在项目根目录运行 `make learn`，用浏览器打开 `build/learn/index.html`。进入「动手推演」，输入 `Th`。模型选中 `e`，你可以把它的分数 **9.2717** 一路追到包内偏移 **67,201 B** 处的权重，再换自己的提示验证。生成学习页只需 Python 3.10+ 标准库，也可直接运行 `python3 tools/learn/build.py`。[逐项推导](docs/learn/BYTE.md) · [九阶段自学路线](docs/learn/README.md)

![实验 02 的前馈投影从 1216 拍减到 960 拍；实验 03 的同一份 RV32 固件在 QEMU 与 PicoRV32 加 RTL 阵列上均生成 2、5、6、结束符](docs/images/course-overview.svg)

**02 · 1216 → 960 拍**，固定权重，改为同拍读取激活与权重。**03 · `2 → 5 → 6 → EOS`**，两端各执行 40 条投影命令，256 个整数逐项吻合。[投影周期对照](labs/02-trained-projection/README.md#第三步--读懂两次取舍) · [固件执行路径](docs/images/generation-path.svg) · [实测报告](labs/03-rv32-generation/verified-run.json) · [串口原始记录](labs/03-rv32-generation/sample-0.uart)

[第一课](#从一个乘加到一次生成)　·　[自学与编程](#从自测到独立实现)　·　[37 个实验怎么学](#课程路线)　·　[知识覆盖图](#知识覆盖图)　·　[按本机环境选入口](#按本机环境选实验)　·　[毕业设计](labs/36-capstone/exam.md)　·　[参考材料](#参考材料)

**37 个实验 · 85 节课 · 170 道自测**　[第二套系统](#second-system) 已从自写反向传播走到两套数字阵列。输入 `Th`，768 个分数逐位相同，V2 入选的折叠阵列完整请求 **8,666,414 拍**。[查看 V2 同轮复验](tests/verification/INTEGRATION.md)

## 从一个乘加到一次生成

会读 Python 循环、会乘矩阵，就可以从实验 00 开始。仓库根目录下只需 Python 3.10+ 和 make。先算输出左上角，再让程序给出整个矩阵。

```sh
make demo
```

结果是 `[[11, -15], [7, 8]]`。左上角的 **11** 来自 `1 × 2 + (−2) × (−3) + 3 × 1`。接着在有 C 编译器的环境运行 `make linear`：把点积从 3 项延长到 257 项，设备一次最多接收 256 项。试着在代码里找到两段部分和在哪里相加，以及为什么偏置只加一次。[00 · 带符号乘加](labs/00-int8-matmul/README.md) · [01 · 第 257 项](labs/01-linear257/README.md)

## 从自测到独立实现

| 现在想做什么 | 从这里开始 | 怎样检查自己 |
| --- | --- | --- |
| 找出基础缺口 | [18 个领域的第一课](docs/learn/FOUNDATIONS.md) | 离线页先做 18 题入学自测，按错题回看推导。85 节共 170 题，七天后可复习，记录可导出 |
| 理解一次真实生成 | [从 Th 到 e](docs/learn/BYTE.md) | 逐步查看两层四头的注意力、九个投影、KV、分数与部分和。网页自检使用实验 17 冻结样本，命令数按形状推算 |
| 自己写出关键部分 | [七个编程任务](docs/learn/README.md#七个编程任务) | `make practice` 创建个人副本，`make grade` 检查边界、梯度和新数据，`make grade-rtl` 让参考阵列仿真核对自己的投影 |
| 让自己修好的电路跑模型 | [乘加电路排错](docs/learn/README.md#把自己的电路装进阵列) | 在个人副本定位三处故障，运行 `make grade-chip` 检查全部输入对，再把修好的 16 个乘加单元接入阵列，核对自训分类头的 144 个整数 |
| 证明能换题独立做 | [37 份迁移练习](docs/learn/PRACTICE.md) · [30 个专题切入点](docs/learn/DEEPER.md) | 在「我的记录」中换一组数据复测九个阶段。再交自己的代码和错误轨迹，由评审人更换预算、输入与故障。个人毕业考核待真人验证 |

离线学习页的 287 条索引来自项目的课程表，可以按术语、书名缩写或模块编号检索。各模块的原始交付与验收条件随索引展示，实施状态见[课程状态总表](docs/CURRICULUM.md#课程状态总表)。

## 课程路线

00–36 均有作者运行记录。28–36 进入[独立设计阶段](docs/learn/STUDIO.md)，每章可从空白作业开始。第一次学习建议沿 00–19 建立芯片、模型、推理三项基础。20–23 是系统与应用选修；准备做综合设计时可从 19 直接进入 24。24 与 25 可并行，26 使用 24 选出的 RTL。[课程状态总表](docs/CURRICULUM.md#课程状态总表) · [实施顺序](docs/ROADMAP.md)

| 单元 | 要解决的问题 | 实验与阶段交付 |
| --- | --- | --- |
| 算术与第一层投影 · 00–03 | 一个点积怎样变成时钟沿上的乘加？第五行输入怎样放进四行阵列？ | [00 乘加](labs/00-int8-matmul/README.md) → [01 分块](labs/01-linear257/README.md) → [02 训练与阵列](labs/02-trained-projection/README.md) → [03 固件生成](labs/03-rv32-generation/README.md)。交一段读数波形和两端相同的生成记录。 |
| 推理运行时 · 04–07 | 为什么首符号更快，后续符号反而多花 907 拍？哪些权重可以复用，何时必须重新打包？ | [04 同机计时](labs/04-rv32-performance/README.md) → [05 预打包](labs/05-weight-prepack/README.md) → [06 模型切换](labs/06-model-switch/README.md) → [07 融合 Q/K/V](labs/07-fused-qkv/README.md)。交冷、热请求周期和坏包零命令记录。 |
| 训练与质量 · 08–11 | 怎样判断模型学会了任务？缩窄前馈层或量化词表输出会损失什么？ | [08 字节任务](labs/08-byte-transfer/README.md) → [09 词表投影](labs/09-vocabulary-head/README.md) → [10 自然语言训练](labs/10-language-model/README.md) → [11 宽度对照](labs/11-model-width/README.md)。交数据划分、训练曲线、留出集成绩与选择理由。 |
| 阵列与数据搬运 · 12–14 | 行列尾块怎样算对？当接收端暂停时，怎样保证请求既不丢失也不重复？ | [12 矩阵分块](labs/12-matrix-tiles/README.md) → [13 DMA 仲裁与队列](labs/13-dma-fifo/README.md) → [14 流式阵列](labs/14-streaming-array/README.md)。交整数对照、背压波形及同库同约束的面积和时序。 |
| 编译与整机推理 · 15–19 | 怎样把一个检查点变成设备识别的九个投影？换一档内存预算，原先的方案还合适吗？ | [15 执行计划](labs/15-execution-plan/README.md) → [16 KV 缓存](labs/16-kv-cache/README.md) → [17 整机生成](labs/17-language-soc/README.md) → [18 联合选型](labs/18-joint-selection/README.md) → [19 迁移诊断](labs/19-transfer/README.md)。交模型包、逐步分数和首处分歧的位置。 |
| 系统与应用 · 20–23 | 模型如何选择工具？同一投影经过 Linux 驱动、网络或扩展内存后，多了哪些开销？ | [20 单次工具调用](labs/20-tool-agent/README.md) · [21 Linux PCIe 驱动](labs/21-linux-driver/README.md) · [22 双虚拟机 TCP](labs/22-network-pcie/README.md) · [23 CXL Type 3 放置](labs/23-cxl-placement/README.md)。交工具返回值、往返计时或权重与 KV 的搬运字节数。 |
| 独立设计 · 24–26 | 访存少了，整机能快多少？改变训练目标后谁受益？胜出电路布线后还满足约束吗？ | [24 整机瓶颈](labs/24-design-challenge/README.md) · [25 中文语料消融](labs/25-model-study/README.md) · [26 布线后时序](labs/26-postroute/README.md)。交开发集上冻结的设计选择、确认结果与物理代价。 |
| 个人调度 · 27 | 一条命令从哪里来，返回的部分和去了哪里？ | [27 分块调度器](labs/27-scheduler/README.md) · [独立迁移考核](labs/27-scheduler/exam.md)。交自己的调度程序、逐条命令、首个错误与整机记录。 |
| 独立设计 · 28–36 | 模型、编译器、阵列怎样在同一预算下取舍？ | [逐章教材](docs/learn/STUDIO.md) · [独立评审](labs/36-capstone/exam.md)。交付模型、两种后端、真实固件与取舍依据。 |

## 实验 27 · 让自己的命令驱动阵列

`make practice` 创建个人副本，完成 `labs/my_solutions.py` 中的 `project(rows, weights, limit, issue)`。先用 `make lab27-soft` 检查打包与部分和合并，再用 `make lab27-tiles` 驱动 RTL，最后用 `make lab27` 将本人发出的命令编入实验 17 的 RV32 固件。旧版三参数作业需要按[空白接口](tools/learn/starter.py)补上 `issue`。教师复现单独使用 `make lab27-reference`。

| 同一模型与提示 Th | 每段最多 32 项 | 每段最多 13 项 |
| --- | ---: | ---: |
| 首步 / 后两步命令 | 304 / 184 / 184 | 848 / 520 / 520 |
| 成功的 DMA 读事务 | 102,400 | 102,400 |
| 部分和写回次数 | 2,688 | 7,552 |
| 完整请求周期 | **15,070,329** | **15,487,017** |

两档均生成 `e`、空格、`a`，同 ELF 的 CPU 路径均为 18,296,030 拍。减小分段上限后读取量不变，多出的命令与部分和让整机多花 **416,688 拍**。两档各 768 个分数与标量路径逐位相同，与实验 17 冻结参考的最大绝对误差约 1.91×10⁻⁶。

**个人验收**需要通过 5 个定向与 100 个随机形状，逐条核对命令、输入字、返回值与合并，拦截八种故障，再用新提示复验。作者基线共 1,905 条阵列命令、4,632 个正确整数。选型题还要处理两个模型都能入选时的最快方案。独立真人考核待执行。[原理与实测](labs/27-scheduler/README.md) · [原始报告](labs/27-scheduler/verified-run.json) · [验收记录](docs/VALIDATION.md#实验-27-个人调度器)

<a id="second-system"></a>

## 第二套系统 · 28–36

**同一个模型，两套真实 RTL，先验算再选型。** 重新训练两层 GQA 语言模型，编译九个投影，在同一台 PicoRV32 上用同一份固件输入 `Th`。两端都生成 `e`、空格、`a`。V2 的折叠版加速器占 100,495 µm²，比流式版少用 66,669 µm² 标准单元面积，完整请求多 480 拍。两版均通过九角时序和电气检查，按面积优先的规则选择折叠版。

**为什么运行结果可能不同？** `make lab36` 使用[教学基线](labs/36-capstone/verified-run.json)，折叠版当时还有电气违规，因此选流式。V2 的 [物理修复](labs/34-closure/optimized.md) 改变了可选方案。按[专机复现步骤](docs/STUDIO_REPRODUCTION.md)用同一轮实验 31 和 34 的产物执行 `make lab36-fresh` 和 `make verify-delivery`，可核对正式选型与交付包。

| 教材与实验 | 作者实测 | 验收要点 |
| --- | --- | --- |
| [28 · 四路折叠阵列与数据复用](labs/28-folded/README.md) | 双阵列 79 组逐项一致。宽 32 前填充 688→1,328 拍，阵列面积 75,537→40,799 µm² | 尾块、背压、复位、周期与逐项结果全过，50 ns 建立余量非负 |
| [29 · 手写反向传播与 AdamW](labs/29-autodiff/README.md) | 框架梯度最大差 1.78×10⁻¹⁵，中心差分最大差 5.47×10⁻¹⁰ 以内 | 梯度差 <10⁻⁹，差分 <10⁻⁶，三次 AdamW 更新并清零 |
| [30 · 从字节到自主训练的 Transformer](labs/30-transformer/README.md) | 34,784 参数。验证 PPL 7.9255，二元模型 12.2389，测试 8.2876 | 逐层、梯度、首步误差 <10⁻⁸，因果与断点恢复通过，验证优于基线 |
| [31 · 分组查询注意力与 KV 缓存](labs/31-gqa/README.md) | KV 每位置 512→256 B，三种子平均测试 PPL 9.868→10.182，完整请求 14,208,937→13,932,161 拍 | ELF 实占与理论相等，缓存对重算误差 <2×10⁻⁵，固件逐项误差 <0.002 |
| [32 · 图编译、存储复用与双后端](labs/32-compiler/README.md) | 两图临时池 816/1,200 B。两种阵列各执行 48/44 条命令 | 中间值精确，活跃地址不冲突，坏图零提交 |
| [33 · 用周期决定是否加速 GELU](labs/33-nonlinear/README.md) | GELU 短请求 13,962,771→8,594,864 拍，长请求 71,585,440→49,445,202 拍 | 22,070 点误差 ≤0.0046，测试 PPL 上升 ≤1%，两条提示输出不变 |
| [34 · 九角时序、电气修复与能耗](labs/34-closure/README.md) | 教学基线的折叠版有 1 项电容和 5 项转换违规。V2 修复后两版均为 0/0，活动率 0.1 时流式和折叠分别估算 965.5 和 1,054.9 µJ | 九角建立保持非负、布线零错误、电气两项清零才可入选 |
| [35 · 多请求服务与缓存隔离](labs/35-serving/README.md) | 主机串行/四路吞吐中位数 7,299/19,600 B/s，后续间隔 p95 约 141/171 µs | 逐请求结果一致，取消与拒绝符合预期，活动 KV ≤16 KiB，最终预留零 |
| [36 · 从需求到整机交付](labs/36-capstone/README.md) | 两套 RTL 的 768 项一致。Th 为 8,665,934/8,666,414 拍。教学基线选流式，V2 同轮交付选折叠。基线换题 Chip 两端均为 13,494,507 拍 | PPL ≤12、KV ≤24 KiB、面积 ≤180,000 µm²，周期与物理门槛全过。真人考核待执行 |

[九章教材与环境](docs/learn/STUDIO.md) · [逐项交付与原始记录](docs/ROADMAP.md#独立设计与迁移) · [毕业设计任务单](labs/36-capstone/exam.md)

先用 `make studio-init` 生成 `labs/my_design/` 下的个人作业。以实验 29 为例，`make lab29-student` 批改个人实现，`make lab29` 复现参考解。28–35 每章独立验收，36 冻结调度器与九份实现。公开题和换题演练均有作者记录，独立答辩及七天后复验待真人完成。

28、32 统计阵列拍数，31、33、34、36 读整机时戳。33 的表包含软件查表对照，短请求改用数字 ROM 额外节省 17,620 拍。34 的能量仅为 MMIO、DMA 和阵列在指定活动率下的估算。35 在单线程主机上测量。

## 样课 · 第五个符号值多少拍

实验 02 的输入有 **5 行 × 16 项**，前馈层有 **32 个输出通道**。4×4 阵列一次最多计算 4 行、4 个通道。先试着在纸上圈出第 5 行，再算并行读取能省多少拍。

1. **从张量算命令。** 5 行要分成 `4 + 1` 两个行块，32 个通道分成 8 个列块，因此一层共发 `2 × 8 = 16` 条命令。第五个符号独占最后一组 8 个块。
2. **从命令算周期。** 每块都沿 16 项做归约。共享端口分两拍读激活和权重，分库存储能在同一拍各读一个字，每块省 16 拍。保持模型、装载量和输出相同，整层恰好省下 `16 × 16 = 256` 拍。
3. **用波形检查推导。** 运行 `make projection-rtl`，在首块 VCD 中找到同拍的 `read_a` 和 `read_b`，再找到随后的 `mac_fire`。然后把提示截成 4 行，先预测命令数，再用实验手册中的迁移命令验证。[推导、波形与四行迁移题](labs/02-trained-projection/README.md)

**怎样把整数接回模型？** 阵列为每个输出返回一个 INT32 点积。CPU 将它乘以激活尺度和该输出通道的权重尺度，加一次偏置后送入 GELU。逐项比较整数可以查出阵列计算错误；在留出集上比较困惑度和整段生成，可以判断量化的代价。沿着这两项检查，就能把电路波形和模型质量联系起来。[实验 02 的量化与生成记录](labs/02-trained-projection/verified-run.json)

## 知识覆盖图

下面四个方向都有已运行的实验。完整知识图还收录了十八个领域的先修课和进阶规划，各专题的教材、实现与试读进度可分别查阅。[可放大的知识全景图](docs/images/knowledge-atlas.svg) · [高清 PNG](docs/images/knowledge-atlas.png) · [课程状态总表](docs/CURRICULUM.md#课程状态总表)

| 学习方向 | 从实验中掌握的知识 | 遇到问题时查哪门课 |
| --- | --- | --- |
| **芯片设计** | INT8 乘法与 INT32 累加、4×4 分块、局部存储端口、DMA 握手、背压与复位。用综合后的面积和布线后的建立／保持余量解释 RTL 选择。 | [数字设计与时序](docs/DIGITAL_DESIGN_TIMING.md) · [系统化验证](docs/SYSTEMATIC_VERIFICATION.md) · [体系结构与存储](docs/ARCHITECTURE.md) |
| **模型研发** | 按文档划分训练、验证和测试集。用交叉熵训练两层因果模型，再和只看前一字节的 bigram 比较。实验 10 的英文测试集字节困惑度分别为 8.37 和 13.25，越低表示对真实下一字节赋予的概率总体越高。 | [数学与深度学习](docs/UDL_FOUNDATIONS.md) · [从零实现 LLM](models/README.md) · [MiniMind 源码对读](docs/MINIMIND_INTEGRATION.md) |
| **推理部署** | 把投影打包交给阵列，注意力与归一化留在 CPU。为复用历史位置的键和值，实验 16 每个位置需留出 2（K/V）× 2 层 × 32 维 × 4 B = 512 B，再比较缓存与前缀重算的代价。 | [AI 编译](docs/AI_COMPILATION.md) · [CS:APP 系统基础](docs/CSAPP_FOUNDATIONS.md) · [操作系统原理](docs/OSTEP_FOUNDATIONS.md) |
| **系统与评测** | 用 QEMU 核对设备行为，用 PicoRV32 RTL 数拍；在虚拟系统中辨认设备提交、网络往返与 CXL 搬运各自的成本。 | [仿真可信度](docs/SIMULATION_CREDIBILITY.md) · [网络](docs/NETWORKING_FOUNDATIONS.md) · [PCIe](docs/PCIE_IO_FOUNDATIONS.md) · [CXL](docs/CXL_MEMORY_FOUNDATIONS.md) |

<details>
<summary><strong>展开十八个知识领域的全图与专题路线</strong></summary>

[![芯片与 AI 的知识全景，含三项能力的数据流、18 个领域、27 个实验及验收边界](docs/images/knowledge-atlas.png)](docs/images/knowledge-atlas.svg)

原图展示 00–26。新阶段见[27–36 的依赖与交付](docs/PROJECT_MAP.md#个人设计阶段)。00–36 已有作者实测；LFS、因果推断、多模态等专题按课程节点逐章交付。[领域索引](docs/KNOWLEDGE_COVERAGE.md) · [单层算术与系统扩展图](docs/images/knowledge-coverage-v9.png) · [实验 09–23](docs/EXPERIMENTS_09_23.md) · [里程碑与毕业题](docs/ROADMAP.md)

按计划推进时，可以查看十组深化实验、十条补全路线和六项跨层补强各自的交付物与验收条件。[课程目录](docs/CURRICULUM.md) · [全景规划](docs/PROJECT_MAP.md) · [十条补全路线](docs/CHIP_AI_COMPLETENESS.md) · [六项跨层补强](docs/CHIP_AI_COMPLETENESS.md#六项跨层补强)

想练习如何从需求反推设计，可以从实时系统、多模态或因果专题选择一个约束，带入综合实验比较候选方案。[三门专题](docs/CHIP_AI_COMPLETENESS.md#实时-多模态与因果课程) · [从需求出发的整体设计取舍](docs/CHIP_AI_COMPLETENESS.md#design-从需求出发的整体设计取舍)

</details>

## 按本机环境选实验

- **手边只有 Python 和 make**　从 `make demo` 开始。装有 CPU 版 PyTorch，可以直接用 `make lab10` 训练英文技术文本模型。
- **想先看电路工作**　有 Verilator 和 C++ 编译器即可运行 `make projection-rtl`，用随仓库提供的张量观察读端口和乘加波形。
- **想先验一次整机**　在 Verilator 和 C++ 之外准备带 newlib/libm 的 RV32IM 裸机工具链，运行 `make language-ci`。它用冻结模型在 CPU、NPU 两条路径各生成三个字节，逐项核对 768 个输出分数。

<details>
<summary><strong>展开实验命令、额外依赖与常用检查</strong></summary>

以下命令都在仓库根目录运行。每行在 Python 3.10+ 和 make 之上列出所需工具。

| 本机另需的工具 | 实验入口 | 运行后可以核对什么 |
| --- | --- | --- |
| 基础环境即可 | [00 · 手算一个乘加](labs/00-int8-matmul/README.md) · `make demo` | 输出矩阵左上角应为 **11**，即 `1 × 2 + (−2) × (−3) + 3 × 1` |
| 宿主 C 编译器 | [01 · 找到第 257 个乘积](labs/01-linear257/README.md) · `make linear` | 257 项拆为 256 + 1，合并部分和后，35 个整数与 Python 参考逐项一致 |
| Verilator、C++ 编译器 | [02 · 重放已训练模型的投影](labs/02-trained-projection/README.md) · `make projection-rtl` | 用仓库自带的张量复现 1216 拍和 960 拍，在波形里找到同一拍发出的两次读请求 |
| Verilator、C++ 编译器、CPU 版 PyTorch | [02 · 从随机权重重训](labs/02-trained-projection/README.md) · `make projection-train` | 在同一电路上把前馈宽度从 32 改为 24，比较留出集困惑度和投影周期 |
| 实验 02 的重训环境，加 RV32IM 裸机工具链和[项目版 QEMU 9.2.4](simulator/qemu-v0/README.md) | [03 · 用同一固件追踪生成](labs/03-rv32-generation/README.md) · `make generation` | 对照两端的投影整数和生成符号。默认样本首个整数为 **−18069**，首个生成符号为 **2** |
| 实验 02 的重训环境，加 RV32IM 裸机工具链 | [04 · 同一台 PicoRV32 的性能对照](labs/04-rv32-performance/README.md) · `make performance` | 分别核对提示词和每个生成步的纯 CPU / NPU 周期、数值和瓶颈 |
| 与实验 04 相同 | [05 · 权重现场打包与预打包](labs/05-weight-prepack/README.md) · `make prepack` | 在同一份固件上核对首次、重复请求和逐符号周期，计算额外 RAM 与回本次数 |
| 与实验 04 相同 | [06 · 同一固件切换模型](labs/06-model-switch/README.md) · `make model-switch` | 连续运行宽度 32 和 24 的模型，逐项核对尺度和输出，从总线验证坏包零命令 |
| 与实验 04 相同 | [07 · 融合 Q/K/V 投影](labs/07-fused-qkv/README.md) · `make fused-qkv` | 比较浮点、整数与阵列三条路径，把量化质量、冷/热首符号和完整生成放在同一份报告中 |
| 与实验 04 相同 | [08 · 字节任务与受约束选型](labs/08-byte-transfer/README.md) · `make byte-transfer` | 重训两个宽度，先按质量和内存筛选，再用验证编号选型，在留出编号上核对逐字节生成与周期 |
| CPU 版 PyTorch | [10 · 从随机权重训练](labs/10-language-model/README.md) · `make lab10` | 用仓库自带的英语技术语料训练两层四头模型，和只看前一个字节的 bigram 基线比较测试困惑度 |
| Verilator、C++、RV32IM 裸机工具链 | [整机快速回归](labs/17-language-soc/README.md#快速整机回归) · `make language-ci` | 直接用冻结模型比较 CPU 与 NPU 的 768 个分数，无需重训 |
| CPU 版 PyTorch、Verilator、C++、课程版 QEMU 构建环境；21–22 另需 Go 和 Alpine 镜像 | [21–23 · Linux、网络与 CXL](docs/EXPERIMENTS_09_23.md#复现环境) · `make lab21`、`make lab22`、`make lab23` | 21–22 在 Linux 客体中提交和传输投影；23 用 QEMU qtest 检查内存放置 |
| 与实验 04 相同 | [24 · 整机设计取舍](labs/24-design-challenge/README.md) · `make lab24` · [25 · 中文模型研究](labs/25-model-study/README.md) · `make lab25` | 在三种提示长度上比较四个设计，再用另一份语料做三种子的等预算消融 |
| LibreLane 3、OpenROAD、Sky130A PDK 与 HD 单元库 | [26 · 布线后对照](labs/26-postroute/README.md) · `make lab26` | 在同一版图预算下比较两块 NPU 的面积、拥塞和提取寄生后的时序 |
| Verilator、C++，整机再加 RV32IM 工具链和 newlib/libm | [27 · 个人调度器](labs/27-scheduler/README.md) · `make lab27-tiles`、`make lab27` | 从个人打包字到真实总线写回。用冻结模型，无需重训 |
| PyTorch、NumPy。28 还用 Verilator、Yosys、OpenSTA 与 SKY130 HD | [28–30 · 阵列、反向传播与训练](docs/learn/STUDIO.md) · `make lab28` 至 `make lab30` | 从四路电路与手写反向传播分别开始 |
| PyTorch、NumPy、Verilator、C++、RV32IM GCC 与 newlib | [31–33 · GQA、编译与非线性](docs/learn/STUDIO.md) · `make lab31` 至 `make lab33` | 对照紧凑 KV、双后端中间量与五条整机路径 |
| 31 环境。34 和 36 个人版另需 26 的物理工具 | [34–36 · 物理、服务与毕业设计](docs/learn/STUDIO.md) · `make lab34` 至 `make lab36` | 35 可直接读取 31 的本地检查点。36 参考版核对布线归档，个人版使用本人 RTL 重跑 |

- **软件起步**　`make test` 运行 Python 回归，部分用例需要宿主 C 编译器。`make connections` 运行梯度核对、编码、链路与助手纠错练习。[实验 01 手册](labs/01-linear257/README.md)
- **仿真与综合**　有 Verilator 和 C++ 编译器时，可用 `make rtl-test` 核验实验 00 的单个乘加器。有 Yosys 时，`make projection-synth` 可综合实验 02 的两种局部存储配置。`make eda-doctor` 可盘点已有工具。[本地 EDA 环境](docs/LOCAL_EDA_ENVIRONMENT.md) · [重复工具的统一方案](docs/EDA_TOOLCHAIN_CONSOLIDATION.md)
- **设备与裸机生成**　构建带教学 NPU 的 QEMU 后，运行 `make device-test` 检查设备协议。实验 01 的两档预算对照用 `make design-trial`。实验 03 首次缺少检查点时会按实验 02 的配方重训，换一组提示符号用 `make generation GEN_SAMPLE=1`。[QEMU 构建说明](simulator/qemu-v0/README.md) · [实验 03 工具链与数学库要求](labs/03-rv32-generation/README.md#运行)
- **计时口径**　实验 03 将前馈升维投影交给设备，RV32 负责注意力、KV 缓存和符号选择。QEMU 核验设备行为和命令顺序，RTL 报告分别给出阵列周期和含软件浮点、轮询、串口诊断的整步周期。实验 04 用同一台 PicoRV32 的周期计数器做纯 CPU 对照，生成结束后统一输出日志。[仿真原则](docs/SIMULATION_FIRST.md) · [系统架构](docs/ARCHITECTURE.md)

</details>

## 从需求到独立交付

先做实验 24 的设计评审，再做[实验 36 独立毕业设计](labs/36-capstone/README.md)。做实验 24 时，先登记质量与内存预算、短中长三种提示下的周期预测，再在开发集上冻结方案。评审人随后给出未公布的提示和一份故障张量。提交模型、RTL 改动与推理记录，说明落选方案的代价，并找出故障的第一个错误值。作者已演练这套流程，独立真人试读待完成。[无答案任务单与评分表](labs/24-design-challenge/exam.md)

想看设计评审怎样引用数据，可读三份已完成的作者实验。

| 问题 | 作者实测 |
| --- | --- |
| 减少访存能让整机快多少？ | 四行 Q/K/V 调度加权重整字读取，使 24 字节开发提示的首步 DMA 读事务从 440,320 降至 162,304；三条新确认请求的完整周期合计从 234,755,553 降至 234,193,381，省 **0.239%**。长提示首步有 45.7% 的周期在 CPU 注意力与 KV 上。[实验 24](labs/24-design-challenge/README.md) |
| 换一份语料，训练目标怎样选？ | 中文课程语料中，将 ASCII 目标加权后，三种子的平均验证 ASCII NLL 从 3.372 降至 3.146，整体测试 PPL 从 12.586 升至 12.912。同一量化模型在 CPU 和 NPU 均从“时序”续出“有”。[实验 25](labs/25-model-study/README.md) |
| 胜出电路布完线还满足约束吗？ | 在 SKY130HD 的同一个 650 × 650 µm 区域内布两版 NPU，分别检查详细布线、九个角的建立与保持时序、最大电容和转换时间。保持修复后，整字读取版最差建立 / 保持余量为 **+29.064 / +0.385 ns**；仍有 50 项电容和 1,714 项转换时间违规。[实验 26 与修正结果](labs/26-postroute/README.md) |

<details>
<summary><strong>展开实验 04–23 的成绩单、计时口径与原始报告</strong></summary>

### 实验 04 整机成绩单

同一个实验 03 检查点、同一份计时固件，只切换前馈升维投影的执行者。两种路径都将默认提示复述为 `2 → 5 → 6 → EOS`。

| 生成阶段 | 纯 CPU 周期 | CPU + NPU 周期 | 差异 |
| --- | ---: | ---: | --- |
| 处理 5 个提示符号，选出第一个符号 | 5,632,515 | 5,591,372 | 少 41,143 拍（0.73%） |
| 后续逐符号生成，三步合计 | 6,065,899 | 6,068,620 | 每步多 907 拍 |

提示词阶段，CPU 上的 Q/K/V 投影占 NPU 路径分段计时的 **45.73%**。逐符号时每步仍须打包 8 个块，生成 EOS 时 GELU 成为最大单项。另一组留出提示也复现了两阶段的收益方向。[逐步周期与瓶颈](labs/04-rv32-performance/README.md) · [实测报告](labs/04-rv32-performance/verified-sample-0.json)

**验收**要求四次运行各核对 256 个投影整数、44 个输出分数和 4 个生成符号，CPU 路径的设备命令为零。独立读者还需换一个留出提示，先预测、再用周期解释一项设计选择。试读任务已备好，待真人执行。[独立试读任务单](labs/04-rv32-performance/reader-task.md)

### 实验 05 权重预打包

把固定权重在 PicoRV32 上提前排好，只改软件布局。默认样本中，相对现场打包，首次完整请求从 **11,658,570 拍降到 11,609,807 拍**，已包含一次准备的 **14,381 拍**。同一模型驻留时，重复请求为 **11,595,403 拍**，每次节省 **63,167 拍（0.54%）**。

| 单符号生成，与各自固件的纯 CPU 相比 | 实验 04 现场打包 | 实验 05 现场打包 | 实验 05 预打包 |
| --- | ---: | ---: | ---: |
| 默认样本，后三步各自的周期差 | 慢 907 拍 | 慢 736 拍 | **快 11,891 拍** |

每路径每请求须核对 256 个整数、44 个输出分数和 4 个生成符号，分数相对独立参考的绝对误差须 ≤ 0.0001。另须用总线记录证实预打包缓冲在三个请求中分别写入 512、0、0 B。权重工作缓冲从 64 B 增至 512 B，净增 **448 B**；首次请求结束已净省 **48,763 拍**。另一组留出提示复现了同样的收益。[逐步成绩单、存储账本与验收](labs/05-weight-prepack/README.md) · [默认实测报告](labs/05-weight-prepack/verified-sample-0.json)

### 实验 06 连续切换模型

同一份 RV32 固件在 PicoRV32 与 4×4 RTL 阵列上按 **A → A → B → A** 连续生成。A 的前馈宽度为 32，B 为 24。第二次 A 换了地址仍命中缓存；切回 A 时，原来的单槽已被 B 使用，必须重新打包。

| 同一次启动 | 首次 A | 再次 A | 切至 B | 切回 A |
| --- | ---: | ---: | ---: | ---: |
| CPU 写入预打包缓存 | 512 B | **0 B** | 384 B | 512 B |
| NPU 投影命令 | 40 | 40 | 30 | 40 |
| 默认提示的首个投影整数 | −18,069 | −18,069 | −2,510 | −18,069 |

**验收**逐项检查了四个请求的 124 个量化尺度、960 个投影整数、176 个 logits 和 16 个生成符号。默认提示的 logits 最大绝对误差为 0.0000028611，低于 0.0001 门槛。四种坏包在各自请求内均为 **零设备命令、零寄存器写入、零 DMA、零缓存写入**。随后合法 A 仍能直接命中并生成。两个留出提示和空目录重建均已通过。[实验步骤与验收](labs/06-model-switch/README.md) · [默认样本](labs/06-model-switch/verified-sample-0.json) · [迁移样本](labs/06-model-switch/verified-sample-1.json)

### 实验 07 融合 Q/K/V 投影

用同一份 PicoRV32 固件加载宽度 32 的 A 和宽度 24 的 B，每条路径都运行 **A → 异址 A → B → A**。下表为默认提示、模型 A 的整机周期。首符号含完整包校验和缓存选择，后三个生成步逐步计时，完整请求量到 EOS。

| 实测区间 | RV32 浮点 Q/K/V | RV32 INT8 Q/K/V | NPU INT8 Q/K/V |
| --- | ---: | ---: | ---: |
| 冷 A 到首符号 | 8,057,092 | 6,025,788 | **5,939,153** |
| 异址热 A 到首符号 | 8,115,597 | 6,084,293 | **5,978,389** |
| 后三个生成步合计 | 6,038,156 | 4,814,927 | **4,757,552** |
| 冷 A 完整请求 | 14,095,617 | 10,841,084 | **10,697,074** |

**冷首符号相对浮点少用 26.29%，相对 RV32 INT8 再省 86,635 拍。** 异址 A 命中后没有重写缓存，逐字节确认包内容却比冷 A 重建多用 39,236 拍。原址 A 命中时，首符号为 5,907,012 拍。

**质量与验收。** A、B 量化后的困惑度分别为 2.208821、2.219613，相对仅前馈量化分别上升 0.0386%、0.0080%，两者的 64 条留出序列均全部生成正确。全留出集完成 H1 阵列重放，两个提示另完成整机逐项核对。三条路径均通过六种坏包零设备命令、零 DMA、零缓存写入及随后恢复的检查。[完整周期、步骤与验收标准](labs/07-fused-qkv/README.md) · [默认报告](labs/07-fused-qkv/verified-sample-0.json) · [第二组提示](labs/07-fused-qkv/verified-sample-1.json)

### 实验 08 换一个生成任务

给同一台 PicoRV32 和 4×4 阵列输入七个字节 `R152=1>`，让模型生成状态词和换行。**选宽度 32 + NPU。** 它在 64 条测试记录上全部答对。宽度 24 的模型包小 704 B，推理也更快，却在这条提示上把 `ok` 生成为 `nk`，浮点与量化均只答对 32/64。

| 宽度 32，默认测试编号 | RV32 浮点 Q/K/V | RV32 INT8 Q/K/V | NPU INT8 Q/K/V |
| --- | ---: | ---: | ---: |
| 完整冷请求，两个标志位的平均周期 | 29,556,453.5 | 25,896,846 | **25,727,129** |

三条路径的前馈升维均由 NPU 执行。对 `R152=0>`，Q/K/V 从浮点迁到 NPU 后，提示计算少 **29.68%**，后两个字节合计少 **9.26%**。此时解码计算的 **64.10%** 花在 RV32 的 256 路词表投影上。若把单包预算从 42 KiB 减至 41.5 KiB，六种配置均无法同时满足质量与容量要求。[实验手册与验收](labs/08-byte-transfer/README.md) · [默认成绩单](labs/08-byte-transfer/verified-run.json) · [独立试读任务单](labs/08-byte-transfer/reader-task.md)

### 从词表投影到整机部署

| 走到哪一步 | 能亲手验证的结果 |
| --- | --- |
| [09 · 输出层](labs/09-vocabulary-head/README.md) | 256 路输出层量化后仍答对 64/64。以相同前馈和 Q/K/V 后端对比，词表 FP32 → CPU INT8 → NPU INT8 的冷完整请求为 **25.80M → 16.29M → 15.99M 拍**。 |
| [10–16 · 模型、数字电路与执行计划](docs/EXPERIMENTS_09_23.md) | 在技术文本上训练两层四头模型；用同一 Q/K/V 负载比较两种 RTL，九行投影 **7,920 → 5,544 拍**，同时记录面积、时序、尾块与 KV 容量。 |
| [17 · 整模型生成](labs/17-language-soc/README.md) · [18–19 · 芯模选型](labs/18-joint-selection/README.md) | QEMU 与 PicoRV32 四路径的 768 个分数逐位一致。按质量选中前馈宽度 48；在另一组质量与容量约束下改选 40，并定位一次通道顺序错误。 |
| [20 · 工具选择](labs/20-tool-agent/README.md) · [21–23 · 系统扩展](docs/EXPERIMENTS_09_23.md) | 模型在 30 个留出工具任务上答对 30 个；Linux 驱动、跨虚拟机 TCP 服务和 QEMU Type 3 内存放置分别有可重放的实测记录。 |

配齐工具后运行 `make -j1 labs09-23` 可按顺序重建验收结果。每项实验也有单独命令、验收标准与原始计时口径。[按环境选入口](docs/EXPERIMENTS_09_23.md#复现环境)

</details>

## 个人学习目标

**给你一个新的输入形状，或把可用缓冲空间减半，你能独立决定该改电路、模型还是推理程序，并用实验解释为什么。** 先预测影响，再固定模型比较电路、固定电路比较模型。用波形找出阵列在哪一拍等待数据，用生成记录定位第一个有偏差的输出。最后用同一批输入比较模型质量和投影周期，写下选择理由，再换一组输入复验。[个人毕业任务](docs/CHIP_MODEL_PLAN.md#个人毕业任务) · [芯模联合实验](docs/PROJECT_MAP.md#芯模联动的实验与验收)

## 参考材料

### 主线教材与开源实现

| 资料 | 什么时候读 | AIMakeAll 学习入口 |
| --- | --- | --- |
| [《深入理解计算机系统》· CS:APP 第三版](https://csapp.cs.cmu.edu/3e/) | 第一次在 C、汇编、地址和字节之间追踪同一块数据时 | [12 章系统基础](docs/CSAPP_FOUNDATIONS.md) |
| [MIT 6.006 · Introduction to Algorithms](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/) | 需要为依赖图选择执行顺序、估算分块或调度的复杂度时 | [算法与数据结构](docs/ALGORITHMS_FOUNDATIONS.md) |
| [Operating Systems: Three Easy Pieces · OSTEP](https://pages.cs.wisc.edu/~remzi/OSTEP/) | 需要解释地址空间、并发、设备所有权和持久状态时 | [操作系统原理](docs/OSTEP_FOUNDATIONS.md) |
| [Linux From Scratch · 13.1-systemd](https://www.linuxfromscratch.org/lfs/view/13.1-systemd/) | 从裸机路线扩展到 Linux，开始构建工具链和根文件系统时 | [LFS 章节与阶段](docs/LFS_FOUNDATIONS.md) |
| [Understanding Deep Learning · Simon J. D. Prince](https://udlbook.github.io/udlbook/) | 需要推导损失、梯度、优化，或解释模型的泛化与量化误差时 | [21 章与数学附录](docs/UDL_FOUNDATIONS.md) |
| [Build a Large Language Model (From Scratch) · Sebastian Raschka](https://www.manning.com/books/build-a-large-language-model-from-scratch) | 自己写注意力、组装 GPT、训练和生成时 | [七章与附录的项目映射](models/README.md) |
| [MiniMind · jingyaogong/minimind](https://github.com/jingyaogong/minimind) | 已能训练小模型，准备对照完整工程的数据、训练、推理和工具调用时 | [源码导读与 NPU 接入方案](docs/MINIMIND_INTEGRATION.md) |

实验 02、03 使用 AIMakeAll 自己训练的符号模型，实验 08 使用自训练的结构化字节模型。MiniMind 和下列框架提供工程对照，实验 10 的自然语言模型和实验 20 的工具选择器使用项目自己的训练配方。技术语料来自 CPython 3.11.7 的帮助主题。[语料来源与许可](labs/10-language-model/README.md) · [两层模型实现](models/byte_lm.py) · [符号模型实现](models/tiny_copy.py) · [课程状态总表](docs/CURRICULUM.md#课程状态总表)

实验 21–22 使用 Alpine 3.22.8 x86_64 的 virt 内核与配套网卡模块。版本、哈希与可执行入口随实验保存。[Alpine 固定镜像目录](https://dl-cdn.alpinelinux.org/alpine/v3.22/releases/x86_64/netboot-3.22.8/) · [系统实验环境](docs/EXPERIMENTS_09_23.md#复现环境)

### 按问题查原始资料

<details>
<summary><strong>数字电路与芯片设计</strong>　乘加结构、开源 CPU、验证、物理实现</summary>

- **从器件到算术电路**　先看 MOS 器件与门，再推导乘法器、流水线和时钟约束。[MIT 6.002 电路与电子学](https://ocw.mit.edu/courses/6-002-circuits-and-electronics-spring-2007/) · [6.012 微电子器件与电路](https://ocw.mit.edu/courses/6-012-microelectronic-devices-and-circuits-fall-2009/) · [6.004 算术结构与设计取舍](https://ocw.mit.edu/courses/6-004-computation-structures-spring-2017/pages/c8/c8s1/) · [6.374 数字集成电路](https://ocw.mit.edu/courses/6-374-analysis-and-design-of-digital-integrated-circuits-fall-2003/) · [ngspice 手册](https://ngspice.sourceforge.io/docs.html)
- **处理器与加速器**　实验 03 使用固定版本的 PicoRV32。Ibex 是后续集成路线，Gemmini 用来对照加速器、系统软件和 SoC 的协同设计。[RV32I 指令集](https://docs.riscv.org/reference/isa/unpriv/rv32.html) · [PicoRV32 固定提交](https://github.com/YosysHQ/picorv32/tree/ef203c2b0a3fb793280f5114941416c425c5b461) · [Ibex](https://github.com/lowRISC/ibex) · [Gemmini 源码](https://github.com/ucb-bar/gemmini) · [Gemmini 原论文](https://slice.eecs.berkeley.edu/papers/gemmini-enabling-systematic-deep-learning-architecture-evaluation-via-full-stack-integration/) · [MIT 6.823 体系结构](https://ocw.mit.edu/courses/6-823-computer-system-architecture-fall-2005/)及[教学大纲](https://ocw.mit.edu/courses/6-823-computer-system-architecture-fall-2005/pages/syllabus/) · [NVIDIA SIMT 执行模型](https://docs.nvidia.com/cuda/cuda-programming-guide/03-advanced/advanced-kernel-programming.html)
- **RTL 仿真与综合**　从波形里的握手信号追到综合后的逻辑单元。[Verilator 使用指南](https://verilator.org/guide/latest/overview.html)与[源码](https://github.com/verilator/verilator) · [Yosys 入门](https://yosyshq.readthedocs.io/projects/yosys/en/latest/introduction.html)、[完整手册](https://yosyshq.readthedocs.io/projects/yosys/en/latest/)与[源码](https://github.com/YosysHQ/yosys) · [cocotb 支持的仿真器](https://docs.cocotb.org/en/stable/simulator_support.html)
- **验证与数据完整性**　为溢出、复位和数据损坏建立独立参考与检查。[OpenTitan 验证方法](https://opentitan.org/book/doc/contributing/dv/methodology/index.html) · [SBY 的 FIFO 形式验证示例](https://yosyshq.readthedocs.io/projects/sby/en/latest/quickstart.html) · [OpenTitan ECC 生成工具](https://opentitan.org/book/util/design/index.html#ecc-generator-tool) · [OTBN 数据完整性设计](https://opentitan.org/book/hw/ip/otbn/doc/theory_of_operation.html#data-integrity-protection)
- **时序、物理实现与功耗**　了解综合、静态时序、布线和 PDK 各提供什么证据。[OpenSTA](https://github.com/parallaxsw/OpenSTA)及[VCD 功耗示例](https://openroad.readthedocs.io/en/latest/main/src/sta/doc/Examples.html#power-analysis) · [OpenROAD](https://openroad.readthedocs.io/en/latest/main/README.html) · [LibreLane 安装](https://librelane.readthedocs.io/en/stable/installation/index.html)及[手动配置](https://librelane.readthedocs.io/en/latest/installation/manual_installation/index.html) · [SKY130 PDK](https://skywater-pdk.readthedocs.io/en/main/)及[项目状态](https://skywater-pdk.readthedocs.io/en/main/status.html) · [本地环境清单](docs/LOCAL_EDA_ENVIRONMENT.md)
- **版图、网表与存储宏**　用 Magic 或 KLayout 查看版图，用 Netgen 核对版图提取的网表与原理图，再看 OpenRAM 如何生成 SRAM 宏。[Magic](https://github.com/RTimothyEdwards/magic) · [KLayout](https://www.klayout.de/) · [Netgen](https://github.com/RTimothyEdwards/netgen) · [OpenRAM](https://github.com/VLSIDA/OpenRAM)
- **芯片生命周期**　读懂上电、复位和可信启动的先后关系。[OpenTitan 电源管理](https://opentitan.org/book/hw/top_earlgrey/ip_autogen/pwrmgr/doc/theory_of_operation.html) · [安全启动设计](https://opentitan.org/book/doc/security/specs/secure_boot/)

**项目内对应课程**　[数字设计与时序](docs/DIGITAL_DESIGN_TIMING.md) · [算术电路](docs/DIGITAL_DESIGN_TIMING.md#dd01dd02dd07-深化计算机算术与算术电路结构) · [系统化验证](docs/SYSTEMATIC_VERIFICATION.md) · [硬件数据完整性](docs/ARCHITECTURE.md#领域-04-与-17-深化硬件数据完整性与故障处置)

</details>

<details>
<summary><strong>模型研发与 AI</strong>　教材配套代码、训练、评测、经典 AI 与 Agent</summary>

- **Understanding Deep Learning**　从一章的推导回到对应 notebook，再检查实验假设。[MIT Press 书目](https://mitpress.mit.edu/9780262048644/understanding-deep-learning/) · [官方目录 PDF](https://mitp-content-server.mit.edu/books/content/sectbyfn/books_pres_0/15055/prince_toc_.pdf) · [配套 notebooks](https://github.com/udlbook/udlbook) · [资源许可](https://github.com/udlbook/udlbook/blob/main/LICENSE)
- **从零实现 LLM**　按模型定义、预训练、指令微调的顺序对照代码。[作者书页](https://sebastianraschka.com/llms-from-scratch/) · [配套仓库](https://github.com/rasbt/LLMs-from-scratch) · [第 4 章 GPT 实现](https://github.com/rasbt/LLMs-from-scratch/blob/main/ch04/01_main-chapter-code/gpt.py) · [第 5 章训练](https://github.com/rasbt/LLMs-from-scratch/blob/main/ch05/README.md) · [第 7 章微调](https://github.com/rasbt/LLMs-from-scratch/blob/main/ch07/README.md) · [代码许可与书稿范围](https://github.com/rasbt/LLMs-from-scratch/blob/main/LICENSE.txt)
- **MiniMind 的数据与训练**　沿固定快照从词表读到模型权重。[数据说明](https://github.com/jingyaogong/minimind/blob/233d00fa068ec2b8c0d4f07b703934d6391a5a73/dataset/dataset.md) · [分词器训练](https://github.com/jingyaogong/minimind/blob/233d00fa068ec2b8c0d4f07b703934d6391a5a73/trainer/train_tokenizer.py) · [分词器配置](https://github.com/jingyaogong/minimind/blob/233d00fa068ec2b8c0d4f07b703934d6391a5a73/model/tokenizer_config.json) · [数据管线](https://github.com/jingyaogong/minimind/blob/233d00fa068ec2b8c0d4f07b703934d6391a5a73/dataset/lm_dataset.py) · [模型](https://github.com/jingyaogong/minimind/blob/233d00fa068ec2b8c0d4f07b703934d6391a5a73/model/model_minimind.py) · [预训练](https://github.com/jingyaogong/minimind/blob/233d00fa068ec2b8c0d4f07b703934d6391a5a73/trainer/train_pretrain.py) · [指令微调](https://github.com/jingyaogong/minimind/blob/233d00fa068ec2b8c0d4f07b703934d6391a5a73/trainer/train_full_sft.py) · [训练工具](https://github.com/jingyaogong/minimind/blob/233d00fa068ec2b8c0d4f07b703934d6391a5a73/trainer/trainer_utils.py)
- **MiniMind 的推理与工具调用**　追踪一次生成如何进入服务、训练循环与工具评测。[模型转换](https://github.com/jingyaogong/minimind/blob/233d00fa068ec2b8c0d4f07b703934d6391a5a73/scripts/convert_model.py) · [推理服务](https://github.com/jingyaogong/minimind/blob/233d00fa068ec2b8c0d4f07b703934d6391a5a73/scripts/serve_openai_api.py) · [轨迹采样](https://github.com/jingyaogong/minimind/blob/233d00fa068ec2b8c0d4f07b703934d6391a5a73/trainer/rollout_engine.py) · [Agent 训练](https://github.com/jingyaogong/minimind/blob/233d00fa068ec2b8c0d4f07b703934d6391a5a73/trainer/train_agent.py) · [工具调用评测](https://github.com/jingyaogong/minimind/blob/233d00fa068ec2b8c0d4f07b703934d6391a5a73/scripts/eval_toolcall.py) · [固定版本说明](https://github.com/jingyaogong/minimind/blob/233d00fa068ec2b8c0d4f07b703934d6391a5a73/README.md) · [上游依赖](https://github.com/jingyaogong/minimind/blob/233d00fa068ec2b8c0d4f07b703934d6391a5a73/requirements.txt) · [上游许可](https://github.com/jingyaogong/minimind/blob/233d00fa068ec2b8c0d4f07b703934d6391a5a73/LICENSE) · [快照与各文件 SHA-256](models/minimind/source-lock.json)
- **训练实现与精度**　从自动求导，读到混合精度的数值取舍和多设备通信。[PyTorch](https://github.com/pytorch/pytorch) · [llm.c](https://github.com/karpathy/llm.c) · [Mixed Precision Training 原论文](https://arxiv.org/abs/1710.03740) · [PyTorch 分布式教程](https://docs.pytorch.org/tutorials/distributed.html)
- **经典 AI 与学习评估**　为神经网络选择简单基线，检查分类概率、聚类和规划结果。[Berkeley CS188 教材](https://inst.eecs.berkeley.edu/~cs188/textbook/) · [Artificial Intelligence: A Modern Approach](https://aima.cs.berkeley.edu/) · [scikit-learn 监督学习](https://scikit-learn.org/stable/supervised_learning.html)、[聚类](https://scikit-learn.org/stable/modules/clustering.html)与[概率校准](https://scikit-learn.org/stable/modules/calibration.html)
- **多模态、因果与控制**　从图文配对进入表示学习，从状态估计进入控制。因果课程解释怎样区分观察与干预。[CLIP 原论文](https://proceedings.mlr.press/v139/radford21a.html) · [Brady Neal 因果推断课程](https://www.bradyneal.com/causal-inference-course) · [MIT Underactuated Robotics](https://underactuated.mit.edu/) · [MIT 6.003 信号与系统](https://ocw.mit.edu/courses/6-003-signals-and-systems-fall-2011/)
- **检索与 Agent**　分别评价检索排序、模型选取的动作和任务结果。[Stanford 信息检索教材 · 排序评价](https://nlp.stanford.edu/IR-book/html/htmledition/evaluation-of-ranked-retrieval-results-1.html) · [ReAct 原论文](https://arxiv.org/abs/2210.03629) · [本项目 Agent 课程](agents/README.md)

</details>

<details>
<summary><strong>推理部署与系统软件</strong>　裸机固件、QEMU、编译器、性能与操作系统</summary>

- **跑通实验 03**　用裸机工具链编出 RV32IM 固件，观察 QEMU 上的内存映射设备和 RTL 上的同一条命令。[RISC-V GNU 工具链](https://github.com/riscv-collab/riscv-gnu-toolchain) · [Newlib](https://sourceware.org/newlib/) · [QEMU RISC-V 系统模型](https://www.qemu.org/docs/master/system/target-riscv.html)及[virt 平台](https://www.qemu.org/docs/master/system/riscv/virt.html) · [QEMU 发布目录](https://download.qemu.org/)与[9.2.4 源码包](https://download.qemu.org/qemu-9.2.4.tar.xz) · [项目设备 ABI](specs/npu-v0.md)
- **AI 编译与性能**　从表示算子和数值精度，走到缓冲区、向量化与测量范围。[MLIR Toy 教程](https://mlir.llvm.org/docs/Tutorials/Toy/) · [量化](https://mlir.llvm.org/docs/Quantization/) · [Bufferization](https://mlir.llvm.org/docs/Bufferization/) · [LLVM 向量化](https://llvm.org/docs/Vectorizers.html) · [MIT 6.172 性能工程](https://ocw.mit.edu/courses/6-172-performance-engineering-of-software-systems-fall-2018/) · [MLPerf Inference 测量规则](https://github.com/mlcommons/inference_policies/blob/master/inference_rules.adoc)
- **系统、算法与正确性**　按需回查数据表示、内存错误、实时调度和持久化。[CS:APP 出版社书目](https://www.pearson.com/en-us/pearsonplus/p/9780138105396)、[前言](https://csapp.cs.cmu.edu/3e/pieces/preface3e.pdf)、[学生资源](https://csapp.cs.cmu.edu/3e/students.html)与[官方 Labs](https://csapp.cs.cmu.edu/3e/labs.html) · [MIT 6.006 课程安排](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/pages/calendar/) · [MIT 6.045J 可计算性与复杂性](https://ocw.mit.edu/courses/6-045j-automata-computability-and-complexity-spring-2011/) · [CMU 实时系统分析讲义](https://www.cs.cmu.edu/~aldrich/courses/654-sp07/slides/23-realtime.pdf) · [AddressSanitizer](https://clang.llvm.org/docs/AddressSanitizer.html) · [UndefinedBehaviorSanitizer](https://clang.llvm.org/docs/UndefinedBehaviorSanitizer.html) · [SQLite 原子提交](https://www.sqlite.org/atomiccommit.html)与[隔离](https://www.sqlite.org/isolation.html)
- **构建 Linux**　先检查宿主和目标架构，再追踪各阶段工具链。[LFS 项目](https://www.linuxfromscratch.org/lfs/) · [宿主要求](https://www.linuxfromscratch.org/lfs/view/13.1-systemd/chapter02/hostreqs.html) · [架构说明](https://www.linuxfromscratch.org/lfs/view/13.1-systemd/prologue/architecture.html) · [工具链说明](https://www.linuxfromscratch.org/lfs/view/13.1-systemd/partintro/toolchaintechnotes.html) · [本版勘误](https://www.linuxfromscratch.org/lfs/view/13.1-systemd/prologue/errata.html) · [Beyond Linux From Scratch](https://www.linuxfromscratch.org/blfs/) · [法律声明](https://www.linuxfromscratch.org/lfs/view/stable-systemd/legalnotice.html)、[文字许可](https://www.linuxfromscratch.org/lfs/view/stable-systemd/appendices/creat-comm.html)与[指令许可](https://www.linuxfromscratch.org/lfs/view/stable-systemd/appendices/mit.html)

**项目内对应课程**　[AI 编译](docs/AI_COMPILATION.md) · [工程专项](docs/ENGINEERING_BRIDGES.md) · [仿真建模与可信度](docs/SIMULATION_CREDIBILITY.md) · [资源预算与共同交付](docs/ROADMAP.md#四项共同交付的阶段安排)

</details>

<details>
<summary><strong>存储、网络与互连</strong>　缓存与片上网络、PCIe、CXL 及协议仿真</summary>

- **体系结构与存储建模**　追踪一次请求经过事件队列、缓存一致性协议和片上网络的过程。[gem5 事件教程](https://www.gem5.org/documentation/learning_gem5/part2/events/) · [存储系统教程](https://www.gem5.org/assets/files/ASPLOS2017_gem5_tutorial.pdf) · [MSI 一致性协议](https://www.gem5.org/documentation/learning_gem5/part3/cache-intro/) · [Garnet 片上网络](https://www.gem5.org/documentation/general_docs/ruby/garnet-2/)
- **网络与分布式通信**　从虚拟网卡、TCP 和 HTTP 进入多节点推理服务，再看 RDMA 的软件接口。[QEMU 网络设备](https://www.qemu.org/docs/master/system/devices/net.html) · [RFC 9293 · TCP](https://www.rfc-editor.org/rfc/rfc9293.html) · [RFC 9110 · HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html) · [rdma-core](https://github.com/linux-rdma/rdma-core) · [cocotbext-eth](https://github.com/alexforencich/cocotbext-eth)
- **PCIe、DMA 与中断**　从寄存器窗口走到设备驱动、总线事务和内存所有权。[QEMU EDU 设备](https://www.qemu.org/docs/master/specs/edu.html) · [Linux PCI 驱动](https://docs.kernel.org/PCI/pci.html) · [DMA 指南](https://docs.kernel.org/core-api/dma-api-howto.html) · [MSI 中断指南](https://docs.kernel.org/PCI/msi-howto.html) · [cocotbext-pcie](https://github.com/alexforencich/cocotbext-pcie)
- **CXL 与异构内存**　对照模拟器里的 Type 3 内存设备与内核中的 CXL 对象。[QEMU CXL 模型](https://www.qemu.org/docs/master/system/devices/cxl.html) · [Linux CXL 文档](https://docs.kernel.org/driver-api/cxl/index.html)

**项目内对应课程**　[网络](docs/NETWORKING_FOUNDATIONS.md) · [I/O 与 PCIe](docs/PCIE_IO_FOUNDATIONS.md) · [CXL 与异构内存](docs/CXL_MEMORY_FOUNDATIONS.md)

</details>

## 目录与许可

| 在仓库里找什么 | 入口 |
| --- | --- |
| 课程、实验与证据 | [GitHub 仓库](https://github.com/friendmine/AIMakeAll) · [规划文档](docs/) · [实验手册](labs/) · [验证记录](docs/VALIDATION.md) · [早期 CI 运行记录](https://github.com/friendmine/AIMakeAll/actions/runs/44074780583) |
| 电路、模型与运行时 | [数字 RTL](hardware/rtl/) · [模型实现](models/) · [仿真设备](simulator/) · [运行时与驱动](runtime/) · [Agent](agents/) |
| 规范、参考与工具 | [接口规范](specs/) · [数学参考](reference/) · [回归测试](tests/) · [EDA 环境盘点](tools/eda/) |

本仓库原创教材和一般代码采用 MIT 许可。PicoRV32 核保留 ISC 许可，QEMU 教学设备（含实验 21 的 PCIe 端点）、头文件与集成补丁采用 GPL-2.0-or-later。实验 10 的 CPython 帮助语料保留随附的 [Python 许可](labs/10-language-model/PYTHON-LICENSE.txt)。外部教材、课件、代码、数据和权重分别遵循各自的许可。[MIT](LICENSE) · [PicoRV32 许可](hardware/ip/picorv32/COPYING) · [QEMU 设备许可](simulator/qemu-v0/COPYING) · [来源与引入规则](docs/OPEN_SOURCE.md) · [贡献约定](CONTRIBUTING.md)
