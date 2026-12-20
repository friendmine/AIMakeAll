"use strict";
const course = JSON.parse(document.querySelector("#content").textContent);
const { chapters, stages, modules } = course;
const order = stages.flatMap(stage => stage.ids);
const domains = order.filter(id => chapters[id].kind === "基础");
const page = document.querySelector("#page");
const statusText = document.querySelector("#status");
const storageKey = "aimakeall.study.v1";
const week = 7 * 24 * 60 * 60 * 1000;
const questionIds = order.flatMap(id => [id + ".0", id + ".1"]);
const $ = selector => document.querySelector(selector);
const escapeText = value => String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;");
const number = value => value.toLocaleString("zh-CN", {maximumFractionDigits: 4});
const progress = (value, max) => `<progress value="${value}" max="${max}" aria-label="已答对 ${value} / ${max}"></progress>`;

// Only retain the fields used for comparison. Local files are self-reported.
function readPractice(p) {
    const digest = s => typeof s === "string" && /^[0-9a-f]{64}$/.test(s);
    const accuracy = n => Number.isInteger(n) && n >= 34 && n <= 36;
    if (!["aimakeall.practice.v1","aimakeall.practice.v2"].includes(p.format) || !digest(p.source_sha256) ||
        typeof p.same_as_solution !== "boolean" || !Number.isSafeInteger(p.seed) ||
        p.train !== 128 || p.test !== 36 || p.commands !== 9 || p.integers !== 144 ||
        !accuracy(p.float_correct) || !accuracy(p.int8_correct)) throw Error("训练报告格式或指标不符");
    const {format,source_sha256,same_as_solution,seed,train,test,commands,integers,float_correct,int8_correct} = p;
    const entry = {format,source_sha256,same_as_solution,seed,train,test,commands,integers,float_correct,int8_correct};
    if (p.rtl !== undefined) {
        const {cycles,handshake_wait_cycles,commands,cells,mac_edges} = p.rtl;
        if (!Number.isSafeInteger(cycles) || !Number.isSafeInteger(handshake_wait_cycles) ||
            handshake_wait_cycles <= 0 || cycles - handshake_wait_cycles !== 297 ||
            commands !== 9 || cells !== 144 || mac_edges !== 45) throw Error("阵列报告不符");
        entry.rtl = {cycles,handshake_wait_cycles,commands,cells,mac_edges};
    }
    if (p.mac_sha256 !== undefined) {
        if (!entry.rtl || !digest(p.mac_sha256) || typeof p.same_as_mac !== "boolean") {
            throw Error("乘加器记录不符");
        }
        entry.mac_sha256 = p.mac_sha256;
        entry.same_as_mac = p.same_as_mac;
    }
    return entry;
}

function uniquePractice(reports) {
    // readPractice normalizes field order and strips unrelated file metadata.
    return [...new Map(reports.map(p => [JSON.stringify(p), p])).values()];
}

function readRecord(raw) {
    const data = JSON.parse(raw);
    const obj = x => x && typeof x === "object" && !Array.isArray(x);
    if (data.version !== 1 || !obj(data.answers) || !obj(data.notes)) throw Error("版本或记录格式不符");
    const clean = {version: 1, answers: {}, notes: {}, papers: data.papers ?? []};
    clean.practice = uniquePractice((data.practice ?? []).map(readPractice));
    if (!Array.isArray(clean.papers) || clean.papers.some(p =>
        !Number.isSafeInteger(p.time) || p.time < 0 || p.time > 8640000000000000 ||
        !Number.isInteger(p.seed) || p.seed < 0 || p.seed > 0xffffffff ||
        !Array.isArray(p.items) || p.items.length !== stages.length ||
        p.items.some((q,i) => !stages[i].ids.includes(q.id) ||
            [q.key,q.text,q.reason,q.value].some(x => typeof x !== "string")))) {
        throw Error("换题记录格式不符");
    }
    for (const [key, entry] of Object.entries(data.answers)) {
        if (!questionIds.includes(key) || !Array.isArray(entry) || entry.some(item =>
            typeof item.value !== "string" || typeof item.hint !== "boolean" ||
            !Number.isSafeInteger(item.time) || item.time < 0 || item.time > 8640000000000000)) {
            throw Error("作答格式不符");
        }
        clean.answers[key] = entry;
    }
    for (const [key, note] of Object.entries(data.notes)) {
        if (!order.includes(key) || typeof note !== "string") throw Error("笔记格式不符");
        clean.notes[key] = note;
    }
    return clean;
}

