"""Reading and writing speed of the answer model on the wired iPhone, cold start against cold start.

    python3 scripts/phone_speed.py OUTDIR NAME...        names from CONFIGS, in the order given; a name may be repeated

Each run differs from "base" in ONE thing. It starts after REST seconds, with the battery at COLD degrees or less, in a
new app process, and keeps the battery temperature (read over USB) before, during and after. Needs scripts/phone_pdf_bench_build.sh first."""
import json
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

UDID, HERE = "00008140-001C65E23C69801C", Path(__file__).parent
COLD, REST, MAX_WAIT = 32.0, 240, 1800  # C, s, s. First pass 196-200 tokens/s from 30.3-30.7 C; check it stays so
LLM = "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
FEW = ["bench"] * 4
CONFIGS = {  # name: (load options, other models in memory, steps)
    "base": ({}, [], FEW),
    "ubatch256": ({"n_ubatch": 256}, [], FEW),
    "ubatch1024": ({"n_ubatch": 1024}, [], FEW),
    "locked": ({"use_mlock": True}, [], FEW),
    "copied": ({"use_mmap": False}, [], FEW),
    "three_models": ({}, ["embeddinggemma-2-Q8_0.gguf", "bge-reranker-v2-m3-Q8_0.gguf"], FEW),
    "heat": ({}, [], ["bench"] * 16 + [180] + ["bench"] * 2),  # does rest bring the speed back in the same process?
}


def battery() -> float:
    for _ in range(12):  # the cable may be out for a moment
        r = subprocess.run(["uvx", "pymobiledevice3", "diagnostics", "battery", "single", "--udid", UDID],
                           capture_output=True, text=True, check=False)
        if found := re.findall(r'^    "Temperature": (\d+)', r.stdout, re.MULTILINE):
            return int(found[0]) / 100
        time.sleep(10)
    sys.exit("the iPhone has not answered over USB for 2 minutes")


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    temps: list = []
    for name in sys.argv[2:]:
        load, also, steps = CONFIGS[name]
        if temps:
            time.sleep(REST)  # the battery lags behind the chip, so its temperature alone is not enough
        waited = time.time()
        while (t := battery()) > COLD:
            if time.time() - waited > MAX_WAIT:
                sys.exit(f"{name}: still {t:.1f} C after {MAX_WAIT // 60} minutes, not started")
            time.sleep(20)
        n = len(list(out.glob(f"{name}.*.json"))) + 1
        src, dst = out / f"in_{name}.json", out / f"{name}.{n}.json"
        src.write_text(json.dumps({"runId": str(uuid.uuid4()), "llm": LLM, "items": [], "chunks": [],
                                   "speed": {"load": load, "alsoLoad": also, "read": 1000, "write": 32, "steps": steps}}))
        temps, start = [(0, t)], time.time()
        p = subprocess.Popen([HERE / "phone_pdf_bench.sh", "run", src, dst], stdout=subprocess.DEVNULL)
        while p.poll() is None:
            time.sleep(5)
            temps.append((round(time.time() - start), battery()))
        r = json.loads(dst.read_text()) if dst.exists() else {"items": [], "step": "nothing came back"}
        r["config"], r["batteryC"] = name, temps
        dst.write_text(json.dumps(r))
        print(f"{name}.{n} {r['step']} {temps[0][1]:.1f}->{temps[-1][1]:.1f}C read",
              [round(i["speedPp"]) for i in r["items"]], "write", [round(i["speedTg"], 1) for i in r["items"]], flush=True)


main()
