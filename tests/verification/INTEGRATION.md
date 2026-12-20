# 候选 1dcd0c40 独立复验

2026-12-20，macOS arm64，临时 Git 副本串行自测。四项基线失败均转绿，未改原验收脚本。此次没有执行布线、真实 34 → 36 新交付与重放、远程 CI、真人评审、七天复测或第二台机器复现。

## 被测版本

从 `138d7dc` 依次组合验收 `4b52a4a`、教学 `3d0afc7`、模型 `01b65cb → f15b147`、物理 `5e18325`、工程 `3553590 → 75fb8df`。首轮工程只有 3553590，直接执行原版 `python3 tests/verification/verify.py --records --rtl` 通过。补齐 75fb8df 后通过正式 Make 入口再次执行原版严格检查。

临时副本 `git rev-parse HEAD^{tree}` 和候选 `git rev-parse 1dcd0c40a49bbe77e2c851e8c33de15912640116^{tree}` 均为 **9596a7f123d0ff1366901aa2d43cd9ebaa9596ea**。跟踪文件无差异。此报告在验证分支另交，未计入被测树。

## 正式入口

在候选的独立干净检出执行。Python 3.14.2 默认环境缺 torch，`studio-preflight` 和 `studio-check-model` 报 ModuleNotFoundError。换本机已有 3.11.7、NumPy 2.4.2、PyTorch 2.14.1 后以下全部通过。Node 25.4.0、Chrome、Verilator 5.044、RV32 GCC 15.1.0。

```sh
export PYTHON="$HOME/.pyenv/versions/3.11.7/bin/python3"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
make -j1 test
make -j1 studio-check
make -j1 doctor-lab27
make -j1 studio-preflight
make -j1 studio-check-model
make -j1 studio-check-strict
```

- 基础 70/70，快测分组 5、6、6 项及软件对照、轻量验收通过。doctor 实编 8484 B 固件并验证 RTL。模型快测实跑实验 29。页面 85 节、287 索引，768 项分数最大误差 0.0000019073486328125。
- Chrome 直接导入和备份恢复各计 1 份。公开 Chip/8427/17 拒绝作新题。相同题面缺工具失败 → 成功 → 再失败，首败与成功报告均保留，未造出新通过。
- Th/32、Th/13、We 加空格/13、羽加空格/19 的 NPU 整请求分别为 15070329、15487017、19359269、23006731 拍，与基线一致。源码错配、公开参数、无原始记录的归档以及验收器 +1 拍负对照均拒绝。

## 评审与盲包的独立试验

在临时副本用默认 Python 3.14.2，按实验 27 公开契约编写机器夹具，非真人提交。以下代码只供复现本报告的发令顺序和首差，放到空白副本的 `labs/my_solutions.py`。勿覆盖个人文件。

```python
from itertools import product

def project(rows, weights, limit, issue):
    m,n,k=len(rows),len(weights),len(rows[0])
    result=[[0]*n for _ in rows]
    def pack(chunk,t):
        return int.from_bytes(bytes(v[t]&255 for v in chunk),'little')
    for count,(j,i,p) in enumerate(product(range(0,n,4),range(0,m,4),range(0,k,limit)),1):
        a,b=rows[i:i+4],weights[j:j+4]
        r,c,d=len(a),len(b),min(k-p,limit)
        words=[(pack(a,t),pack(b,t)) for t in range(p,p+d)]
        values=issue((i,j,p,r,c,d,i*k+p,j*k+p*c,4*(i*n+j)),words)
        for index,value in enumerate(values):
            result[i+index//c][j+index%c]+=value
    return result,count
```

先 `unset PYTHON`，执行 `make -j1 lab27`。以 `shasum -a 256 labs/my_solutions.py` 的摘要为 source_sha256，与 seed、limit、prompt 组成 UTF-8 JSON。先以 8427、17、Chip 执行 `python3 labs/27-scheduler/run.py --file labs/my_solutions.py --rehearsal question.json`。公开题和演练均标 practice，无独立成绩，未建立评审目录。

