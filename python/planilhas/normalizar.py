# arquitetura.md: Entrada por planilha (coleções sem IPT) -> tabela Darwin Core
# Aplica o mapeamento confirmado: uma ocorrência por linha (modo espécime) ou uma por parasito confirmado em cada
# linha (modo hospedeiro-amostra; o hospedeiro vai só para associatedTaxa). Normaliza catalogNumber, cria um
# occurrenceID sintético, lê datas e coordenadas, e declara basisOfRecord = PreservedSpecimen e kingdom = Animalia.
# Tudo o que foi transformado, recusado ou não lido vai para o relatório de mapeamento.
from __future__ import annotations

import re
from collections import Counter, defaultdict
from urllib.parse import quote

from . import coordenadas as co
from . import detectores as dt
from .leitura import Aba, texto_celula
from .parasitas import nomes_da_linha
from .vocabulario import PAISES, PRESERVACAO, UF_POR_NOME, UFS, normaliza

LIMITACOES = [
    "Estes dados não estão publicados no GBIF: não foram conferidos lá, e os vouchers não têm link do GBIF.",
    "Alguns valores foram transformados (datas, coordenadas, UF, número de tombo); a lista está neste relatório.",
    "O mapeamento das colunas para o Darwin Core pode estar errado; confira a tabela de mapeamento.",
    "A planilha não tem metadados (EML) nem licença de uso; os dados servem só para gerar sugestões.",
    "As sugestões valem para a versão da planilha enviada; um novo envio substitui esta versão.",
]

ROTULOS = {
    "COL-01": "Nome válido do CTFB", "COL-02": "Nome ambíguo", "COL-03": "Grafia do nome", "COL-04": "Nome ausente do CTFB",
    "COL-05": "País x coordenada", "COL-06": "Georreferência", "COL-07": "UF fora do CTFB", "COL-08": "Coordenadas verbatim",
    "COL-09": "Darwin Core", "COL-10": "Publicação no IPT", "COL-11": "Outlier da espécie", "CTFB-01": "Inclusão de espécie",
    "CTFB-02": "Ampliação de UF", "CTFB-03": "Distribuição ausente", "CTFB-04": "Sinonímia pouco adotada",
    "CTFB-05": "Lacunas de acervo", "CTFB-07": "Discordâncias de curadores", "CTFB-08": "Bacia hidrográfica",
    "CTFB-09": "Hábitat marinho", "CTFB-10": "Material-tipo publicado", "CTFB-11": "Domínio biogeográfico marinho",
}

COLUNAS_BASE = [
    "occurrenceID", "catalogNumber", "otherCatalogNumbers", "institutionCode", "collectionCode", "datasetName",
    "basisOfRecord", "occurrenceStatus", "kingdom", "phylum", "class", "order", "family", "genus", "specificEpithet",
    "infraspecificEpithet", "scientificName", "scientificNameAuthorship", "taxonRank", "identificationQualifier",
    "identifiedBy", "dateIdentified", "typeStatus", "recordedBy", "recordNumber", "fieldNumber", "eventDate", "year",
    "verbatimEventDate", "samplingProtocol", "habitat", "country", "countryCode", "stateProvince", "municipality",
    "locality", "waterBody", "decimalLatitude", "decimalLongitude", "geodeticDatum", "verbatimLatitude",
    "verbatimLongitude", "verbatimCoordinates", "verbatimCoordinateSystem", "verbatimSRS", "preparations",
    "individualCount", "associatedTaxa", "occurrenceRemarks", "linha_planilha",
]
SUFIXO_SUPERIOR = ("idae", "inae", "oidea", "ini", "formes", "oda", "ida", "acea", "aceae")


class PerguntasPendentes(ValueError):
    def __init__(self, ids):
        super().__init__("Ainda há perguntas sem resposta: " + ", ".join(ids))
        self.ids = ids


def slug(x: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", normaliza(x)).strip("-") or "sem-nome"


def normaliza_catalogo(v) -> str | None:
    t = texto_celula(v)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"^(\d+)\.0+$", r"\1", t)
    return t or None


