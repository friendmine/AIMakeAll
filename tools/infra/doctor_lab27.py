"""Check the toolchain used by lab27-reference with a tiny Verilator model."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "labs/03-rv32-generation"))
from build_guest import build


def command(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT, timeout=60).strip()


def probe(folder):
    checks = {}

    def check(name, operation):
        try:
            detail = operation()
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            detail = str(exc)
            if isinstance(exc, subprocess.CalledProcessError) and exc.output:
                detail += "\n" + exc.output[-1500:]
            checks[name] = {"ok": False, "detail": detail}
        else:
            checks[name] = {"ok": True, "detail": detail}
        print("OK" if checks[name]["ok"] else "FAIL", name, detail, flush=True)

    def version(tool):
        path = shutil.which(tool)
        if not path:
            raise ValueError(f"找不到 {tool!r}，检查 PATH 或对应环境变量")
        banner = command(path, "--version").splitlines()
        if not banner:
            raise ValueError(f"{path} --version 无输出")
        return f"{path} ({banner[0]})"

    def python_version():
        if sys.version_info < (3, 10):
            raise ValueError("需要 Python >= 3.10")
        return f"{sys.executable} ({sys.version.split()[0]})"

    verilator = os.environ.get("VERILATOR", "verilator")
    cc = os.environ.get("RISCV_CC", "riscv64-unknown-elf-gcc")

    def binutil(name):
        tool = os.environ.get("RISCV_OBJCOPY") if name == "objcopy" else None
        return tool or command(cc, "-print-prog-name=" + name)

    def firmware():
        source = folder / "probe.c"
        source.write_text("#include <math.h>\nvolatile float x;\n"
                          "void guest_main(void) { x = expf(x); }\n")
        # Use the same linker script, ABI, libraries and objcopy as the guest.
        elf, image = build(folder, source)
        if not image.stat().st_size or "guest_main" not in command(binutil("nm"), elf):
            raise ValueError("无固件或缺少 guest_main")
        return f"RV32IM/ILP32 libm + newlib + libnosys, {image.stat().st_size} bytes"

    def rtl():
        source = folder / "probe.sv"
        source.write_text("module probe(input logic a, output logic b); assign b=a; endmodule\n")
        bench = folder / "probe.cpp"
        bench.write_text('#include "Vprobe.h"\nint main(){Vprobe p; p.a=1; p.eval(); return !p.b;}\n')
        obj = folder / "obj"
        command(verilator, "--cc", "--exe", "--build", "--Mdir", obj, source, bench)
        command(obj / "Vprobe")
        return "Verilator + make + C++"

    check("PYTHON", python_version)
    check("make", lambda: version("make"))
    check("CXX", lambda: version(os.environ.get("CXX", "c++")))
    check("VERILATOR", lambda: version(verilator))
    check("RISCV_CC", lambda: version(cc))
    check("RISCV_OBJCOPY", lambda: version(binutil("objcopy")))
    check("nm", lambda: version(binutil("nm")))
    if all(checks[k]["ok"] for k in ("RISCV_CC", "RISCV_OBJCOPY", "nm")):
        check("firmware", firmware)
    if all(checks[k]["ok"] for k in ("VERILATOR", "make", "CXX")):
        check("rtl", rtl)
    return checks


def main():
    with tempfile.TemporaryDirectory() as tmp:
        checks = probe(Path(tmp).resolve())
    ok = all(row["ok"] for row in checks.values())
    report = ROOT / "build/lab27/doctor.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps({"ok": ok, "checks": checks}, ensure_ascii=False, indent=2) + "\n")
    print(report)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
