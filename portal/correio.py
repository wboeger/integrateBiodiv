# arquitetura.md: 10.7 Portal
# Envio de e-mail configurável: "arquivo" grava .eml na caixa de saída para revisão (padrão do piloto, nada sai
# sozinho), "smtp" envia de fato (servidor), "console" só registra no log (desenvolvimento).
from __future__ import annotations

import logging
import re
import smtplib
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

from .config import Config
from .db import Envio

log = logging.getLogger("portal.correio")


def montar(cfg: Config, para: str, assunto: str, texto: str, anexos: list[tuple[str, bytes, str]] | None = None) -> EmailMessage:
    m = EmailMessage()
    m["From"] = cfg.email_remetente
    m["To"] = para
    m["Subject"] = assunto
    m["Date"] = formatdate(localtime=True)
    m["Message-ID"] = make_msgid()
    m.set_content(texto)
    for nome, dados, mime in anexos or []:
        principal, _, sub = mime.partition("/")
        m.add_attachment(dados, maintype=principal, subtype=sub, filename=nome)
    return m


def enviar(cfg: Config, sessao, m: EmailMessage, tipo: str) -> str:
    para = str(m["To"])
    if cfg.email_modo == "smtp":
        with smtplib.SMTP(cfg.smtp_host, cfg.smtp_porta, timeout=30) as srv:
            if cfg.smtp_tls:
                srv.starttls()
            if cfg.smtp_usuario:
                srv.login(cfg.smtp_usuario, cfg.smtp_senha)
            srv.send_message(m)
        destino = "smtp"
    elif cfg.email_modo == "console":
        log.warning("E-mail (%s) para %s: %s\n%s", tipo, para, m["Subject"], m.get_body(("plain",)).get_content())
        destino = "console"
    else:
        pasta = Path(cfg.dir_caixa_saida) / tipo
        pasta.mkdir(parents=True, exist_ok=True)
        nome = re.sub(r"[^a-z0-9]+", "_", para.lower()) + "_" + m["Message-ID"].strip("<>").split("@")[0][-10:] + ".eml"
        arq = pasta / nome
        arq.write_bytes(bytes(m))
        destino = str(arq)
    if sessao is not None:
        sessao.add(Envio(email=para, tipo=tipo, destino=destino))
        sessao.commit()
    return destino
