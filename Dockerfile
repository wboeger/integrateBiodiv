# Portal dos curadores e coordenadores (arquitetura.md, etapa 10.7). Só o portal: o pipeline (R) roda à parte
# e entrega as rodadas em output/portal/, montado como volume.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements-portal.txt .
RUN pip install --no-cache-dir -r requirements-portal.txt
COPY portal/ portal/
COPY python/planilhas/ python/planilhas/
COPY docs/manual_usuario.md docs/user_manual.md docs/
RUN useradd --create-home portal && mkdir -p /dados && chown portal /dados
USER portal
ENV DATABASE_URL=sqlite:////dados/portal.db \
    PORTAL_DIR_RODADAS=/rodadas \
    PORTAL_DIR_DESTINATARIOS=/destinatarios \
    SISTEMA_DIR=/sistema \
    PORTAL_CAIXA_SAIDA=/dados/caixa_saida \
    PORTAL_ARQUIVO_CHAVE=/dados/chave_secreta
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/saude')" || exit 1
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "--access-logfile", "-", "portal.app:criar_app()"]
