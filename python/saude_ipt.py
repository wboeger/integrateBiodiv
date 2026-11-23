"""arquitetura.md: 8. Saúde das instâncias IPT e dos recursos analisados (bloco D).

Roda a verificação pública de vendor/biodiversityDataSkills/ipt/scripts/ipt_health.py (somente leitura,
sem credenciais) em cada instância IPT que publica uma coleção do universo e guarda os achados dos
recursos analisados.

Uso: python saude_ipt.py <biodiversidade.duckdb> <universo.parquet> <saida_dir>
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import duckdb
import pandas as pd

SCRIPT = Path(__file__).resolve().parent.parent / "vendor" / "biodiversityDataSkills" / "ipt" / "scripts" / "ipt_health.py"


def main(db, universo, saida):
    con = duckdb.connect(db, read_only=True)
    r = con.execute(f"""SELECT source, arg_max("dwcaUrl", "startedAt") FROM ingest_runs
        WHERE status = 'success' AND "dwcaUrl" IS NOT NULL AND source IN (SELECT DISTINCT colecao FROM read_parquet('{universo}'))
        GROUP BY source""").fetchall()
    recursos = {}
    for fonte, url in r:
        m = re.match(r"(.*)/archive\.do\?r=([^&]+)", url)
        if m:
            recursos[(m.group(1).rstrip("/"), m.group(2))] = fonte
    linhas, inst = [], []
    for base in sorted({b for b, _ in recursos}):
        print(base, flush=True)
        p = subprocess.run([sys.executable, str(SCRIPT), "check", base, "--json"], capture_output=True, text=True, timeout=3600)
        try:
            j = json.loads(p.stdout)
        except json.JSONDecodeError:
            inst.append(dict(base=base, versao=None, erro=(p.stderr or p.stdout)[:200]))
            continue
        inst.append(dict(base=base, versao=j.get("ipt_version"), erro=""))
        for f in j.get("findings", []):
            sn = f.get("resource")
            linhas.append(dict(base=base, recurso=sn, colecao=recursos.get((base, sn)) if sn else None,
                               id=f["id"], severidade=f["severity"], mensagem=f["message"]))
    d = pd.DataFrame(linhas)
    d.to_csv(Path(saida) / "ipt_saude_achados.csv", index=False)
    pd.DataFrame(inst).to_csv(Path(saida) / "ipt_saude_instancias.csv", index=False)
    print(len(d), "achados")


if __name__ == "__main__":
    main(*sys.argv[1:4])