let record = {version: 1, answers: {}, notes: {}, papers: [], practice: []};
let writable = true;
try {
    const saved = localStorage.getItem(storageKey);
    if (saved) record = readRecord(saved);
} catch {
    writable = false;
    statusText.textContent = "本次请导出保存";
}
function save() {
    try {
        if (!writable) throw Error();
        localStorage.setItem(storageKey, JSON.stringify(record));
        statusText.textContent = "已在本机保存";
    } catch {
        statusText.textContent = "本次请导出保存";
    }
}
function matches(value, expected) {
    const text = value.trim().normalize("NFKC").replaceAll("−", "-").toUpperCase();
    if (/^[ABC]$/.test(expected)) return text === expected;
    return /^[-+]?(?:\d+\.?\d*|\.\d+)$/.test(text) && Number(text) === Number(expected);
}
function attempts(key) { return record.answers[key] || []; }
function correct(key, item = attempts(key).at(-1)) {
    const [id, index] = key.split(".");
    return item && matches(item.value, chapters[id].checks[index][2]);
}
function count(id) {
    return [0, 1].filter(i => correct(id + "." + i)).length;
}
function relatedLink(id) {
    return `<a href="#${id}"><span class="id">${id}</span> ${escapeText(chapters[id].title)}</a>`;
}
function stageFor(id) { return stages.find(s => s.ids.includes(id)); }
function nextLesson() { return order.find(id => count(id) < 2); }
function due() {
    return questionIds.filter(k => correct(k) && Date.now() - attempts(k).at(-1).time >= week);
}
function lost() {
    return questionIds.filter(k => attempts(k).length && !correct(k));
}
function heading(label, title, description) {
    return `<div class="kicker">${label}</div><h1>${title}</h1><p class="sub">${description}</p>`;
}
function home() {
    const next = nextLesson();
    const done = questionIds.filter(k => correct(k)).length;
    const first = domains.find(id => !attempts(id + ".0").length);
    const retry = lost().length + due().length;
    page.innerHTML = `<section class="hero"><div>
        <div class="kicker">芯片设计　/　模型研发　/　推理部署</div>
        <h1>从一个乘积，<br>到一台能生成的机器。</h1>
        <p>用同一个模型追踪权重、指令和波形。先做预测，换一个条件验证，再用自己的证据解释设计选择。</p>
        <div class="row"><a class="button" href="#${first ? "check" : "record"}">${first ? "入学自测 · 18 题" : "查看自测记录"}</a>
        <a class="button plain" href="#${next || "record"}">${next ? "学习 " + next : "查看复习任务"} →</a></div></div>
        <aside><small>当前答对</small><div class="number">${done} / ${questionIds.length}</div>${progress(done, questionIds.length)}
        <p>${Object.keys(record.notes).length} 份个人笔记　·　${retry} 题待订正或复习</p>
        <small>${next ? "接下来　" + chapters[next].title : "进入独立毕业题，提交新输入的验证记录。"}</small></aside></section>
        <div class="section"><h2>先预测，再动手验证</h2><a href="#lab">打开推演台 →</a></div>
        <div class="grid">${panels.map(p => `<a href="#lab/${p.id}" class="card"><span class="kicker">${p.title}</span><strong>${p.ask}</strong></a>`).join("")}</div>
        <div class="section"><h2>九个学习阶段</h2><a href="#library">查找 ${Object.keys(modules).length} 条课程索引 →</a></div>
        ${stages.map(stage => `<details class="stage" ${stage.ids.includes(next) ? "open" : ""}>
            <summary><strong>${stage.title}</strong><small>${stage.task}</small>
            <span class="id">${stage.ids.filter(id => count(id) === 2).length} / ${stage.ids.length} 节</span></summary>
            <ul class="lesson-list">${stage.ids.map(id => `<li><a href="#${id}"><span class="id">${id}</span>${chapters[id].title}
                <small>${chapters[id].kind} · ${count(id)}/2</small></a></li>`).join("")}</ul></details>`).join("")}
        <p class="sub">阶段计数只统计两题都答对的课。实现、复现和独立答辩另交证据。浏览器本地记录可在“我的记录”里备份。</p>
        <section class="panel"><h2>从空函数写到真实阵列</h2>
        <p>在仓库根目录运行 make practice，完成 labs/my_solutions.py 中的七个函数，再运行 make grade。配有 Verilator 时，用 make grade-rtl 核对个人命令，再修复自己的乘加电路，运行 make grade-chip。</p>
        <p><a href="#L27">实验 27 · 让个人调度器接管九个投影 →</a></p>
        <p>运行 make studio-init 打开第二套系统的个人作业。<a href="#L28">折叠阵列</a> · <a href="#L29">手写反向传播</a> · <a href="#L32">双后端编译</a> · <a href="#L36">毕业设计</a> · <a href="../../docs/learn/STUDIO.md">环境与验收 ↗</a></p>
        <p><a class="button" href="#paper">换一组数据复测 · 9 题 →</a></p>
        <a href="../../docs/learn/BYTE.md">从 Th 到第一个字节的完整推导 ↗</a></section>`;
}

