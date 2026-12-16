import subprocess

from studio import ROOT, lab, source


def build(out, rom=None, fold=False, fold_path=None):
    out.mkdir(parents=True, exist_ok=True)
    rtl = ROOT / "hardware/rtl"
    args = [
        "verilator",
        "--cc",
        "--exe",
        "--build",
        "--timescale",
        "1ns/1ps",
        "-DAIM_STREAM_SOC",
        "-DAIM_WORD_DMA",
        "--top-module",
        "generation_soc",
        "--Mdir",
        out,
        rtl / "generation_soc.sv",
        rtl / "projection_mmio.sv",
        ROOT / "hardware/ip/picorv32/picorv32.v",
        lab(3) / "soc_tb.cpp",
    ]
    if fold:
        path = out / "projection_stream.sv"
        path.write_text(
            (fold_path or source(28))
            .read_text()
            .replace("projection_fold", "projection_stream")
        )
        args.extend(["-Wno-UNSIGNED", path])
    else:
        args.extend([rtl / "mac_int8.sv", rtl / "projection_stream.sv"])
    if rom:
        args.extend(["-DAIM_GELU_ROM", rom])
    subprocess.run(args, check=True)
    return out / "Vgeneration_soc"
