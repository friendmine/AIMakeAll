"""在个人副本中完成函数。运行 make grade，按首次差异回到对应课程。"""


def mac(acc, a, b):
    """D01 / L00。输入 INT32 和两个有符号 INT8，返回乘加后回绕的有符号 INT32。"""
    raise NotImplementedError


def fifo(queue, incoming, ready, reset):
    """D16 / L13。深度 4，给出沿后列表及本拍出队值，返回 (new_queue, value)。

    沿前非空且 ready 时先取队首，腾出的位置同拍可写。None 表示无输入或无输出。
    无直通，满且未取走时拒收。reset 为真时取消全部旧项并忽略本拍读写。
    """
    raise NotImplementedError


def attention(query, keys, values, position):
    """D10。单头当前行，只用第 0 到 position 行（含），下标从零开始。

    分数为 q·k / sqrt(len(query))，稳定 softmax 后对值向量加权求和，返回列表。
    键宽和值宽可以不同，所有输入均为非空有效形状。
    """
    raise NotImplementedError


def update(weights, x, label, rate):
    """D09 / L10。单样本多分类，无偏置。返回一次 SGD 后的新权重二维列表。

    W[类别,特征]，分数 W·x，softmax 交叉熵，label 为正确类别下标。
    梯度为 (概率 - 对应类别的独热标签) 乘 x。不得覆盖调用者的权重。
    """
    raise NotImplementedError


def quantize(row):
    """D08。返回 (整数列表, 尺度)。s=max(max(abs(x)),1e-9)/127。

    每项除以 s，最近偶数舍入，裁剪至 [-127,127]。输入为非空有限实数列表。
    """
    raise NotImplementedError


def project(rows, weights, limit, issue):
    """L12 / L27。X[M,K] 与 W[N,K] 为 INT8，返回 (M×N 整数列表, 命令数)。

    每块最多 4 行 4 列，每段至多 limit 项（1..32），仅尾块可不满。
    调用 issue((i,j,p,r,c,d,a,b,z), words) 获取 r*c 个行优先部分和。
    i,j,p 为行、列、归约起点，r,c,d 是有效长度。a,b,z 是三个字节偏移。
    words 是 d 对 (A字, B字)，每字四路补码，低位为第 0 路，空路补 0。
    逐项合并 issue 返回的所有部分和。详见 labs/27-scheduler/README.md。
    """
    raise NotImplementedError


def choose(candidates, budget, max_ppl):
    """L18。返回同时满足 payload_bytes 与 validation_ppl 上限的最快候选下标。

    完整周期字段为 total。相同周期取较早的候选，无解返回 None，不修改列表。
    """
    raise NotImplementedError