```sh
echo 'example = 1' > helper.py
echo 'machine fixture only, no human score' > predict.txt
id='--learner Probe --attempt r0'
make -j1 lab27-review REVIEW_ARGS="freeze $id --dep helper.py"
# 将 question.json 换为下表本轮的四字段题面
make -j1 lab27-review REVIEW_ARGS="reveal $id --question question.json"
make -j1 lab27-review REVIEW_ARGS="run $id --prediction predict.txt"
make -j1 lab27-blind BLIND_ARGS="$id --mode middle --secret 1836972146263"
make -j1 lab27-blind BLIND_ARGS="$id --replay"
```

| 轮次 | seed / limit / prompt | 模式 | 独立复算首差（从 0 编号） | CPU / NPU 拍 |
|---|---|---|---|---|
| r0 | 315907 / 21 / Glass | middle | 第 23 条 meta[7] 应 540，实 541 | 32091718 / 27507057 |
| r1 | 315908 / 23 / Zinc | tail | 第 50 条 accumulated[8] 应 10235，实 10236 | 26499683 / 22437806 |

r1 更换编号和模式，复用上面的测试 secret。两轮只标 machine_passed，independent_grade 为 null，evidence 标 review_evidence，练习历史摘要不变。同一轮再次 run 拒绝覆盖预测。以上题面与参数均已公开，只用于回归。

- **冻结**。冻结后分别向夹具、helper.py、临时副本的 Vgeneration_soc 末尾追加换行，逐项尝试 reveal 后恢复原字节。三次均拒绝且未写 question.json。揭题后改 helper.py，run 拒绝且未写 start.json，恢复后正常执行。r0 揭题前试羽加空格，r1 揭题前试复用 r0，均拒绝。
- **泄露与回放**。两次终端输出均不含模式或私有种子。export 仅 observations.json，字段严格为 x、w、limit、trace，每条仅 seq、meta、partial、accumulated，所有值为整数或整数数组。逐条检查 64 条记录，以 jK+pc 复算权重地址，从 x、w 直接逐项相乘累加并按全局坐标累计，得到首差后才与私有 key.json 对照。回放前后整个尝试目录的文件列表与摘要一致。分别向导出包追加空格、将私有答案 seq 改为 -1、向 evidence/issues.jsonl 追加空格，各次回放均拒绝，每次恢复原字节后再测。
- **揭题后抢跑**。另用 practice 轮 316915 / 24 / Morn，在 reveal 与 run 间执行 `make -j1 lab27-transfer TRANSFER=new.json`，正式 run 拒绝且无 result.json。fail 轮 316916 / 25 / Fern 在 run 时设置 `RISCV_CC=missing-tool`，记录 failed、独立成绩空，盲包生成拒绝且无 export。

## 交付边界

`make -j1 lab36-fresh` 和 `make -j1 verify-delivery` 均拒绝缺参。先记 `start=$(date +%s)`，再 `cp labs/34-closure/verified-run.json copy.json`，分别追加 `ROUND_START="$start" REPORT34=copy.json`，两者均报 archived Lab 34 results。直接对旧归档执行 `python3 labs/34-closure/optimize.py --check copy.json` 也非零，显示 KeyError 缺 baseline_sha256，诊断可改进。入口模拟与离线负例不能证明真实布线和交付成功。

最终集成需保留同轮 31 的 report.json、kv2.pt、rv2/model.bin，使用真实起点和物理线的 optimized.json，先运行 optimize.py --check，再带相同 ROUND_START 与 REPORT34 串行执行 lab36-fresh 和 verify-delivery，核对真实报告、工具与重放结果。

## 候选 cee7c1d 首轮实测复验

**实验 34 未通过，实验 36 未交付。** 2026-12-20 在独立临时检出核验 `cee7c1d16fee5bf083afa02d41badfcbfdf8cb98`，树 `33ffb26459bd567bba76689ced15b56161d9ea0c`，Python 3.11.7。只读复制芯片工作区本轮 31/reference 整个目录和 34/reference/optimized.json，保留原时间戳，逐文件比较一致。未修改报告、启动布线或重跑 31。核验范围是实测报告和随附 31 产物，未从网表或寄生文件重新提取指标。