function question(key, mode) {
    const [id, index] = key.split(".");
    const [prompt, hint, answer, why] = chapters[id].checks[index];
    const history = attempts(key);
    const last = history.at(-1);
    const form = document.createElement("form");
    form.className = "question";
    form.innerHTML = `<p>${prompt}</p><div class="row">
        <input required aria-label="${prompt}" autocomplete="off" maxlength="48" placeholder="${/^[ABC]$/.test(answer) ? "填入字母" : "只填数值"}">
        <button>核对</button><button type="button" class="plain hint">看提示</button>
        ${mode === "check" ? '<button type="button" class="plain skip">暂时跳过</button>' : ""}
        </div><div class="message" aria-live="polite"></div>`;
    const input = form.querySelector("input");
    const message = form.querySelector(".message");
    let helped = false;
    function show(item) {
        const ok = correct(key, item);
        message.innerHTML = `<div class="feedback ${ok ? "correct" : ""}">${ok ? "答对了。" + why :
            (item.value ? "再试一次。" : "已跳过。") + hint}</div>`;
        if (!ok) {
            message.innerHTML += `<details><summary>展开答案与推导</summary>${answer}　${why}</details>`;
        }
    }
    if (last && mode === "lesson") {
        input.value = last.value;
        show(last);
    }
    form.querySelector(".hint").onclick = () => {
        helped = true;
        message.textContent = hint;
        input.focus();
    };
    function submit(value) {
        const item = {value, hint: helped, time: Date.now()};
        (record.answers[key] ||= []).push(item);
        save();
        show(item);
        if (mode !== "lesson") {
            for (const el of form.querySelectorAll("button,input")) el.disabled = true;
            const next = document.createElement("button");
            next.type = "button";
            next.textContent = mode === "check" ? "继续自测 →" : "返回记录 →";
            next.onclick = () => mode === "check" ? diagnostic() : location.hash = "record";
            message.append(next);
            next.focus();
        }
    }
    form.onsubmit = event => {
        event.preventDefault();
        if (input.value.trim()) submit(input.value.trim());
    };
    if (mode === "check") form.querySelector(".skip").onclick = () => submit("");
    return form;
}

function diagnostic() {
    const remaining = domains.filter(id => !attempts(id + ".0").length);
    if (!remaining.length) {
        location.hash = "record";
        return;
    }
    const id = remaining[0];
    page.innerHTML = `${heading("基础自测　" + (19 - remaining.length) + " / 18", chapters[id].title,
        "每个领域取第一题，保留首次回答。已经在课程中做过的题会沿用原记录。")}
        <section class="panel" id="diagnostic">${progress(18 - remaining.length, 18)}</section>
        <div class="row"><a href="#${id}">先读这一课</a><a href="#record">查看当前结果</a></div>`;
    $("#diagnostic").append(question(id + ".0", "check"));
    $("#diagnostic input").focus();
}

function lesson(id) {
    const c = chapters[id];
    const pos = order.indexOf(id);
    const panel = panels.find(p => p.lessons.includes(id));
    page.innerHTML = `<div class="breadcrumb"><a href="#home">课程路线</a>　/　${stageFor(id).title}</div>
        <div class="split"><div>
        <article class="panel reading"><div class="kicker">${c.kind}　${id}</div><h1>${c.title}</h1>
        ${c.text.map(p => `<p>${p}</p>`).join("")}
        ${panel ? `<a class="button plain" href="#lab/${panel.id}">动手推演 · ${panel.ask} →</a>` : ""}</article>
        <section class="panel" id="questions"><h2>自己算一遍</h2></section>
        <section class="panel"><h2>换个条件再做</h2><p>${c.task}</p>
        <label>我的预测、实测、首处分歧与证据路径
        <textarea rows="5" maxlength="12000" placeholder="先写预测和单位，实测后补上差异、原因与验收依据。"></textarea></label>
        <small>自动保存在本机。笔记供复盘，独立考核由评审人验收。</small></section>
        <div class="row">${pos ? `<a href="#${order[pos-1]}">← 上一课</a>` : ""}
        <a class="button right" href="#${order[pos+1] || "record"}">${order[pos+1] ? "下一课 · " + order[pos+1] : "查看记录"} →</a></div>
        </div><aside>
        ${c.command ? `<section class="panel links"><h3>在仓库根目录运行</h3><code>${c.command}</code>
          ${c.sources.map(([label,path]) => `<a href="../../${path}" target="_blank">${label} ↗</a>`).join("")}
          <small>依赖和计时范围见手册。自测与本机运行分别记录。</small></section>` : ""}
        <section class="panel links"><h3>${c.kind === "基础" ? "关联专题与实验" : "回到基础"}</h3>
        ${c.related.map(relatedLink).join("")}</section>
        <section class="panel"><h3>对应课程索引</h3>${(c.families || ["AI"]).map(f =>
            `<a class="pill" href="#library/${f}">${f} ↗</a>`).join("")}
        <p class="sub">${stageFor(id).task}</p></section></aside></div>`;
    c.checks.forEach((q,i) => $("#questions").append(question(id + "." + i, "lesson")));
    const notes = $("textarea");
    notes.value = record.notes[id] || "";
    notes.oninput = () => {
        if (notes.value.trim()) record.notes[id] = notes.value;
        else delete record.notes[id];
        save();
    };
}

