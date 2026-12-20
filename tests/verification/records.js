// Drive only the published file inputs. Chrome uses a disposable profile.
(async () => {
    const load = async (selector, values) => {
        const input = document.querySelector(selector);
        const files = new DataTransfer();
        values.forEach((value, i) => files.items.add(
            new File([JSON.stringify(value)], i + ".json", {type: "application/json"})));
        input.files = files.files;
        await input.onchange(new Event("change"));
        return JSON.parse(localStorage.getItem("aimakeall.study.v1")).practice.length;
    };
    window.confirm = () => true;
    window.alert = () => {};
    const report = JSON.parse(document.querySelector("#fixture").textContent);
    const pair = [report, report];
    const direct = await load("#practice-file", pair);
    const restore = await load('input[aria-label="导入文件"]',
        [{version: 1, answers: {}, notes: {L27: "restored"}, papers: [], practice: pair}]);
    if (JSON.parse(localStorage.getItem("aimakeall.study.v1")).notes.L27 !== "restored")
        throw Error("backup was not applied");
    document.body.textContent = "CHECK-COUNTS " + direct + " " + restore;
})().catch(error => document.body.textContent = "CHECK-ERROR " + error);
