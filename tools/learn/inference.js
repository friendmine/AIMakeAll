// A readable, offline interpreter for the frozen Lab 17 two-block ByteLM.
// The package contains packed INT8 projections and little-endian FP32 parameters.
function byteModel(asset, text, steps) {
    const plan = asset.plan;
    const bytes = Uint8Array.from(atob(asset.payload), c => c.charCodeAt(0));
    const view = new DataView(bytes.buffer);
    const prompt = Array.from(new TextEncoder().encode(text));
    if (!prompt.length || !Number.isInteger(steps) || steps < 1 || steps > 8 ||
        prompt.length + steps - 1 > plan.context) {
        throw new RangeError("请给出非空提示，提示的 UTF-8 字节数加生成步数减一须不超过 96。");
    }
    const f = Math.fround;
    const dim = plan.dim;
    const headSize = dim / plan.heads;
    const cache = Array.from({length:plan.blocks}, () => []);
    const getFloat = (base, i) => view.getFloat32(base + 4*i, true);
    const vector = (size, fn) => Array.from({length:size}, (_,i) => fn(i));
    const add = (a,b) => a.map((v,i) => f(v+b[i]));
    function norm(x, name) {
        const sum = x.reduce((a,b) => f(a+b), 0);
        const centered = x.map(v => f(v - f(sum/dim)));
        const variance = centered.reduce((a,v) => f(a+f(v*v)), 0) / dim;
        const inverse = f(1/f(Math.sqrt(f(variance + f(1e-5)))));
        return centered.map((v,i) => f(f(f(v*inverse) *
            getFloat(plan.floats[name+".weight"],i)) + getFloat(plan.floats[name+".bias"],i)));
    }
    function nearestEven(v) {
        const floor = Math.floor(v);
        if (v-floor === 0.5) return floor % 2 ? floor+1 : floor;
        return Math.round(v);
    }
    function gelu(v) {
        // erf(z) via its positive-term expansion for z >= 0. Tails round to ±1.
        const z = f(v*f(Math.SQRT1_2));
        if (Math.abs(z) > 4.5) return v < 0 ? -0 : v;
        let term = 1, series = 1;
        for (let n=1; n<=96; n++) {
            term *= 2*z*z/(2*n+1);
            series += term;
            if (term < series*1e-15) break;
        }
        const erf = f(2*z/Math.sqrt(Math.PI)*Math.exp(-z*z)*series);
        return f(f(0.5*v)*f(1+erf));
    }

    let hash, commands;
    function linear(x, index, trace) {
        const op = plan.ops[index];
        const sx = f(Math.max(f(1e-9),...x.map(Math.abs))/127);
        const q = x.map(v => nearestEven(f(v/sx)));
        const integers = [];
        const logits = vector(op.n, j => {
            const base = op.w + Math.floor(j/4)*4*op.k + j%4;
            let acc = 0;
            for (let k=0; k<op.k; k++) acc += q[k]*view.getInt8(base + 4*k);
            hash = Math.imul(hash ^ acc, 16777619) >>> 0;
            integers.push(acc);
            return f(f(f(acc*sx)*getFloat(op.scale,j)) + getFloat(op.bias,j));
        });
        const tiles = Math.ceil(op.n/4)*Math.ceil(op.k/op.max_k);
        commands += tiles;
        if (trace) {
            const top = logits.indexOf(Math.max(...logits));
            const base = op.w + Math.floor(top/4)*4*op.k + top%4;
            trace.push({name:op.name, k:op.k, n:op.n, tiles, top, sx, base,
                sw:getFloat(op.scale,top), bias:getFloat(op.bias,top), integer:integers[top],
                score:logits[top], q, weights:vector(op.k,k=>view.getInt8(base+4*k))});
        }
        return logits;
    }
    function attend(qkv, layer, heads) {
        cache[layer].push(qkv.slice(dim));
        const history = cache[layer];
        const merged = [];
        for (let h=0; h<plan.heads; h++) {
            const start = h*headSize;
            const scores = history.map(kv => {
                let dot = 0;
                for (let d=start; d<start+headSize; d++) dot = f(dot + f(qkv[d]*kv[d]));
                return f(dot * f(1/f(Math.sqrt(headSize))));
            });
            const max = Math.max(...scores);
            const exp = scores.map(s => f(Math.exp(f(s-max))));
            const total = exp.reduce((a,b) => f(a+b), 0);
            const probs = exp.map(p => f(p/total));
            if (heads) heads.push(probs);
            for (let d=start; d<start+headSize; d++) {
                let value = 0;
                for (let t=0; t<history.length; t++) {
                    value = f(value + f(probs[t]*history[t][dim+d]));
                }
                merged.push(value);
            }
        }
        return merged;
    }
    function forward(token, pos, trace, heads) {
        let x = vector(dim, i => f(getFloat(plan.floats["tokens.weight"],token*dim+i)
            + getFloat(plan.floats["positions.weight"],pos*dim+i)));
        for (let l=0; l<plan.blocks; l++) {
            const prefix = "blocks."+l;
            const qkv = linear(norm(x,prefix+".norm1"),4*l,trace);
            x = add(x,linear(attend(qkv,l,heads),4*l+1,trace));
            const hidden = linear(norm(x,prefix+".norm2"),4*l+2,trace);
            x = add(x,linear(hidden.map(gelu),4*l+3,trace));
        }
        if (trace) return linear(norm(x,"norm"),4*plan.blocks,trace);
    }
    const results = [];
    const history = [];
    for (let s=0; s<steps; s++) {
        hash = 2166136261;
        commands = 0;
        const rows = s ? [results[s-1].token] : prompt;
        const trace = [], heads = [];
        let logits;
        for (let i=0; i<rows.length; i++) {
            const last = i === rows.length-1;
            logits = forward(rows[i],history.length,last ? trace : null,last ? heads : null);
            history.push(rows[i]);
        }
        results.push({token:logits.indexOf(Math.max(...logits)), history:[...history],
            logits, hash, commands, trace, heads});
    }
    return results;
}

function checkByteModel(asset) {
    const steps = byteModel(asset,"Th",3);
    let error = 0;
    for (const [i,step] of steps.entries()) {
        if (step.token !== asset.gold.tokens[i] || step.hash !== asset.gold.integer_hashes[i]
            || step.commands !== asset.gold.commands[i]) throw Error("第 "+(i+1)+" 步的字节、整数摘要或命令预测不符");
        step.logits.forEach((score,j) => {
            error = Math.max(error,Math.abs(score-asset.logits[i*256+j]));
        });
    }
    if (!(error <= 1e-4)) throw Error("冻结输出的最大误差超过 0.0001");
    return error;
}

if (typeof module !== "undefined") module.exports = {byteModel, checkByteModel};
