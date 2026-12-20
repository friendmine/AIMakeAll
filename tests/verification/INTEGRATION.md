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
