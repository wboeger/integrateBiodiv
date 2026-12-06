# arquitetura.md: 10.7 Portal
# Linha de comando do portal. Ciclo mensal (scripts/ciclo_portal.sh):
#   1. exportar-respostas  (antes do pipeline: as respostas do portal entram em dados/sistema/respostas.csv)
#   2. pipeline R          (tar_make: recs -> portal_rodada em output/portal/AAAA-MM/)
#   3. importar-rodada     (o painel passa a mostrar a rodada nova)
#   4. enviar-resumos      (só para quem escolheu e-mail, quando a periodicidade vence)
import argparse
import csv
import sys
from pathlib import Path

from sqlalchemy import select

from . import envios, servicos
from .config import Config
from .db import Usuario, criar_sessao


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m portal", description="Portal dos curadores e coordenadores do CTFB")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sv = sub.add_parser("servir", help="roda o portal localmente (desenvolvimento/experimento)")
    sv.add_argument("--porta", type=int, default=8000)
    sv.add_argument("--host", default="127.0.0.1")
    ir = sub.add_parser("importar-rodada", help="importa output/portal/AAAA-MM (padrão: a mais recente)")
    ir.add_argument("pasta", nargs="?")
    er = sub.add_parser("exportar-respostas", help="acrescenta as respostas novas a dados/sistema/respostas.csv")
    er.add_argument("--arquivo")
    ef = sub.add_parser("exportar-fontes", help="IPTs aprovados no portal que a rodada ainda não lê")
    ef.add_argument("--arquivo", default="dados/portal/ipts_cadastrados_portal.csv")
    cv = sub.add_parser("convidar", help="convite único para a lista do piloto (sem --enviar só lista)")
    cv.add_argument("--enviar", action="store_true")
    sub.add_parser("enviar-resumos", help="resumos por e-mail para quem escolheu e cuja periodicidade venceu")
    es = sub.add_parser("estatisticas", help="taxas de resposta e de aceitação (CSV), para o artigo")
    es.add_argument("--arquivo", default="output/tabelas/portal_respostas.csv")
    ad = sub.add_parser("admin", help="dá papel de administração a um e-mail")
    ad.add_argument("email")
    a = ap.parse_args(argv)

    cfg = Config.do_ambiente()
    if a.cmd == "servir":
        from .app import criar_app
        cfg.mostrar_link_dev = cfg.mostrar_link_dev or cfg.email_modo != "smtp"
        criar_app(cfg).run(host=a.host, port=a.porta, debug=False)
        return 0
    s = criar_sessao(cfg.database_url)()
    if a.cmd == "importar-rodada":
        pasta = Path(a.pasta) if a.pasta else max((p for p in Path(cfg.dir_rodadas).glob("????-??") if (p / "rodada.json").exists()),
                                                   default=None)
        if pasta is None:
            print(f"Nenhuma rodada em {cfg.dir_rodadas}. Rode antes: Rscript -e 'targets::tar_make(portal_rodada)'", file=sys.stderr)
            return 1
        r = servicos.importar_rodada(s, pasta, cfg.dir_destinatarios)
        print(f"Rodada {r.id} importada: {r.n_itens} recomendações.")
    elif a.cmd == "exportar-respostas":
        arq = a.arquivo or str(Path(cfg.dir_sistema) / "respostas.csv")
        print(f"{servicos.exportar_respostas(s, arq)} respostas novas acrescentadas a {arq}.")
    elif a.cmd == "exportar-fontes":
        print(f"{servicos.exportar_fontes_novas(s, a.arquivo)} IPTs novos em {a.arquivo} (conferir antes de ipt_sources.csv).")
    elif a.cmd == "convidar":
        feitos = envios.convidar(cfg, s, enviar=a.enviar)
        verbo = "Convites gerados" if a.enviar else "Seriam convidados (use --enviar)"
        print(f"{verbo}: {len(feitos)}" + ("".join(f"\n  {e}" for e in feitos)))
        if a.enviar and cfg.email_modo == "arquivo":
            print(f"Arquivos .eml em {cfg.dir_caixa_saida}/convite/ para revisão.")
    elif a.cmd == "enviar-resumos":
        feitos = envios.enviar_resumos(cfg, s)
        print(f"Resumos gerados: {len(feitos)}" + ("".join(f"\n  {e}" for e in feitos)))
    elif a.cmd == "estatisticas":
        est = servicos.estatisticas(s)
        Path(a.arquivo).parent.mkdir(parents=True, exist_ok=True)
        with open(a.arquivo, "w", newline="", encoding="utf-8") as f:
            if est:
                w = csv.DictWriter(f, fieldnames=list(est[0]))
                w.writeheader()
                w.writerows(est)
        print(f"{len(est)} linhas em {a.arquivo}.")
    elif a.cmd == "admin":
        email = servicos.normaliza_email(a.email)
        u = s.scalars(select(Usuario).where(Usuario.email == email)).first() or Usuario(email=email)
        u.admin = True
        s.add(u)
        s.commit()
        print(f"{email} agora administra o portal.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