function library(family) {
    const families = [...new Set(Object.values(modules).map(m => m.family))].sort();
    page.innerHTML = heading("知识索引", "从一个问题找到课程", "索引取自项目原有教学大纲，涵盖基础教材、深化实验与规划节点。具体实现和试读状态见课程状态表。") +
        `<div class="panel"><div class="row"><input id="search" type="search" aria-label="搜索" placeholder="搜索例子　KV、量化、FIFO、OSTEP、LLMFS">
        <select id="family" aria-label="课程系列"><option value="">全部系列</option>
        ${families.map(f => `<option ${f === family ? "selected" : ""}>${f}</option>`).join("")}</select></div>
        <div id="found" aria-live="polite"></div></div>`;
    function filter() {
        const query = $("#search").value.trim().toLowerCase();
        const group = $("#family").value;
        const extra = {CS:"CSAPP CS:APP", OS:"OSTEP", UDL:"Understanding Deep Learning",
                       LLMFS:"Build a Large Language Model From Scratch", LFS:"Linux From Scratch",
                       IO:"PCIe", CX:"CXL", NET:"TCP IP 网络", AC:"AI 编译", MM:"多模态"};
        const matches = Object.entries(modules).filter(([id,m]) =>
            (!group || m.family === group) &&
            [id,m.family,extra[m.family],...m.cells].join(" ").toLowerCase().includes(query));
        const lessons = order.filter(id => !group && query &&
            [id,chapters[id].title,...chapters[id].text,chapters[id].task].join(" ").toLowerCase().includes(query));
        $("#found").innerHTML = `<p class="note">${matches.length} 条索引${lessons.length ? "　·　" + lessons.length + " 节相关练习" : ""}</p>
            ${lessons.length ? `<details class="links"><summary>查看相关练习</summary>${lessons.map(relatedLink).join("")}</details>` : ""}
            ${matches.map(([key,m]) => `<details class="index-entry"><summary>
            <span class="id">${key}</span>${escapeText(m.cells[0].replace(/^[A-Z0-9-]+\s*\/?\s*/, "") || m.cells[1])}</summary>
            ${m.cells.slice(1).map(cell => `<p>${escapeText(cell)}</p>`).join("")}
            <div class="row">${relatedLink(m.lesson)}<a href="../../${m.path}" target="_blank">课程原文 ↗</a></div></details>`).join("")}`;
    }
    $("#search").oninput = filter;
    $("#family").onchange = filter;
    filter();
}

function score(paper) {
    return paper.items.filter(q => matches(q.value,q.key)).length;
}
function paperView(index) {
    const old = record.papers[index];
    const seed = old ? old.seed : Math.floor(Math.random()*4294967296);
    const items = old ? old.items : makePaper(seed,course);
    page.innerHTML = heading("换题复测　/　"+seed,
        old ? "本轮答对 "+score(old)+" / "+items.length+" 题" : "换一组输入，再做一次设计",
        old ? "按原题回查第一处分歧。需要复习时，点击每题下方的课程。" :
        "每阶段抽一个问题。只填数值，空白算跳过。交卷才会保存本轮和展示推导，离开页面将换一组条件。") +
        `<form id="paper">${items.map((q,i) => `<section class="panel">
        <div class="kicker">${stages[i].title}</div><p>${escapeText(q.text)}</p>
        ${old ? `<div class="feedback ${matches(q.value,q.key)?"correct":""}">你的回答　${escapeText(q.value||"跳过")}　·　答案　${escapeText(q.key)}
            <p>${escapeText(q.reason)}</p>${relatedLink(q.id)}</div>` :
            `<input name="q${i}" aria-label="第 ${i+1} 题回答" maxlength="48" autocomplete="off" placeholder="填数值或跳过">`}
        </section>`).join("")}<div class="row">
        ${old ? '<a class="button" href="#paper">再换一组条件</a>' : '<button>交卷并查看推导</button>'}
        <a href="#record">查看我的记录 →</a></div></form>`;
    $("#paper").onsubmit = e => {
        e.preventDefault();
        if (old) return;
        const values = new FormData(e.target);
        items.forEach((q,i) => {q.value = values.get("q"+i).trim();});
        record.papers.push({time: Date.now(), seed, items});
        save();
        location.hash = "paper/"+(record.papers.length-1);
    };
}