def _uf_txt(v) -> str | None:
    t = texto_celula(v).strip()
    if not t:
        return None
    if t.upper() in UFS:
        return UFS[t.upper()]
    k = UF_POR_NOME.get(normaliza(t))
    return UFS[k] if k else t


_NOMES_UF = sorted(UFS.values(), key=len, reverse=True)


def pais_uf_no_texto(v) -> tuple[str | None, str | None]:
    """(código do país, nome da UF) citados no texto de uma localidade. A UF implica Brasil."""
    t = texto_celula(v)
    if not t:
        return None, None
    uf = None
    for nome in _NOMES_UF:  # com acento (evita "para" -> Pará)
        if re.search(rf"(?<![\wÀ-ÿ]){re.escape(nome)}(?![\wÀ-ÿ])", t, re.I):
            uf = nome
            break
    if uf is None:
        for m in re.finditer(r"(?:^|[\s,;/()\-–])([A-Z]{2})(?=$|[\s,;/()\-–.])", t):
            if m.group(1) in UFS:
                uf = UFS[m.group(1)]
                break
    pais = None
    nt = f" {normaliza(t)} "
    for k, cod in PAISES.items():
        if len(k) >= 4 and f" {k} " in nt:
            pais = cod
            break
    if uf and not pais:
        pais = "BR"
    return pais, uf


def pendentes(proposta: dict) -> list[str]:
    return [p["id"] for p in proposta.get("perguntas", [])]


def _nome(sci, gen, ep) -> tuple[str | None, str | None, str | None, str | None]:
    """(scientificName, genus, specificEpithet, taxonRank) a partir das colunas disponíveis."""
    sci = re.sub(r"\s+", " ", sci or "").strip() or None
    gen = re.sub(r"\s+", " ", gen or "").strip() or None
    ep = re.sub(r"\s+", " ", ep or "").strip() or None
    if ep and dt.eh_marcador(ep):
        ep = None
    if not sci and gen:
        sci = f"{gen} {ep}" if ep else gen
    if not sci:
        return None, gen, ep, None
    partes = sci.split()
    if len(partes) >= 2 and partes[1].lower().rstrip(".") in ("sp", "spp"):
        return partes[0], partes[0], None, "genus"
    if len(partes) >= 2 and re.fullmatch(r"[a-zë-]{2,}", partes[1]):
        return sci, gen or partes[0], ep or partes[1], "species"
    if len(partes) == 1:
        w = partes[0]
        if w.lower().endswith(("idae",)):
            return w, None, None, "family"
        if w.lower().endswith(("inae",)):
            return w, None, None, "subfamily"
        if w.lower().endswith(SUFIXO_SUPERIOR):
            return w, None, None, None
        return w, gen or w, None, "genus"
    return sci, gen or partes[0], ep, None


