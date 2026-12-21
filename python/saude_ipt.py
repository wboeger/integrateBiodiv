"""arquitetura.md: 8. Saúde das instâncias IPT e dos recursos analisados (bloco D).

Roda a verificação pública de vendor/biodiversityDataSkills/ipt/scripts/ipt_health.py (somente leitura,
sem credenciais) em cada instância IPT que publica uma coleção do universo e guarda os achados dos
recursos analisados.

Uso: python saude_ipt.py <biodiversidade.duckdb> <universo.parquet> <saida_dir>
"""
import concurrent.futures
import json
import re
import subprocess
import sys
from pathlib import Path

import duckdb
import pandas as pd

SCRIPT = Path(__file__).resolve().parent.parent / "vendor" / "biodiversityDataSkills" / "ipt" / "scripts" / "ipt_health.py"
TIMEOUT_HOST = 120   # 2 min por instância IPT (evita travar 1h em servidor que não responde)
WORKERS = 8


def check_one(base, recursos):
    try:
        p = subprocess.run(
            [sys.executable, str(SCRIPT), "check", base, "--json"],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_HOST,
        )
    except subprocess.TimeoutExpired:
        return dict(base=base, versao=None, erro=f"timeout (>{TIMEOUT_HOST}s)"), []
    except Exception as exc:
        return dict(base=base, versao=None, erro=str(exc)[:200]), []

    try:
        j = json.loads(p.stdout)
    except json.JSONDecodeError:
        return dict(base=base, versao=None, erro=(p.stderr or p.stdout)[:200]), []

    inst_row = dict(base=base, versao=j.get("ipt_version"), erro="")
    linhas = []
    for f in j.get("findings", []):
        sn = f.get("resource")
        linhas.append(
            dict(
                base=base,
                recurso=sn,
                colecao=recursos.get((base, sn)) if sn else None,
                id=f["id"],
                severidade=f["severity"],
                mensagem=f["message"],
            )
        )
    return inst_row, linhas


def main(db, universo, saida):
    con = duckdb.connect(db, read_only=True)
    r = con.execute(f"""SELECT source, arg_max("dwcaUrl", "startedAt") FROM ingest_runs
        WHERE status = 'success' AND "dwcaUrl" IS NOT NULL AND source IN (SELECT DISTINCT colecao FROM read_parquet('{universo}'))
        GROUP BY source""").fetchall()
    con.close()
    recursos = {}
    for fonte, url in r:
        m = re.match(r"(.*)/archive\.do\?r=([^&]+)", url)
        if m:
            recursos[(m.group(1).rstrip("/"), m.group(2))] = fonte

    bases = sorted({b for b, _ in recursos})
    print(f"Verificando {len(bases)} instâncias IPT ({WORKERS} workers, timeout {TIMEOUT_HOST}s/host)...", flush=True)
    linhas, inst = [], []
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = {ex.submit(check_one, b, recursos): b for b in bases}
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            b = futs[fut]
            inst_row, found = fut.result()
            inst.append(inst_row)
            linhas.extend(found)
            done += 1
            if done % 10 == 0 or done == len(bases):
                print(f"  {done}/{len(bases)} instâncias ({b})", flush=True)

    d = pd.DataFrame(linhas, columns=["base", "recurso", "colecao", "id", "severidade", "mensagem"])
    d.to_csv(Path(saida) / "ipt_saude_achados.csv", index=False)
    pd.DataFrame(inst, columns=["base", "versao", "erro"]).sort_values("base").to_csv(
        Path(saida) / "ipt_saude_instancias.csv", index=False
    )
    n_err = sum(1 for x in inst if x["erro"])
    print(f"{len(d)} achados em {len(bases)} instâncias ({n_err} com erro/timeout)", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