function showRecord() {
    const initial = domains.map(id => id + ".0").filter(k => attempts(k).length);
    const independent = initial.filter(k => correct(k, attempts(k)[0]) && !attempts(k)[0].hint);
    const gaps = initial.filter(k => !independent.includes(k));
    const done = questionIds.filter(k => correct(k));
    const corrected = done.filter(k => !correct(k,attempts(k)[0]));
    const queue = [...lost(), ...due()];
    page.innerHTML = heading("个人学习记录", "先找出能独立解释的部分", "每节两题。首次使用提示、跳过和订正都保留历史。复习从最近一次答对起间隔七天。") +
        `<section class="panel"><div class="results">
        ${metrics([["入学题已作答", initial.length + " / 18"], ["首次无提示答对", independent.length],
                   ["全部题当前答对", done.length + " / " + questionIds.length], ["其中已订正", corrected.length]])}</div>
        ${gaps.length ? `<h3>首次未独立答对的领域</h3>${gaps.map(k => `<a class="pill" href="#${k.split(".")[0]}">${chapters[k.split(".")[0]].title.split(" · ")[0]}</a>`).join("")}` : ""}
        <div class="row tabs">${initial.length < 18 ? '<a href="#check">继续入学自测 →</a>' : ""}
        <button id="backup">导出记录</button><button class="plain" id="restore">导入记录</button>
        <input type="file" hidden accept=".json" aria-label="导入文件"></div>
        <small>导出含笔记、提示使用与每次作答。切换浏览器或清除本地数据前请保存。</small></section>
        <section class="panel"><h2>编程与电路 · ${record.practice.length} 份记录</h2>
        <p>运行 make grade、make grade-rtl 或 make grade-chip 后，从 build/learn/reports 选择通过的报告。只保存对照数据和源码摘要。标注参考解表示文件内容完全相同。来源与独立性仍须由评审人确认。</p>
        <button id="add-practice">载入练习报告</button>
        <input type="file" id="practice-file" hidden accept=".json" aria-label="练习报告" multiple>
        <p id="practice-status" role="status"></p>
        ${record.practice.map(p => `<details class="index-entry"><summary>
        ${p.mac_sha256?"乘加电路与阵列":p.rtl?"参考阵列":"软件"}　·　${p.format.endsWith("v1")?"旧版，未核验调度":"已核验分块命令"}　·　种子 ${p.seed} ${p.same_as_solution?"· Python 参考解":""}
        ${p.same_as_mac?"· 参考 MAC":""}</summary>
        <p>浮点 ${p.float_correct}/36　·　INT8 ${p.int8_correct}/36　·　${p.commands} 条命令，${p.integers} 个整数</p>
        ${p.rtl?`<p>阵列 ${p.rtl.cycles} 拍，握手等待 ${p.rtl.handshake_wait_cycles} 拍。有效累加 ${p.rtl.mac_edges} 拍。</p>`:""}
        <small>Python SHA-256　${p.source_sha256}${p.mac_sha256?"<br>MAC SHA-256　"+p.mac_sha256:""}</small></details>`).reverse().join("")}</section>
        <section class="panel"><h2>换题复测 · ${record.papers.length} 次</h2>
        <p>把所学方法用到新条件下。建议相隔七天重做。每轮九题，结果单列，独立答辩另行考核。</p>
        <p><a href="#paper" class="button">开始换题复测 →</a></p>
        ${record.papers.map((p,i)=>`<p><a href="#paper/${i}">${new Date(p.time).toLocaleString("zh-CN")}　·　${p.seed}　·　答对 ${score(p)} / 9 →</a></p>`).reverse().join("")}</section>
        <section class="panel"><h2>订正与复习 · ${queue.length}</h2>
        ${queue.length ? queue.map(k => {
            const [id, i] = k.split(".");
            return `<p><a href="#review/${k}">${id} · ${chapters[id].checks[i][0]}</a>
                <small>${correct(k) ? "间隔复习" : "待订正"}</small></p>`;
        }).join("") : "当前没有待处理的题。可以换一组参数，验证原来的推导。"}
        </section><section class="panel"><h2>个人笔记 · ${Object.keys(record.notes).length}</h2>
        ${Object.entries(record.notes).map(([id,text]) =>
        `<details class="index-entry"><summary>${id} · ${chapters[id].title}</summary>
        <p style="white-space:pre-wrap">${escapeText(text)}</p>${relatedLink(id)}</details>`).join("")}
        <p class="note">独立评审待登记。请用自己的实现、未见提示、实际波形和失败样本完成 <a href="../../labs/24-design-challenge/exam.md">毕业题 ↗</a></p></section>`;
    $("#backup").onclick = () => {
        const link = document.createElement("a");
        link.href = URL.createObjectURL(new Blob([JSON.stringify(record,null,2)], {type:"application/json"}));
        link.download = "AIMakeAll-" + Date.now() + ".json";
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href),1000);
    };
    const practice = $("#practice-file");
    $("#add-practice").onclick = () => practice.click();
    practice.onchange = async () => {
        try {
            const reports = await Promise.all(Array.from(practice.files, async f =>
                readPractice(JSON.parse(await f.text()))));
            const before = record.practice.length;
            record.practice = uniquePractice([...record.practice, ...reports]);
            save();
            showRecord();
            $("#practice-status").textContent = "本次新增 "+(record.practice.length-before)+" 份，重复报告已跳过。";
        } catch {
            $("#practice-status").textContent = "报告格式或数值不符，请检查练习结果。本次未载入。";
            practice.value = "";
        }
    };
    const file = $('input[aria-label="导入文件"]');
    $("#restore").onclick = () => file.click();
    file.onchange = async () => {
        if (!file.files.length) return;
        try {
            const imported = readRecord(await file.files[0].text());
            if ((Object.keys(record.answers).length || Object.keys(record.notes).length || record.papers.length || record.practice.length) &&
                !confirm("导入将覆盖本机记录。已导出当前记录并确认替换？")) return;
            record = imported;
            save();
            showRecord();
        } catch {
            alert("无法读取该记录，请选择本课程导出的 JSON 文件。");
        } finally {
            file.value = "";
        }
    };
}