def aplicar(aba: Aba, proposta: dict, respostas: dict, arquivo: str = "") -> tuple[list[dict], dict]:
    """(registros Darwin Core, relatório de mapeamento). Exige todas as perguntas respondidas."""
    pend = pendentes(proposta)
    if pend:
        raise PerguntasPendentes(pend)
    modo = respostas["representa"]
    inst, colecao = respostas["instituicao"].strip(), respostas["colecao"].strip()
    hemis = "SW" if respostas.get("hemisferio") == "SW" else None
    usa_loc = str(respostas.get("pais_uf_da_localidade", "")).lower() in ("true", "sim", "s", "yes", "1")
    confirmados = {k: v for k, v in (respostas.get("nomes_parasitas") or {}).items()}
    utm = (respostas.get("utm") or "").strip() or None
    cols = [c for c in proposta["colunas"] if c["situacao"] in ("auto", "confirmado") and c["termo"]]
    por = defaultdict(list)
    for c in cols:
        por[c["termo"]].append(c["indice"])
    cab = aba.cabecalho
    ordem = {}
    for j in por.get("eventDate", []) + por.get("dateIdentified", []):
        o, inc = dt.ordem_datas([l[j] for l in aba.linhas])
        ordem[j] = (o, inc, any(isinstance(l[j], str) and re.match(r"^\d{1,2}[/.\-]\d{1,2}[/.\-]", l[j].strip() or "")
                                and (int(re.split(r"[/.\-]", l[j].strip())[0]) > 12 or int(re.split(r"[/.\-]", l[j].strip())[1]) > 12)
                                for l in aba.linhas))
    transf = Counter()
    rejeitadas, nao_lidas, datas_avisos = [], [], []
    n_coord_valor = n_coord_lidas = 0
    registros = []

    def val(l, termo, juntar=False):
        out = []
        for j in por.get(termo, []):
            v = l[j]
            if v is None or dt.eh_marcador(v) or dt.eh_ausencia(v):
                continue
            t = texto_celula(v)
            if t:
                out.append(t)
                if not juntar:
                    break
        return " | ".join(dict.fromkeys(out)) if out else None

    def bruto(l, termo):
        for j in por.get(termo, []):
            v = l[j]
            if v is not None and not dt.eh_marcador(v) and texto_celula(v):
                return j, v
        return None, None

    for l, nlin in zip(aba.linhas, aba.numeros_linha):
        if not any(l[j] is not None and texto_celula(l[j]) for c in cols for j in [c["indice"]]):
            continue
        r: dict = {"linha_planilha": nlin}
        # ---- identificador
        cat = None
        for j in por.get("catalogNumber", []):
            cat = normaliza_catalogo(l[j]) if not dt.eh_marcador(l[j]) else None
            if cat:
                if texto_celula(l[j]) != str(l[j]).strip():
                    transf["catalogNumber normalizado (ex.: 1.0 -> 1)"] += 1
                break
        occ_col = val(l, "occurrenceID")
        if not cat and not occ_col:
            rejeitadas.append({"linha": nlin, "motivo": "sem identificador (catalogNumber ou occurrenceID)"})
            continue
        r["catalogNumber"] = cat
        # ---- termos de texto simples (os que não têm tratamento próprio abaixo)
        especiais = {"catalogNumber", "occurrenceID", "eventDate", "year", "decimalLatitude", "decimalLongitude",
                     "verbatimLatitude", "verbatimLongitude", "verbatimCoordinates", "stateProvince", "country",
                     "preparations", "associatedTaxa", "scientificName", "genus", "specificEpithet",
                     "scientificNameAuthorship", "namePublishedInYear", "parasitas", "dateIdentified", "countryCode"}
        for t in por:
            if t in especiais or t.startswith("hospedeiro:"):
                continue
            v = val(l, t, juntar=True)
            if v is not None:
                r[t] = v
        # ---- datas
        for termo in ("eventDate", "dateIdentified"):
            j, v = bruto(l, termo)
            if j is None:
                continue
            o, inc, evid = ordem.get(j, ("dmy", False, False))
            iso, ano, aviso = dt.ler_data(v, o, aceita_serial=True)
            if aviso and evid and not inc:
                aviso = aviso.replace("; dia e mês ambíguos", "").replace("dia e mês ambíguos", "") or None
            if inc:
                aviso = "; ".join(filter(None, [aviso, "coluna mistura dia/mês e mês/dia"]))
            if termo == "eventDate":
                r["verbatimEventDate"] = texto_celula(v)
            if iso:
                r[termo] = iso
                if termo == "eventDate" and ano:
                    r["year"] = ano
                if aviso:
                    datas_avisos.append({"linha": nlin, "coluna": cab[j], "valor": texto_celula(v), "aviso": aviso})
                if iso != texto_celula(v):
                    transf[f"{termo} convertido para ISO 8601"] += 1
            else:
                datas_avisos.append({"linha": nlin, "coluna": cab[j], "valor": texto_celula(v), "aviso": "data não lida"})
        j, v = bruto(l, "year")
        if j is not None and "year" not in r:
            _, ano, _ = dt.ler_data(v)
            if ano:
                r["year"] = ano
        # ---- coordenadas
        tem_txt = any(bruto(l, t)[0] is not None for t in ("decimalLatitude", "decimalLongitude", "verbatimLatitude",
                                                             "verbatimLongitude", "verbatimCoordinates"))
        lat = lon = None
        for t, eixo in (("decimalLatitude", "lat"), ("verbatimLatitude", "lat"), ("decimalLongitude", "lon"), ("verbatimLongitude", "lon")):
            j, v = bruto(l, t)
            if j is None:
                continue
            if t.startswith("verbatim"):
                r[t] = texto_celula(v)
            x = co.ler_componente(v, eixo, hemis)
            if eixo == "lat" and lat is None:
                lat = x
            elif eixo == "lon" and lon is None:
                lon = x
        j, v = bruto(l, "verbatimCoordinates")
        if j is not None:
            r["verbatimCoordinates"] = texto_celula(v)
            if co.parece_utm(v):
                r["verbatimCoordinateSystem"] = "UTM"
                if utm:
                    r["verbatimSRS"] = utm
            elif lat is None and lon is None:
                par = co.ler_par(v, hemis)
                if par:
                    lat, lon = par
                    transf["latitude e longitude separadas de uma só coluna"] += 1
        if tem_txt:
            n_coord_valor += 1
            if lat is not None and lon is not None:
                n_coord_lidas += 1
                r["decimalLatitude"], r["decimalLongitude"] = lat, lon
                transf["coordenadas convertidas para graus decimais"] += 1
            else:
                txt = " / ".join(texto_celula(l[j]) for t in ("decimalLatitude", "decimalLongitude", "verbatimLatitude",
                                                               "verbatimLongitude", "verbatimCoordinates") for j in por.get(t, [])
                                 if l[j] is not None and texto_celula(l[j]))
                nao_lidas.append({"linha": nlin, "valor": txt[:120]})
        # ---- país e UF
        uf = val(l, "stateProvince")
        if uf:
            r["stateProvince"] = _uf_txt(uf)
            if r["stateProvince"] != uf:
                transf["UF por extenso (sigla -> nome)"] += 1
        pais = val(l, "country")
        cc = val(l, "countryCode")
        if pais:
            r["country"] = pais
            cc = cc or PAISES.get(normaliza(pais))
        if cc:
            r["countryCode"] = cc.upper()
        if usa_loc and (not r.get("country") or not r.get("stateProvince")):
            for t in ("locality", "verbatimLocality", "higherGeography"):
                for j in por.get(t, []):
                    p, u = pais_uf_no_texto(l[j])
                    if u and not r.get("stateProvince"):
                        r["stateProvince"] = u
                        transf["UF tirada do texto da localidade (confirmado pelo curador)"] += 1
                    if p and not r.get("countryCode"):
                        r["countryCode"] = p
                        r["country"] = r.get("country") or ("Brasil" if p == "BR" else p)
                        transf["país tirado do texto da localidade (confirmado pelo curador)"] += 1
        # ---- preparações (colunas de texto e colunas verdadeiro/falso)
        prep = []
        for j in por.get("preparations", []):
            b = dt.booleano(l[j])
            if b is True:
                w = next((PRESERVACAO[x] for x in normaliza(cab[j]).split() if x in PRESERVACAO), cab[j])
                prep.append(w)
            elif b is None and l[j] is not None and not dt.eh_marcador(l[j]):
                prep.extend(x.strip() for x in re.split(r"[,;\n]", texto_celula(l[j])) if x.strip())
        if prep:
            r["preparations"] = " | ".join(dict.fromkeys(prep))
        # ---- autoria (Autor + ano em colunas separadas)
        aut, ano_pub = val(l, "scientificNameAuthorship"), val(l, "namePublishedInYear")
        if aut and ano_pub and not re.search(r"\d{4}", aut):
            aut = f"{aut.strip()}, {ano_pub}"
            transf["autoria composta (autor + ano)"] += 1
        # ---- hospedeiro (contexto em associatedTaxa)
        assoc = [val(l, "associatedTaxa", juntar=True)] if val(l, "associatedTaxa") else []
        h_nome, _, _, _ = _nome(val(l, "hospedeiro:scientificName"), val(l, "hospedeiro:genus"), val(l, "hospedeiro:specificEpithet"))
        if h_nome:
            hg = val(l, "hospedeiro:specificEpithet")
            if " " not in h_nome and hg and normaliza(hg) in ("sp", "spp"):
                h_nome = f"{h_nome} sp."
            assoc.insert(0, f"host: {h_nome}")
        if assoc:
            r["associatedTaxa"] = " | ".join(assoc)
        base = {**r, "institutionCode": inst, "collectionCode": colecao, "datasetName": f"planilha: {arquivo}" if arquivo else "planilha",
                "basisOfRecord": "PreservedSpecimen", "kingdom": "Animalia", "occurrenceStatus": "present"}
        # ---- nome(s): um registro por espécime (modo espécime) ou por parasito confirmado (modo hospedeiro)
        if modo == "hospedeiro":
            nomes = nomes_da_linha(l, por.get("parasitas", []), confirmados)
            if not nomes:
                rejeitadas.append({"linha": nlin, "motivo": "sem parasito confirmado (célula vazia, negativa ou nome recusado)"})
                continue
            for k, nome in enumerate(nomes, 1):
                sci, gen, ep, rank = _nome(nome, None, None)
                reg = {**base, "scientificName": sci, "genus": gen, "specificEpithet": ep, "taxonRank": rank,
                       "_sufixo": str(k) if len(nomes) > 1 else None}
                for t in ("class", "order", "family", "phylum"):   # eram do hospedeiro: não valem para o parasito
                    reg.pop(t, None)
                registros.append(reg)
        else:
            sci, gen, ep, rank = _nome(val(l, "scientificName"), val(l, "genus"), val(l, "specificEpithet"))
            if not sci:
                rejeitadas.append({"linha": nlin, "motivo": "sem nome científico"})
                continue
            if not val(l, "scientificName") and val(l, "genus"):
                transf["scientificName composto (genus + specificEpithet)"] += 1
            reg = {**base, "scientificName": sci, "genus": gen, "specificEpithet": ep,
                   "taxonRank": r.get("taxonRank") or rank, "_sufixo": None}
            if aut:
                reg["scientificNameAuthorship"] = aut
            registros.append(reg)
        if occ_col:
            registros[-1]["occurrenceID"] = occ_col
    # ---- occurrenceID sintético e duplicatas
    n_cat = Counter((r["catalogNumber"], r["_sufixo"]) for r in registros if r.get("catalogNumber"))
    linhas_por_cat = defaultdict(set)
    for r in registros:
        if r.get("catalogNumber"):
            linhas_por_cat[r["catalogNumber"]].add(r["linha_planilha"])
    dup = {c: sorted(ls) for c, ls in linhas_por_cat.items() if len(ls) > 1}
    pre = f"urn:planilha:{slug(inst)}:{slug(colecao)}"
    for r in registros:
        suf = r.pop("_sufixo")
        if not r.get("occurrenceID"):
            oid = f"{pre}:{quote(r['catalogNumber'], safe='-._~')}"
            if suf:
                oid += f":{suf}"
            if r["catalogNumber"] in dup:
                oid += f":l{r['linha_planilha']}"
            r["occurrenceID"] = oid
    ids = Counter(r["occurrenceID"] for r in registros)
    for r in registros:  # occurrenceID repetido na própria planilha: desambigua pela linha
        if ids[r["occurrenceID"]] > 1:
            r["occurrenceID"] = f"{r['occurrenceID']}:l{r['linha_planilha']}"
    linhas_aceitas = {r["linha_planilha"] for r in registros}
    usados = {c["termo"] for c in cols}
    presentes = {k for r in registros for k, v in r.items() if v not in (None, "")}
    rel = {
        "arquivo": arquivo, "aba": aba.nome, "modo": modo, "instituicao": inst, "colecao": colecao,
        "linha_cabecalho": aba.linha_cabecalho,
        "n_linhas_lidas": aba.n_linhas, "n_linhas_aceitas": len(linhas_aceitas), "n_linhas_rejeitadas": len(rejeitadas),
        "n_registros": len(registros),
        "rejeitadas_por_motivo": dict(Counter(x["motivo"] for x in rejeitadas)), "rejeitadas": rejeitadas,
        "mapeamento": [{"coluna": c["nome"], "indice": c["indice"], "termo": c["termo"], "metodo": c["metodo"],
                        "score": c["score"], "definicao_pt": c.get("definicao_pt", "")} for c in cols],
        "colunas_ignoradas": [c["nome"] for c in proposta["colunas"] if c["situacao"] in ("ignorado", "excluido")
                              or (c["situacao"] in ("auto", "confirmado") and not c["termo"])],
        "coordenadas": {"n_com_valor": n_coord_valor, "n_lidas": n_coord_lidas, "nao_lidas": nao_lidas},
        "duplicados": [{"catalogNumber": c, "linhas": ls} for c, ls in sorted(dup.items())],
        "datas_avisos": datas_avisos, "transformacoes": dict(transf),
        "nomes_parasitas": confirmados if modo == "hospedeiro" else None,
        "termos_presentes": sorted(presentes & (usados | set(COLUNAS_BASE)) - {"linha_planilha"}),
        "limitacoes": LIMITACOES,
    }
    rel["matriz"] = matriz_aplicabilidade(presentes, bool(respostas.get("consentimento")))
    return registros, rel


