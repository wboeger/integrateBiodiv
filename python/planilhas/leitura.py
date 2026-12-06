# arquitetura.md: Entrada por planilha (coleções sem IPT)
# Leitura segura de planilhas enviadas por curadores: xlsx (openpyxl, read_only + data_only: nenhuma fórmula é
# avaliada), xls (xlrd) e csv (codificação utf-8 ou latin-1; separador ; , ou tabulação). Recusa arquivos com macro
# (.xlsm e xlsx com vbaProject.bin), limita tamanho, linhas, colunas e o volume descompactado (zip bomb).
# Cada aba não vazia é um conjunto de dados; a linha de cabeçalho é detectada.
from __future__ import annotations

import csv
import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

LIMITE_BYTES = 20 * 1024 * 1024
LIMITE_DESCOMPACTADO = 300 * 1024 * 1024
LIMITE_LINHAS = 100_000
LIMITE_COLUNAS = 300
EXTENSOES = {".xlsx", ".xls", ".csv"}


class PlanilhaInvalida(ValueError):
    pass


@dataclass
class Aba:
    nome: str
    cabecalho: list[str]
    linhas: list[list]                 # valores já alinhados ao cabeçalho
    numeros_linha: list[int]           # número da linha na planilha original (1 = primeira)
    linha_cabecalho: int
    truncada: bool = False
    avisos: list[str] = field(default_factory=list)

    @property
    def n_linhas(self) -> int:
        return len(self.linhas)


def _vazio(v) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


_NUM = re.compile(r"^[-+]?\d+([.,]\d+)?$")


def _eh_texto(v) -> bool:
    """Célula com cara de rótulo (texto não numérico, não data)."""
    if not isinstance(v, str) or not v.strip():
        return False
    s = v.strip()
    return not _NUM.match(s) and not re.match(r"^\d{1,4}[/-]\d{1,2}([/-]\d{1,4})?$", s)


def detectar_cabecalho(linhas: list[list], max_busca: int = 20) -> int:
    """Índice (0-based) da linha de cabeçalho entre as primeiras linhas não vazias."""
    cand = [(i, l) for i, l in enumerate(linhas[:max_busca]) if any(not _vazio(v) for v in l)]
    if not cand:
        return 0
    max_cheias = max(sum(not _vazio(v) for v in l) for _, l in cand)
    for i, l in cand:
        cheias = sum(not _vazio(v) for v in l)
        texto = sum(_eh_texto(v) for v in l)
        if texto >= max(2, 0.5 * max_cheias) and texto / max(cheias, 1) >= 0.7 and i + 1 < len(linhas):
            return i
    return cand[0][0]


def _montar_aba(nome: str, brutas: list[list], truncada: bool) -> Aba | None:
    # número original da linha antes de descartar as vazias
    numeradas = [(i + 1, l) for i, l in enumerate(brutas)]
    numeradas = [(n, l) for n, l in numeradas if any(not _vazio(v) for v in l)]
    if not numeradas:
        return None
    ncol = max(len(l) for _, l in numeradas)
    if ncol > LIMITE_COLUNAS:
        raise PlanilhaInvalida(f"A aba '{nome}' tem {ncol} colunas (limite {LIMITE_COLUNAS}).")
    linhas = [list(l) + [None] * (ncol - len(l)) for _, l in numeradas]
    h = detectar_cabecalho(linhas)
    cab_bruto = linhas[h]
    dados = linhas[h + 1:]
    nums = [n for n, _ in numeradas[h + 1:]]
    if not dados:
        return None
    # colunas sem cabeçalho e sem dados saem; sem cabeçalho e com dados recebem nome
    manter, cab = [], []
    for j in range(ncol):
        tem_dado = any(not _vazio(l[j]) for l in dados)
        nome_col = "" if _vazio(cab_bruto[j]) else str(cab_bruto[j]).strip()
        if not nome_col and not tem_dado:
            continue
        manter.append(j)
        cab.append(nome_col or f"coluna_{j + 1}")
    dados = [[l[j] for j in manter] for l in dados]
    aba = Aba(nome=nome, cabecalho=cab, linhas=dados, numeros_linha=nums, linha_cabecalho=numeradas[h][0],
              truncada=truncada)
    if truncada:
        aba.avisos.append(f"A aba tem mais de {LIMITE_LINHAS} linhas; só as primeiras foram lidas.")
    return aba


def _checar_xlsx(dados: bytes) -> None:
    if not zipfile.is_zipfile(io.BytesIO(dados)):
        raise PlanilhaInvalida("O arquivo .xlsx não é um pacote Office válido.")
    with zipfile.ZipFile(io.BytesIO(dados)) as z:
        nomes = z.namelist()
        if any(n.lower().endswith("vbaproject.bin") for n in nomes):
            raise PlanilhaInvalida("O arquivo contém macros (VBA). Salve como .xlsx sem macros e envie de novo.")
        if sum(i.file_size for i in z.infolist()) > LIMITE_DESCOMPACTADO:
            raise PlanilhaInvalida("O arquivo descompactado é grande demais.")