| 证据 | SHA-256 |
|---|---|
| 31/reference/report.json | `1b22d7bb11792be4e45b6e202e7a3fd190164d3799d6cbd3c76f85c64dcc66bf` |
| 34/reference/optimized.json | `efe316fb0b7456aeb2bb0279ae7f1d2cdab774649862a732872da65c3e5a5a94` |
| labs/34-closure/verified-run.json 基线 | `f48403445fffbf3e19b7567e898a82c7fdf7056056833f8f249b1b707f4557a1` |
| labs/34-closure/optimize.py | `bf1882f73299e7820dfeb3f631477ccff41564de41b280cb0c23e419afe6ddb5` |

31 报告为 passed，16 项输入摘要一致。34 报告为 incomplete，含两版实测数据。用本地文件独立计算 21 项 SHA-256，全部匹配，清单与候选要求的路径集合一致。另向 `check_sources` 传入独立构造的内存字典，逐项置零或省略摘要，42/42 均按对应路径拒绝，覆盖此前漏检的 optimize.py 和 projection_mmio.sv。实测报告未参与变更。两版配置按 JSON 原顺序重算摘要并对照基线，流式配方不变，折叠版仅将布线后电容和转换修复余量从 40% 提到 50%。

### 九角结果与失败项

按原始精度分别比较每版的 3 种寄生条件与 3 种工艺电压温度组合。两版建立、保持和电气角集合完整，全部时序余量为正。**流式版九个角的建立和保持均略降，最差值分别触发两项不得回退的门槛。** 以下数值四舍五入展示，判定使用未舍入值。

| 版本及指标 | 本轮最差角 | 基线最差 ns | 本轮最差 ns | 变化 ps | 判定 |
|---|---|---:|---:|---:|---|
| stream 建立 | max_ss_100C_1v60 | 12.681113407 | 12.681053011 | −0.060396 | 回退 |
| stream 保持 | max_ff_n40C_1v95 | 0.355995465 | 0.355730122 | −0.265343 | 回退 |
| fold 建立 | max_ss_100C_1v60 | 22.728360282 | 22.852186568 | +123.826286 | 非负 |
| fold 保持 | min_ff_n40C_1v95 | 0.385667953 | 0.311076007 | −74.591946 | 非负 |

折叠版保持最差角从 max_ff_n40C_1v95 移到 min_ff_n40C_1v95，仅要求非负。其慢角 max_ss_100C_1v60 电容/转换违规从 1/5 降至 0/0。两版各九角均无电气违规，各层拥塞溢出及详细布线错误均为零。50 ns 时钟、650 × 650 µm 晶粒、库、约束及 RTL 摘要与基线一致。其余对照未见失败。

| 版本 | 标准单元面积 µm²，基线 → 实测 | 线长 µm，基线 → 实测 | 0.01 / 0.1 / 0.25 翻转率下实测功耗 mW | 整请求拍数 |
|---|---|---|---|---:|
| stream | 167164 → 167164 | 543873 → 543854 | 1.34688430 / 1.38603349 / 1.45126344 | 13932161 |
| fold | 101074 → 100495 | 365322 → 365182 | 1.36532413 / 1.51383702 / 1.76021073 | 13936193 |

两版三档估算功耗均低于各自基线，按请求周期与 50 ns 重算能量一致。两版 RTL 请求与各自基线一致，输出 101/32/97、命令 272/168/168、分数摘要一致，stream 请求与当轮 31 的 heads/2/rtl 完全一致。

### 正式入口拒绝结果

在保留上述首轮证据的独立副本中分别执行以下命令。31 和 34 报告的修改时间分别为 1797735467 和 1797736455，均晚于轮次起点。

```sh
export PYTHON="$HOME/.pyenv/versions/3.11.7/bin/python3"
export ROUND_START=1797735411 REPORT34=build/studio/34/reference/optimized.json
make -j1 test
"$PYTHON" labs/34-closure/optimize.py --check "$REPORT34"
make -j1 lab36-fresh
make -j1 verify-delivery
```

基础测试 72/72 通过。`--check` 因 incomplete 返回 2，提示 `measurement did not pass`。两个 Make 入口均在检查 34 状态时以 `Lab 34 status` 返回 2，未输出 PASS，未生成 `build/studio/36/fresh`。两项时序回退来自独立逐角对照，命令行在状态检查处已停止。待物理线提供正式通过的同轮证据并核对相应起点与 31 产物后，再验 36 的实际构建、清单及独立重放。
