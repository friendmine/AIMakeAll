"""Build a self-contained course from the Markdown lessons and project evidence."""

import base64
import gzip
import hashlib
import json
from pathlib import Path
import re
import struct

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BOOK = ROOT / "docs/learn"
OUTPUT = ROOT / "build/learn/index.html"

# Domain identifiers are stable across the atlas and the course. Numbers after
# each experiment describe where to go back when the learner gets stuck.
LAB_DOMAINS = [
    "01 16", "01 03 08", "04 16 09", "07 10 18", "11 18", "03 11", "07 11 17",
    "08 10 11", "09 10 17", "08 10 11", "01 09 10", "09 10", "02 04 08",
    "16 17", "04 16 18", "02 03 08", "10 11", "07 10 11 18", "04 09 11",
    "08 11 17", "09 12", "05 06 07 14", "05 13 14", "04 05 15", "04 11 18",
    "01 09 10", "04 16 17", "04 07 08 11 17",
    "04 16 17 18", "01 09", "01 09 10", "04 10 11", "02 08 17",
    "01 04 11 16", "04 16 18", "05 11 13 15", "04 08 09 10 11 16 17 18",
]
DOMAINS = {
    "01": "MATH SIG LIMIT CAUSE", "02": "AL SELECT", "03": "CS SW PERF",
    "04": "ARCH MEM HET RAS", "05": "OS STATE RT", "06": "LFS LIFE",
    "07": "TRUST", "08": "AC DEP", "09": "UDL CLA DLE SHIFT MM",
    "10": "LLMFS MiniMind", "11": "ENG SCALE", "12": "AGQ EMB",
    "13": "NET", "14": "IO", "15": "CX", "16": "DD ARITH PPA CIR PRA CHIP MIX",
    "17": "DV DESIGN", "18": "SIM",
}
SOURCES = {
    "AI_COMPILATION": "AC", "ALGORITHMS_FOUNDATIONS": "AL",
    "ARCHITECTURE": "ARCH MEM RAS", "CSAPP_FOUNDATIONS": "CS",
    "CXL_MEMORY_FOUNDATIONS": "CX", "DIGITAL_DESIGN_TIMING": "DD PPA ARITH",
    "ENGINEERING_BRIDGES": "ENG PERF STATE", "LFS_FOUNDATIONS": "LFS",
    "NETWORKING_FOUNDATIONS": "NET", "OSTEP_FOUNDATIONS": "OS",
    "PCIE_IO_FOUNDATIONS": "IO", "SIMULATION_CREDIBILITY": "SIM",
    "SYSTEMATIC_VERIFICATION": "DV SW", "UDL_FOUNDATIONS": "UDL MATH",
    "CHIP_AI_COMPLETENESS": "SIG CIR PRA HET CHIP DEP CLA DLE EMB SCALE LIFE TRUST SHIFT SELECT LIMIT MIX RT MM CAUSE DESIGN",
    "MINIMIND_INTEGRATION": "MiniMind", "../agents/README": "AGQ",
    "../models/README": "LLMFS", "CURRICULUM": "AI",
}
MAKES = ("demo linear projection-rtl generation performance prepack model-switch "
         "fused-qkv byte-transfer").split() + [f"lab{i:02}" for i in range(9, 37)]
# The curriculum's AI00–16 are syllabus units, distinct from experiment numbers.
AI_LESSONS = "L00 L13 L03 L02 L13 L03 L03 L04 L08 L10 L10 L16 L07 L17 L20 L20 L24".split()


def rows(text):
    for line in text.splitlines():
        if line.startswith("| ") and line.endswith("|"):
            yield [s.strip() for s in line[1:-1].split("|")]


def lessons():
    result = {}
    for file, kind, count in (("FOUNDATIONS", "基础", 18), ("PRACTICE", "实验", 37),
                              ("DEEPER", "专题", 30)):
        chapters = (BOOK / f"{file}.md").read_text().split("\n## ")[1:]
        if len(chapters) != count:
            raise ValueError(f"{file}: expected {count} lessons")
        for chapter in chapters:
            heading, body = chapter.split("\n\n", 1)
            key, title = heading.split(" ", 1)
            text, exercise = body.split("\n\n> ")
            task, questions = exercise.split("\n\n", 1)
            checks = list(rows(questions))[2:]
            if (key in result or len(checks) != 2
                    or any(len(q) != 4 or not all(q) for q in checks)):
                raise ValueError(f"Invalid chapter or question in {heading}")
            for question in checks:
                if not re.fullmatch(r"[A-C]|-?\d+(\.\d+)?", question[2]):
                    raise ValueError(question)
            result[key] = dict(title=title, kind=kind, text=text.split("\n\n"),
                               task=task, checks=checks, related=[], sources=[])
    return result


def read_index():
    """Use the canonical module tables, including their deliverables and criteria."""
    modules = {}
    for source, families in SOURCES.items():
        path = (ROOT / "docs" / (source + ".md")).resolve()
        for row in rows(path.read_text()):
            label = row[0]
            if source == "MINIMIND_INTEGRATION" and re.match(r"MM\d ", label):
                family, key = "MiniMind", label.split()[0]
            elif source == "CURRICULUM" and re.fullmatch(r"\d\d", label):
                family, key = "AI", "AI" + label
            else:
                match = re.match(r"([A-Z]+)(-\d+|-E\d+|-[A-E]|\d\d)(?=\s|$)", label)
                if not match:
                    continue
                family, key = match[1], match[0]
            if family not in families.split():
                continue
            if key in modules:
                raise ValueError(f"Duplicate module ID: {key}")
            cells = [re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", cell).replace(chr(96), "")
                     for cell in row]
            modules[key] = dict(family=family, cells=cells, path=str(path.relative_to(ROOT)))
    return modules