def _ler_xlsx(dados: bytes) -> list[tuple[str, list[list], bool]]:
    from openpyxl import load_workbook
    _checar_xlsx(dados)
    wb = load_workbook(io.BytesIO(dados), read_only=True, data_only=True, keep_links=False)
    out = []
    try:
        for ws in wb.worksheets:
            linhas, trunc = [], False
            for i, l in enumerate(ws.iter_rows(values_only=True)):
                if i > LIMITE_LINHAS + 20:
                    trunc = True
                    break
                linhas.append(list(l))
            out.append((ws.title, linhas, trunc))
    finally:
        wb.close()
    return out


def _ler_xls(dados: bytes) -> list[tuple[str, list[list], bool]]:
    import xlrd
    wb = xlrd.open_workbook(file_contents=dados, on_demand=True)
    out = []
    try:
        for k in range(wb.nsheets):
            sh = wb.sheet_by_index(k)
            n = min(sh.nrows, LIMITE_LINHAS + 21)
            linhas = []
            for i in range(n):
                l = []
                for c in sh.row(i):
                    if c.ctype == xlrd.XL_CELL_DATE:
                        try:
                            l.append(xlrd.xldate.xldate_as_datetime(c.value, wb.datemode))
                        except Exception:
                            l.append(c.value)
                    elif c.ctype == xlrd.XL_CELL_BOOLEAN:
                        l.append(bool(c.value))
                    elif c.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK, xlrd.XL_CELL_ERROR):
                        l.append(None)
                    else:
                        l.append(c.value)
                linhas.append(l)
            out.append((sh.name, linhas, sh.nrows > n))
            wb.unload_sheet(k)
    finally:
        wb.release_resources()
    return out


def decodificar(dados: bytes) -> tuple[str, str]:
    for cod in ("utf-8-sig", "latin-1"):
        try:
            return dados.decode(cod), cod.replace("-sig", "")
        except UnicodeDecodeError:
            continue
    raise PlanilhaInvalida("Codificação do CSV não reconhecida.")  # latin-1 nunca falha; só por segurança


def separador(texto: str) -> str:
    amostra = "\n".join(texto.splitlines()[:50])
    try:
        return csv.Sniffer().sniff(amostra, delimiters=";,\t").delimiter
    except csv.Error:
        cont = {d: sum(l.count(d) for l in amostra.splitlines()) for d in (";", ",", "\t")}
        return max(cont, key=cont.get)


def _ler_csv(dados: bytes) -> list[tuple[str, list[list], bool]]:
    texto, _ = decodificar(dados)
    sep = separador(texto)
    linhas, trunc = [], False
    for i, l in enumerate(csv.reader(io.StringIO(texto), delimiter=sep)):
        if i > LIMITE_LINHAS + 20:
            trunc = True
            break
        linhas.append([v if v.strip() else None for v in l])
    return [("csv", linhas, trunc)]


def ler_planilha(caminho: str | Path, nome_original: str | None = None) -> tuple[list[Aba], list[str]]:
    """Lê o arquivo e devolve (abas com dados, nomes das abas ignoradas por estarem vazias)."""
    caminho = Path(caminho)
    ext = Path(nome_original or caminho.name).suffix.lower()
    if ext in {".xlsm", ".xltm", ".xlsb", ".xlam"}:
        raise PlanilhaInvalida("Arquivos com macro não são aceitos. Salve como .xlsx e envie de novo.")
    if ext not in EXTENSOES:
        raise PlanilhaInvalida(f"Formato {ext or '(sem extensão)'} não aceito. Use .xlsx, .xls ou .csv.")
    tam = caminho.stat().st_size
    if tam > LIMITE_BYTES:
        raise PlanilhaInvalida(f"Arquivo com {tam / 1e6:.1f} MB (limite {LIMITE_BYTES / 1e6:.0f} MB).")
    dados = caminho.read_bytes()
    try:
        brutas = {".xlsx": _ler_xlsx, ".xls": _ler_xls, ".csv": _ler_csv}[ext](dados)
    except PlanilhaInvalida:
        raise
    except Exception as e:  # arquivo corrompido ou de outro formato com a extensão trocada
        raise PlanilhaInvalida(f"Não foi possível ler o arquivo como {ext}: {e}") from e
    abas, vazias = [], []
    for nome, linhas, trunc in brutas:
        a = _montar_aba(nome, linhas[:LIMITE_LINHAS + 21], trunc)
        if a is None:
            vazias.append(nome)
        else:
            a.linhas = a.linhas[:LIMITE_LINHAS]
            a.numeros_linha = a.numeros_linha[:LIMITE_LINHAS]
            abas.append(a)
    return abas, vazias


def texto_celula(v) -> str:
    """Valor da célula como texto estável (1.0 -> '1'; datas em ISO)."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    if isinstance(v, datetime):
        return v.date().isoformat() if (v.hour, v.minute, v.second) == (0, 0, 0) else v.isoformat(sep=" ")
    if isinstance(v, date):
        return v.isoformat()
    return str(v).replace(" ", " ").strip()