def matriz_aplicabilidade(campos: set[str], consentimento: bool) -> list[dict]:
    """Código de recomendação x feito / parcial / não feito (falta <campo>) / não se aplica, para uma planilha."""
    nome = "scientificName" in campos
    coord = {"decimalLatitude", "decimalLongitude"} <= campos
    uf = "stateProvince" in campos
    out = []

    def add(cod, sit, det):
        out.append({"codigo": cod, "rotulo": ROTULOS[cod], "situacao": sit, "detalhe": det})

    falta_nome = "falta scientificName (ou genus e specificEpithet)"
    falta_coord = "falta decimalLatitude/decimalLongitude"
    for cod in ("COL-01", "COL-02", "COL-03", "COL-04"):
        add(cod, "feito" if nome else "nao_feito", "" if nome else falta_nome)
    if coord and "country" in campos:
        add("COL-05", "feito", "")
    elif coord:
        add("COL-05", "parcial", "falta country: sem país, o registro não entra no universo do Brasil (só no de registros sem país)")
    else:
        add("COL-05", "nao_feito", falta_coord)
    add("COL-06", "feito" if coord else "nao_feito", "" if coord else falta_coord)
    add("COL-07", "nao_feito", "nesta versão, a UF fora do CTFB com evidência fraca é calculada só com dados publicados")
    add("COL-08", "nao_se_aplica", "as coordenadas da planilha já são convertidas em graus decimais")
    add("COL-09", "feito", "substituído pelo relatório de mapeamento desta planilha")
    add("COL-10", "nao_se_aplica", "não há publicação em IPT")
    add("COL-11", "nao_feito", "o outlier da espécie é calculado só com dados publicados (IPT)")
    sem_cons = "falta o consentimento para gerar sugestões ao CTFB"
    for cod in ("CTFB-01", "CTFB-04"):
        if not nome:
            add(cod, "nao_feito", falta_nome)
        else:
            add(cod, "feito" if consentimento else "nao_feito",
                "evidência não publicada (planilha); confiança no máximo média" if consentimento else sem_cons)
    for cod in ("CTFB-02", "CTFB-03", "CTFB-08", "CTFB-09", "CTFB-11"):
        if not consentimento:
            add(cod, "nao_feito", sem_cons)
        elif not nome:
            add(cod, "nao_feito", falta_nome)
        elif coord:
            add(cod, "feito", "evidência não publicada (planilha); confiança no máximo média")
        elif uf and cod in ("CTFB-02", "CTFB-03"):
            add(cod, "parcial", "UF declarada sem coordenadas: evidência fraca, que sozinha não gera CTFB-02; listada à parte")
        else:
            add(cod, "nao_feito", falta_coord)
    add("CTFB-05", "nao_se_aplica", "as lacunas de acervo usam só dados publicados")
    add("CTFB-07", "nao_se_aplica", "vem das respostas dos curadores no portal, não da planilha")
    add("CTFB-10", "nao_feito", "nesta versão o material-tipo vem só dos IPTs" if "typeStatus" in campos else "falta typeStatus")
    return out