def frozen_model():
    folder = ROOT / "labs/17-language-soc"
    plan = json.loads((ROOT / "labs/15-execution-plan/verified-plan-48.json").read_text())
    report = json.loads((folder / "verified-run.json").read_text())
    payload = gzip.decompress((folder / "ci-model.bin.gz").read_bytes())
    if not (len(payload) == plan["payload_bytes"] and
            hashlib.sha256(payload).hexdigest() == plan["sha256"] == report["model_sha256"]):
        raise ValueError("Lab 17 model package failed verification")
    return dict(plan=plan, payload=base64.b64encode(payload).decode(),
                logits=struct.unpack("<768f", (folder / "ci-logits.f32").read_bytes()),
                gold=report["runs"]["rtl-npu"])


def build_data():
    chapters = lessons()
    modules = read_index()
    by_family = {f: "D" + n for n, groups in DOMAINS.items() for f in groups.split()}
    for i in range(18):
        domain = f"D{i+1:02}"
        chapters[domain]["families"] = DOMAINS[domain[1:]].split()
    chapters["D07"]["families"].extend(["IO", "ENG", "SIM"])
    for key, chapter in chapters.items():
        if chapter["kind"] == "专题":
            chapter["families"] = [key]
            domain = by_family[key]
            chapter["related"].append(domain)
            chapters[domain]["related"].append(key)
    makefile = (ROOT / "Makefile").read_text()
    for i, domains in enumerate(LAB_DOMAINS):
        key = f"L{i:02}"
        lab = chapters[key]
        folder, = (ROOT / "labs").glob(f"{i:02}-*")
        report = {0: "tests/mac_int8_tb.cpp", 1: "evidence/all-3212.json"}.get(
            i, "verified-sample-0.json" if 4 <= i <= 7 else "verified-run.json")
        lab["sources"] = [["实验手册", str(folder.relative_to(ROOT) / "README.md")],
                          ["验证代码" if not i else "原始记录",
                           report if not i else str(folder.relative_to(ROOT) / report)]]
        lab["command"] = "make " + MAKES[i]
        if i == 27:
            lab["sources"].extend([["空白作业", "tools/learn/starter.py"],
                                   ["迁移考核", str(folder.relative_to(ROOT) / "exam.md")]])
        if i >= 28:
            ext = ".sv" if i == 28 else ".py"
            relative = folder.relative_to(ROOT)
            lab["sources"].extend([[name, str(relative / file)] for name, file in (
                ("空白作业", "starter" + ext), ("验收程序", "run.py"),
                ("独立迁移考核", "exam.md"), ("教师换题记录", "verified-transfer.json"),
                ("对照实现", "reference" + ext))])
            if not re.search(r"^STUDIO := .*\b" + str(i) + r"\b", makefile, re.M):
                raise ValueError(lab["command"])
        elif not re.search("^" + re.escape(MAKES[i]) + ":", makefile, re.M):
            raise ValueError(lab["command"])
        for _, path in lab["sources"]:
            if not (ROOT / path).is_file():
                raise FileNotFoundError(path)
        for n in domains.split():
            lab["related"].append("D" + n)
            chapters["D" + n]["related"].append(key)
    stages = []
    for row in rows((BOOK / "README.md").read_text()):
        if re.match(r"^[1-9] · ", row[0]):
            stages.append(dict(title=row[0], ids=row[1].split(), task=row[2]))
    order = [key for stage in stages for key in stage["ids"]]
    if sorted(order) != sorted(chapters):
        raise ValueError("Each lesson must occur exactly once in the learning path")
    for key, module in modules.items():
        family = module["family"]
        if family == "AI":
            module["lesson"] = AI_LESSONS[int(key[2:])]
        else:
            module["lesson"] = family if family in chapters else by_family[family]
    indexed = {m["family"] for m in modules.values()}
    if indexed != set(by_family) | {"AI"}:
        raise ValueError(f"Unmapped index families: {indexed ^ (set(by_family) | {'AI'})}")

    def report(i):
        return json.loads((ROOT / chapters[f"L{i:02}"]["sources"][1][1]).read_text())

    tensor = ROOT / "labs/02-trained-projection/projection-fixture.json"
    if hashlib.sha256(tensor.read_bytes()).hexdigest() != report(2)["fixture_sha256"]:
        raise ValueError("Projection fixture differs from the measured run")
    challenge = report(24)
    return dict(chapters=chapters, stages=stages, modules=modules, model=frozen_model(),
                projection=json.loads(tensor.read_text())["models"],
                wave=report(2)["hardware"], candidates=report(18)["candidates"],
                profile=challenge["profile"]["baseline"],
                measured=challenge["confirmation"])


def main():
    data = build_data()
    content = (HERE / "page.html").read_text()
    content = content.replace("/* STYLE */", (HERE / "style.css").read_text())
    scripts = [(HERE / name).read_text() for name in ("inference.js", "transfer.js", "course.js")]
    content = content.replace("/* SCRIPT */", "\n".join(scripts))
    content = content.replace("/* DATA */", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(content)
    print(f"{len(data['chapters'])} 节 · {len(data['modules'])} 条课程索引")
    print(OUTPUT)


if __name__ == "__main__":
    main()
