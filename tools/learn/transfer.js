// Reproducible variations. A completed paper keeps its input, answers and key.
// These are open practice questions, separate from independent assessment.
function makePaper(seed, course) {
    let state = seed >>> 0;
    function draw(lo, hi) {
        state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
        return lo + Math.floor((hi-lo+1) * state / 4294967296);
    }
    const items = [];
    function item(id, text, correct, reason) {
        items.push({id, text, key:String(correct), reason});
    }
    const x = [draw(-9,-1),draw(1,9),draw(-9,9),draw(1,9)];
    const w = [draw(-9,9),draw(-9,-1),draw(1,9),draw(-9,9)];
    const products = x.map((v,i) => v*w[i]);
    item("L00", `两个有符号向量 [${x}] 和 [${w}] 的整数点积是多少？`,
        products.reduce((a,b) => a+b), "四个乘积依次为 "+ products.join("、")+"，按位相乘后求和。");
    const m = draw(3,21), n = draw(3,8)*4;
    const commands = Math.ceil(m/4)*n/4;
    item("L02", `实验 02 的分库阵列计算 ${m} 行、${n} 列的输出，K 为 16。每个 4×4 块固定花 50 拍，再逐个写有效结果，每个一拍。无停顿共需多少拍？`,
        50*commands+m*n, `行块向上取整，一共 ${commands} 块。计入 ${m*n} 个有效输出。`);
    const feature = draw(2,9), rate = draw(1,4);
    item("D09", `两类输出头，两个初始权重均为零。输入标量 ${feature}，学习率 ${rate}/8。用交叉熵做一步梯度下降，真类的新权重是多少？填小数。`,
        feature*rate/16, `真类概率为 1/2，梯度为 −${feature}/2。从零减去梯度乘学习率。`);
    const prompt = draw(2,24), steps = draw(2,8);
    item("D11", `实验 17 收到 ${prompt} 字节提示，连续生成 ${steps} 字节。每个位置有效 KV 为 512 B，刚选出最后一个字节时，已有多少 B？`,
        512*(prompt+steps-1), `提示全部入缓存，生成内容只有前 ${steps-1} 个字节已经送回。`);
    const channel = draw(0,255), k = draw(0,31);
    const offset = course.model.plan.ops.at(-1).w;
    item("L15", `词表头从包内偏移 ${offset} 开始，四列交错，每通道 32 个 INT8 权重。通道 ${channel} 的 k=${k} 在哪个字节偏移？均从 0 数起。`,
        offset+Math.floor(channel/4)*128+4*k+channel%4,
        `先跨过 ${Math.floor(channel/4)} 组，每组 128 B。再走 ${k} 行，每行 4 B，最后加通路 ${channel%4}。`);
    const trace = course.profile[draw(0,course.profile.length-1)].steps[0];
    const parts = [["gelu","GELU"],["attention_kv","注意力与 KV"],["linear_cpu","CPU 投影"],["device_busy","设备忙"]];
    const [part, label] = parts[draw(0,parts.length-1)];
    const before = trace.exclusive_cycles[part], factor = draw(2,9);
    const after = Math.ceil(before/factor);
    item("L24", `一次首步用了 ${trace.cycles} 拍，其中${label}独占 ${before} 拍。若仅该段提速 ${factor} 倍，该段向上取整，预测首步共多少拍？`,
        trace.cycles-before+after, `其余阶段不动。以 ${after} 拍替换原来的 ${before} 拍。该值是预测。`);
    const blocks = draw(3,15), rateMB = 2**draw(0,4), fixed = draw(1,5);
    item("D13", `一次请求在空闲链路上串行发送 ${blocks*1024} B，速率 ${rateMB} B/μs。另有 ${fixed} ms 固定开销。总共多少 μs？`,
        blocks*1024/rateMB + fixed*1000, "字节数除以每微秒字节数，再加固定开销。1 ms 等于 1000 μs。");
    const channels = draw(1,6), hz = draw(2,10)*1000, duration = draw(1,12)*10;
    item("SIG", `${channels} 路传感器每路每秒采样 ${hz} 次，每个样本用 16 位存储。${duration} ms 的原始数据不含帧头，要占多少 B？`,
        channels*hz*duration/500, `每路 ${hz*duration/1000} 次，每次两字节，最后乘通道数。`);
    const budget = draw(729,750)*100, ppl = draw(78,84)/10;
    const candidates = course.candidates;
    const desc = candidates.map((c,i) =>
        `${i+1} 号为 ${c.payload_bytes} B、${c.validation_ppl.toFixed(4)}、${c.total} 拍`).join("。");
    const winner = candidates.map((c,i) => ({...c,index:i+1}))
        .filter(c => c.payload_bytes <= budget && c.validation_ppl <= ppl)
        .sort((a,b) => a.total-b.total)[0];
    item("DESIGN", `要求模型载荷 ≤ ${budget} B，验证 PPL ≤ ${ppl}。各候选依次给出载荷、验证 PPL 和请求周期。${desc}。最快可行方案编号是多少？无解填 0。`,
        winner?.index || 0, winner ? `先过滤两个上限。胜者为宽度 ${winner.width}，耗时 ${winner.total} 拍。` :
            "没有方案能同时达到两个门槛。逐项写明预算或质量差多少。");
    return items;
}

if (typeof module !== "undefined") module.exports = {makePaper};
