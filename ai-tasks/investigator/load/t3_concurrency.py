"""T3 against the running app (HTTP). Usage: python t3_concurrency.py <base_url> <data_dir> <run#>"""

import asyncio
import json
import sys
from pathlib import Path

import httpx

BASE, DATA, RUN = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
H = {"Origin": BASE}


async def main() -> int:
    ok = True
    async with httpx.AsyncClient(base_url=BASE, timeout=60) as c:
        models = [f"m-{RUN}-{i}" for i in range(50)]
        rs = await asyncio.gather(
            *(c.put("/api/config/providers/openai", json={"model": m}, headers=H) for m in models)
        )
        codes = sorted({r.status_code for r in rs})
        doc = json.loads((DATA / "settings.json").read_text(encoding="utf-8"))
        model = doc["providers"]["openai"]["model"]
        tmp = [p.name for p in DATA.iterdir() if ".tmp" in p.name]  # noqa: ASYNC240 - test script
        s_ok = codes == [200] and model in models and not tmp
        ok &= s_ok
        print(
            f"run {RUN} settings: 50 PUT codes={codes} final model={model} "
            f"in-set={model in models} tmp={tmp} -> {'OK' if s_ok else 'FAIL'}"
        )

        rs = await asyncio.gather(
            *(c.post("/analyses", json={"text": f"Articulo de prueba {i}."}, headers=H) for i in range(10))
        )
        codes = [r.status_code for r in rs]
        a, b = codes.count(202), codes.count(429)
        c_ok = a == 2 and b == 8
        ok &= c_ok
        print(
            f"run {RUN} cap: 10 POST -> 202x{a} 429x{b} "
            f"other={[x for x in codes if x not in (202, 429)]} -> {'OK' if c_ok else 'FAIL'}"
        )
    return 0 if ok else 1


sys.exit(asyncio.run(main()))