function metrics(items) {
    return items.map(([name, value]) =>
        `<div><small>${name}</small><div class="number">${value}</div></div>`).join("");
}
function bars(items) {
    const maximum = Math.max(1, ...items.map(i => i[1]));
    return `<div class="bars">${items.map(([name,value]) => `<div class="bar"><span>${name}</span>
        <div class="track"><i style="width:${100*value/maximum}%"></i></div><b>${number(value)}</b></div>`).join("")}</div>`;
}
function field(id, label, min, max, value, step = 1) {
    return `<label>${label}<input id="${id}" type="number" min="${min}" max="${max}" step="${step}" value="${value}" required></label>`;
}
function select(id,label,items) {
    return `<label>${label}<select id="${id}">${items.map(([value,name]) =>
        `<option value="${value}">${name}</option>`).join("")}</select></label>`;
}
function controls(html, draw) {
    $("#controls").innerHTML = html;
    function update() {
        const inputs = [...document.querySelectorAll("#controls input,#controls select")];
        if (inputs.some(input => !input.validity.valid)) {
            $("#results").textContent = "请按输入范围填写所有数值。";
            return;
        }
        $("#results").innerHTML = draw(Object.fromEntries(inputs.map(input => [input.id,Number(input.value)])));
    }
    $("#controls").oninput = update;
    update();
}
function tile() {
    controls(field("rows","输入行数（1–32）",1,32,5) +
        select("width","前馈宽度",[[32,"32 列"],[24,"24 列"]]) +
        field("k","点积取前几项（1–16）",1,16,16), ({rows,width,k}) => {
        const fixture = course.projection.find(m => m.width === width);
        const x = fixture.inputs.prefill[0], w = fixture.weight_i8[0];
        const partials = [];
        let sum = 0;
        for (let p=0; p<k; p++) {
            sum += x[p]*w[p];
            partials.push(`<tr><td>${p}</td><td>${x[p]}</td><td>${w[p]}</td><td>${x[p]*w[p]}</td><td>${sum}</td></tr>`);
        }
        const groups = Math.ceil(rows/4);
        const commands = groups * width/4;
        const banked = commands*(2+3*16) + rows*width;
        const shared = banked + commands*16;
        const archived = course.wave.find(r => r.width === width && r.workload === "prefill");
        const check = rows === 5 ? `归档对照 H0 / H1 为 ${archived.results.shared.cycles} / ${archived.results.banked.cycles} 拍。` :
            "改变行数后显示无停顿公式预测，可用 RTL 重放核验支持的形状。";
        return `<p>实验 02 · 每块最多 4 行 4 列，归约固定 16 项。将行数从 4 改到 5，观察哪一项突然增加。</p>
          <div class="results">${metrics([["行块 × 列块",groups+" × "+width/4],["命令数",commands],
            ["有效乘加槽",number(rows/(groups*4)*100)+"%"],["局部读字节",number(commands*128)]])}</div>
          ${bars([["H0 共享读", shared],["H1 分库读", banked]])}
          <p class="sub">拍数预测 = 命令数 × (2 + 每块装载及读取拍数) + 有效输出数。${check}</p>
          <h3>追踪真实张量的第一行、第一列</h3>
          <p>前 ${k} 项整数和为 <b>${sum}</b>。${k===16 ?
            `乘激活尺度 ${fixture.activation_scale.toFixed(6)} 和权重尺度 ${fixture.weight_scales[0].toFixed(6)}，再加偏置 ${fixture.bias[0].toFixed(6)}，得到 ${(sum*fixture.activation_scale*fixture.weight_scales[0]+fixture.bias[0]).toFixed(6)}。` :
            "归约还未结束，暂不加偏置。这里的截取只控制点积展示。"} </p>
          <details><summary>展开每次乘加</summary><div class="scroll"><table><tr><th>k</th><th>激活</th><th>权重</th><th>乘积</th><th>累加</th></tr>${partials.join("")}</table></div></details>`;
    });
}
function gradient() {
    controls(field("rate","学习率（0–0.5）",0,0.5,0.1,0.01)+field("steps","更新次数（1–12）",1,12,4),
        ({rate,steps}) => {
        let w=1;
        const values=[];
        for(let i=0;i<=steps;i++) {
            const error=3*w-5;
            values.push([i,w,3*w,error**2/2,error*3]);
            w-=rate*error*3;
        }
        return `<p>固定输入 3、目标 5、偏置 0。损失 L=(3w−5)²/2，梯度为 3(3w−5)。每步从 w 减去学习率乘梯度。</p>
        ${bars(values.map(row=>["第 "+row[0]+" 步",row[3]]))}
        <p>图中为各步损失。将学习率调到 0.25，观察误差方向和幅度。误差每步乘 (1−9η)，绝对值小于 1 才收敛。此处计算单样本回归，保留完整精度更新。</p>
        <div class="scroll"><table><tr><th>步数</th><th>权重</th><th>预测</th><th>损失</th><th>梯度</th></tr>
        ${values.map(row=>"<tr>"+row.map(v=>`<td>${number(v)}</td>`).join("")+"</tr>").join("")}</table></div>`;
    });
}
function choose() {
    controls(field("bytes","载荷上限 / B",0,1000000,75000)+field("ppl","验证 PPL 上限",1,30,8,0.001),
        ({bytes,ppl}) => {
        const eligible = course.candidates.filter(c => c.payload_bytes<=bytes && c.validation_ppl<=ppl);
        const winner = eligible.sort((a,b)=>a.total-b.total)[0];
        const label = c => c.width+" · "+(c.hardware==="banked" ? "分库" : "流式");
        return `<p>使用实验 18 相同提示 Th 的实测记录。先试 73,500 B，再把验证上限调到 8.5。预算改变只重排候选。</p>
        <h2>${winner ? "选择 "+label(winner)+"　"+number(winner.total)+" 拍" : "当前无可行方案"}</h2>
        <div class="scroll"><table><tr><th>方案</th><th>载荷 B</th><th>验证 PPL</th><th>请求周期</th><th>判断</th></tr>
        ${course.candidates.map(c=>{
            const why=[];
            if(c.payload_bytes>bytes) why.push("超 "+number(c.payload_bytes-bytes)+" B");
            if(c.validation_ppl>ppl) why.push("PPL 超限");
            return `<tr class="${winner===c?"chosen":""}"><td>${label(c)}</td><td>${number(c.payload_bytes)}</td><td>${c.validation_ppl.toFixed(6)}</td>
                <td>${number(c.total)}</td><td>${why.join("、") || (c===winner?"入选":"可行")}</td></tr>`;
        }).join("")}</table></div>
        <p class="note">比较使用未取整的验证值。独立测试集留到选择冻结后再看。这里的载荷预算只覆盖模型包，运行还要核算 KV、栈和工作区。</p>`;
    });
}
function systemCost() {
    const labels = {attention_kv:"注意力与 KV",gelu:"GELU",linear_cpu:"投影 CPU",norm:"归一化",device_busy:"设备忙"};
    controls(select("sample","开发提示",course.profile.map((r,i)=>[i,r.prompt.length+" 字节 · "+r.prompt])) +
        select("part","加速对象",Object.keys(labels).map((k,i)=>[i,labels[k]]))+
        field("speed","局部加速倍数（1–1000）",1,1000,100), ({sample,part,speed})=>{
        const step = course.profile[sample].steps[0];
        const partition = step.exclusive_cycles;
        const key = Object.keys(labels)[part];
        const share = partition[key]/step.cycles;
        const factor = 1/(1-share+share/speed);
        const actual = course.measured.baseline[sample], revised = course.measured.combined[sample];
        return `<p>实验 24 · 原始设计的开发提示首步，来自分段计时固件。选择一个阶段，假设其余开销固定。</p>
        ${bars([...Object.entries(labels).map(([k,v])=>[v,partition[k]]),
            ["其余与驱动",step.cycles-Object.keys(labels).reduce((n,k)=>n+partition[k],0)]])}
        <div class="results">${metrics([["原占比",number(share*100)+"%"],["首步预计加速",number(factor)+"×"],
        ["该段耗时归零的上限",number(1/(1-share))+"×"]])}</div>
        <p>预测倍数 = 1 ÷ (1 − 原占比 + 原占比 ÷ 局部倍数)。把提示换成长句，比较最值得优化的阶段。</p>
        <p class="note">另一项实测 · 同长度确认提示“${actual.prompt}”，未插桩固件的完整请求在四行调度加整字读后从
        ${number(actual.request_cycles)} 降至 ${number(revised.request_cycles)} 拍。这个改动有独立实现，与上面的假设分开计量。</p>`;
    });
}
function byteLabel(token) {
    if (token === 32) return "空格";
    if (token === 10) return "换行";
    if (token >= 33 && token <= 126) return escapeText(String.fromCharCode(token));
    return "0x"+token.toString(16).padStart(2,"0");
}
function generateBytes() {
    let difference;
    try {
        difference = checkByteModel(course.model);
    } catch (error) {
        $("#results").textContent = "自检失败，停止生成。" + error.message;
        return;
    }
    $("#controls").innerHTML = `<label>提示文本（UTF-8）<input id="prompt" value="Th" maxlength="96"></label>
        ${field("steps","生成字节数",1,8,3)}<button id="run">生成并追踪</button>`;
    function run() {
        let results;
        try {
            if (!$("#steps").reportValidity()) return;
            results = byteModel(course.model, $("#prompt").value, Number($("#steps").value));
        } catch (error) {
            $("#results").textContent = error.message;
            return;
        }
        $("#results").innerHTML = `<div class="note">冻结样本 Th 自检通过。三个字节、整数摘要与命令数吻合，768 项分数最大误差 ${difference.toPrecision(3)}。</div>
        <p class="sub">此处由浏览器运行实验 17 的冻结模型。下方命令按固件分块规则推算，其他提示没有预存的 RTL 参考。选择一步查看输入历史与分数。</p>
        <div class="row">${results.map((r,i)=>`<button class="plain step" data-step="${i}">${i+1} · ${byteLabel(r.token)} (${r.token})</button>`).join("")}</div>
        <div id="inspect"></div>`;
        function inspectStep(i) {
            const r = results[i];
            document.querySelectorAll(".step").forEach((b,n) => b.classList.toggle("active",n===i));
            const ranked = r.logits.map((value,j)=>[j,value]).sort((a,b)=>b[1]-a[1]).slice(0,4);
            $("#inspect").innerHTML = `<div class="results">${metrics([
                ["已输入字节",r.history.length],["有效 KV / B",number(r.history.length*512)],
                ["本步投影命令",r.commands],["整数摘要",r.hash]])}</div>
                <h3>分数最高的四个字节</h3>
                <p>${ranked.map(([j,v])=>`<span class="pill">${j} · ${byteLabel(j)}　${v.toFixed(4)}</span>`).join("")}</p>
                <h3>最后一个位置的注意力</h3>
                ${select("head","层与头",r.heads.map((_,h)=>[h,"第 "+(1+Math.floor(h/4))+" 层 · 头 "+(1+h%4)]))}
                <div id="attention" class="attention"></div>
                <h3>九个投影如何连接</h3>
                <p class="sub">每行展示末位置中该投影的最高分通道。首步还需把更早的位置算到第二层末尾，只有最后一行进入词表头。</p>
                <div class="scroll"><table><tr><th>投影</th><th>K → N</th><th>命令</th><th>通道</th><th>整数和</th></tr>
                ${r.trace.map(t=>`<tr><td>${t.name}</td><td>${t.k} → ${t.n}</td><td>${t.tiles}</td><td>${t.top}</td><td>${t.integer}</td></tr>`).join("")}</table></div>
                <h3 class="section">把一个分数追到权重字节</h3>
                ${select("projection","查看通道",r.trace.map((t,j)=>[j,t.name+" · "+t.top]))}
                <div id="products"></div>`;
            function showHead() {
                const probs = r.heads[Number($("#head").value)];
                $("#attention").innerHTML = bars(probs.map((p,j) => [(j+1)+" · "+byteLabel(r.history[j]),p]));
            }
            function showProducts() {
                const t = r.trace[Number($("#projection").value)];
                let sum = 0;
                const rows = t.q.map((a,k)=>{
                    sum += a*t.weights[k];
                    return `<tr><td>${k}</td><td>${t.base+4*k}</td><td>${a}</td><td>${t.weights[k]}</td><td>${sum}</td></tr>`;
                });
                $("#products").innerHTML = `<p class="note">${t.integer} × ${t.sx.toPrecision(6)} × ${t.sw.toPrecision(6)} + (${t.bias.toPrecision(6)}) ≈ <b>${t.score.toFixed(6)}</b></p>
                    <details><summary>逐项检查 ${t.k} 次乘加与四列交错地址</summary>
                    <div class="scroll"><table><tr><th>k</th><th>包内偏移</th><th>激活</th><th>权重</th><th>部分和</th></tr>
                    ${rows.join("")}</table></div></details>`;
            }
            $("#head").onchange = showHead;
            $("#projection").value = "8";
            $("#projection").onchange = showProducts;
            showHead();
            showProducts();
        }
        document.querySelectorAll(".step").forEach(b=>b.onclick=()=>inspectStep(Number(b.dataset.step)));
        inspectStep(0);
    }
    $("#run").onclick = run;
    $("#prompt").onkeydown = e => { if (e.key === "Enter" && !e.isComposing) run(); };
    run();
}
const panels = [
    {id:"byte",title:"贯通 · 真实模型",ask:"一个字节是怎样选出的？",lessons:["D10","D08","L15","L16","L17","L03"],run:generateBytes},
    {id:"tile",title:"芯片 · 阵列分块",ask:"第五行多花多少拍？",lessons:["D01","D04","L00","L01","L02","L12","L27","ARITH"],run:tile},
    {id:"gradient",title:"模型 · 梯度下降",ask:"哪一步开始越学越差？",lessons:["D09","MATH","L10","L11","DLE"],run:gradient},
    {id:"choose",title:"推理 · 约束选型",ask:"缩小内存后还能选谁？",lessons:["L18","L19","D11","DESIGN"],run:choose},
    {id:"cost",title:"整机 · 周期归因",ask:"局部快了，整机呢？",lessons:["D18","L04","L14","L24","PERF"],run:systemCost}
];
function lab(id) {
    const current = panels.find(p=>p.id===id) || panels[0];
    page.innerHTML = `<div class="row tabs">${panels.map(p=>`<a class="${p===current?"current":""}" href="#lab/${p.id}">${p.title}</a>`).join("")}</div>
        <div class="split"><div class="panel"><h1>${current.ask}</h1>
        <div id="controls" class="controls"></div><div id="results" aria-live="polite"></div></div>
        <aside class="panel links"><h3>回到课程</h3>${current.lessons.map(relatedLink).join("")}</aside></div>`;
    current.run();
}
function route() {
    const [name, parameter] = location.hash.slice(1).split("/");
    for (const link of document.querySelectorAll("nav a")) {
        if (link.hash === "#" + (["lab","record","library"].includes(name) ? name : "home"))
            link.setAttribute("aria-current","page");
        else link.removeAttribute("aria-current");
    }
    if (order.includes(name)) lesson(name);
    else if (name === "library") library(parameter);
    else if (name === "record") showRecord();
    else if (name === "paper") paperView(/^\d+$/.test(parameter) ? Number(parameter) : -1);
    else if (name === "check") diagnostic();
    else if (name === "lab") lab(parameter);
    else if (name === "review" && questionIds.includes(parameter)) {
        page.innerHTML = `<div class="panel"><h2>换一张纸重新推导</h2><div id="retry"></div>
            ${relatedLink(parameter.split(".")[0])}</div>`;
        $("#retry").append(question(parameter,"review"));
    } else home();
    if (name !== "check") page.focus({preventScroll:true});
    window.scrollTo(0,0);
}
window.addEventListener("hashchange", route);
route();
