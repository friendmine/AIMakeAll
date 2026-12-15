// Exercise the published data and inference implementation without a browser.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {byteModel, checkByteModel} = require("./inference.js");
const {makePaper} = require("./transfer.js");
const html = fs.readFileSync(path.join(__dirname, "../../build/learn/index.html"), "utf8");
const data = JSON.parse(
    html.split('<script id="content" type="application/json">')[1].split("</script>")[0]);
const {chapters, stages, modules, model} = data;
assert.equal(stages.length, 9);
assert.deepEqual(stages.flatMap(s => s.ids).sort(), Object.keys(chapters).sort());
assert.equal(Object.keys(chapters).length, 75);
assert.ok(Object.keys(modules).length >= 287);
for (const item of Object.values(modules)) assert.ok(chapters[item.lesson]);
for (const item of Object.values(chapters)) {
    assert.equal(item.checks.length, 2);
    assert.ok(item.related.length && item.related.every(key => chapters[key]));
}
const choices = new Set();
for (let seed=0; seed<100; seed++) {
    const paper = makePaper(seed, data);
    assert.deepEqual(makePaper(seed, data), paper);
    assert.equal(paper.length, stages.length);
    paper.forEach((q,i) => {
        assert.ok(stages[i].ids.includes(q.id));
        assert.ok(Number.isFinite(Number(q.key)));
    });
    choices.add(paper.at(-1).key);
}
assert.deepEqual(choices, new Set(["0","2","4"]));
const error = checkByteModel(model);
const steps = byteModel(model, "Th", 3);
assert.deepEqual(steps.map(s => s.token), [101, 32, 97]);
assert.deepEqual(steps.map(s => s.commands), [304, 184, 184]);
const winner = steps[0].trace.at(-1);
assert.deepEqual([winner.top, winner.base, winner.integer], [101, 67201, 77944]);
for (const step of steps) {
    assert.equal(step.heads.length, 8);
    assert.equal(step.trace.length, 9);
    for (const head of step.heads) {
        assert.equal(head.length, step.history.length);
        assert.ok(Math.abs(head.reduce((x,y) => x+y, 0) - 1) < 1e-6);
    }
}
assert.equal(byteModel(model, "芯".repeat(32), 1)[0].history.length, 96);
for (const [text, n] of [["", 1], ["芯".repeat(32), 2], ["Th", 0], ["Th", 1.5], ["Th", 9]]) {
    assert.throws(() => byteModel(model, text, n), RangeError);
}
const broken = structuredClone(model);
broken.logits[767] += 0.1;
assert.throws(() => checkByteModel(broken), /最大误差/);
broken.gold.integer_hashes[1] ^= 1;
assert.throws(() => checkByteModel(broken), /第 2 步/);
console.log("75 lessons, 768 logits, max absolute error", error);
