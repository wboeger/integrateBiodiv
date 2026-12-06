# Listas de espécies e coleções zoológicas brasileiras

Integrando bancos de dados de espécies e coleções brasileiras.

Pipeline de análise para um artigo sobre a retroalimentação entre o Catálogo Taxonômico da
Fauna do Brasil (CTFB) e os dados de espécimes do Brasil que coleções brasileiras e do exterior publicam via IPT.
O texto `arquitetura.md` descreve o que a análise faz; o código decide como.

![Reciprocal illumination between zoological collections and the Taxonomic Catalogue of the Brazilian Fauna (CTFB): knowledge layer (collections in Brazil and abroad, and the CTFB), infrastructure layer (SiBBr, other Brazilian IPTs, foreign IPTs, CTFB IPT, GBIF) and the monthly cycle of IPT discovery, comparison and recommendation](docs/img/synthesis_en.png)

<sub>Project overview. Vector version: [`docs/img/synthesis_en.svg`](docs/img/synthesis_en.svg). Versão em português: [`docs/img/sintese_pt.png`](docs/img/sintese_pt.png) ([SVG](docs/img/sintese_pt.svg)).</sub>

## A rede de dados

| Nó | Papel | Gera novidade? |
|---|---|---|
| Coleções zoológicas (brasileiras e do exterior com espécimes do Brasil) | Guardam os espécimes e publicam os dados via IPT | Sim |
| CTFB | Opinião atual dos especialistas; única referência da análise | Sim |
| SiBBr | Infraestrutura nacional: hospeda o IPT de grande parte das coleções, redistribui os dados, nó brasileiro do GBIF | Não |
| GBIF | Agregador global; aqui só corrobora | Não |

Entram as coleções do IPT do SiBBr e também as de qualquer outro IPT (CRIA, JBRJ, Fiocruz etc.),
brasileiro ou do exterior. A busca de IPTs é a primeira etapa de cada rodada mensal:

- **IPTs brasileiros** (etapa 1.1, `python/descobrir_ipts.py`): registro do GBIF e inventário de
  cada IPT → `ipts_candidatos.csv`. Entram no CSV de fontes só depois da aprovação do Walter,
  como os cadastros feitos pelos curadores no formulário.
- **IPTs do exterior** (etapa 1.3, `python/descobrir_ipts_internacionais.py`, roda dentro de
  `scripts/atualizar_dados.sh`): entram só coleções que publicam espécimes preservados de animais
  coletados em território brasileiro (terra, mar territorial ou ZEE, pelo país que o GBIF atribui ao
  registro) e que não são herbários (Animalia ≥ 5% dos espécimes). Entram automaticamente na lista
  curada, marcadas como novas (`novo = sim`) em `dados/sistema/ipts_internacionais.csv`; para vetar
  uma, escreva `excluida` na coluna `situacao`. `PULAR_INTERNACIONAIS=1` pula a etapa.

De todas as coleções, a análise usa só os registros de espécimes do Brasil.
Detalhes em `arquitetura.md`, seções "A rede de dados", "Escopo dos dados" e etapa 1.

## Estrutura

| Pasta ou arquivo | Conteúdo |
|---|---|
| `arquitetura.md` | Ideia do artigo, perguntas, etapas, saídas e decisões (fonte da verdade) |
| `.arquitetura/` | Versões anteriores da arquitetura |
| `_targets.R`, `R/` | Pipeline `{targets}` e funções em R (universo, geografia, modelos, figuras) |
| `python/` | Descoberta de IPTs, validação taxonômica contra o CTFB, conformidade com o Darwin Core e saúde dos IPTs |
| `vendor/` | Clones locais de BiodiversidadeDB (Go) e validator (Python) |
| `dados/` | Banco DuckDB, polígonos e arquivos intermediários (não versionados) |
| `output/` | Figuras e tabelas geradas |
| `portal/`, `docs/portal.md` | Portal dos curadores e coordenadores (Flask; etapa 10.7) |
| `docs/manual_usuario.md`, `docs/user_manual.md` | Manual do portal para curadores e coordenadores (pt e en) |
| `relatorio.qmd`, `relatorio.html` | Relatório Quarto (resultados e problemas das fontes) |
| `artigo.qmd`, `artigo/referencias.bib` | Manuscrito do artigo (HTML e DOCX), com números lidos do pipeline |
| `vendor/biodiversityDataSkills` | Skills de Eduardo Dalcin (Darwin Core, IPT) usadas como referência no bloco D |
| `logs/` | Logs de ingestão e do pipeline |

## Instalação (uma vez)

1. R 4.5 e os pacotes usados em `_targets.R` (`targets`, `tarchetypes`, `glmmTMB`,
   `duckdb`, `arrow`, `sf`, `CoordinateCleaner`, `ggplot2`, entre outros).
2. Quarto (https://quarto.org).
3. Pacotes R adicionais: `faunabr` (CRAN) e `R.utils`.
   Clone das skills de referência: `git clone --depth 1 https://github.com/edalcin/biodiversityDataSkills vendor/biodiversityDataSkills`.
4. Ambiente Python: `python3 -m venv .venv && .venv/bin/pip install duckdb pandas pyarrow rapidfuzz dwca-reader requests`
   (ou `.venv/bin/pip install -r requirements.txt`).
5. Go, para compilar o BiodiversidadeDB. `scripts/atualizar_dados.sh` compila o programa
   em `vendor/BiodiversidadeDB/bin/` quando ele não existe.

## Uso

```bash
# 1. Obter os dados (horas): ingere os IPTs da lista curada em dados/biodiversidade.duckdb
#    (no Mac, com ~/Documents no iCloud, guarde o banco fora dele: o script cria o link em dados/)
BIODIV_DB=~/BiodivData/biodiversidade.duckdb bash scripts/atualizar_dados.sh

# 2. Rodar a análise e gerar o relatório
Rscript -e 'targets::tar_make()'

# 3. (opcional) Recorte pelo território brasileiro inteiro: terra, mar e plataforma estendida.
#    Saídas em output/recorte/; versões das camadas em recorte_versoes_camadas.csv; para se o
#    teste das ilhas oceânicas (recorte_teste_ilhas.csv) falhar. Também é o target `recorte`.
LC_ALL=en_US.UTF-8 Rscript scripts/recorte_territorial.R
```

Resultados: `output/figuras/`, `output/tabelas/` e `relatorio.html`.

Só o `ipt_sources.csv` e a ingestão tolerante a linhas malformadas foram alterados no
BiodiversidadeDB, e apenas no clone local. Rodar `tar_make()` de novo recalcula só os
ramos afetados por mudanças no código ou nos dados.

## Limites a ter em mente

- A análise avalia os dados publicados no IPT, não o acervo físico.
- O CTFB é a única referência. "Ausente no CTFB" pode ser lacuna da lista.
- O desfecho geográfico é só presença no Brasil (país declarado × coordenadas, com `verbatim*` na falta do par decimal). As coordenadas caem em quatro zonas: terra e águas interiores, mar territorial, ZEE e plataforma continental, ou fora da jurisdição. Só a última é erro estrito (Amazônia Azul para todos os animais, exceto anfíbios, para os quais vale só terra e águas interiores; IBGE 2026). Terra + 12 mn e terra + ZEE ficam como sensibilidade. Outlier, erro típico e "fora da UF do CTFB" são diagnósticos separados; a lista de UFs do CTFB é incompleta, então UF não listada indica lacuna do CTFB.
- Um único snapshot não mede a velocidade da retroalimentação.
- A conformidade com o Darwin Core é medida nos pacotes publicados hoje (re-download de cada DwC-A) e a saúde dos IPTs
  por consultas públicas somente de leitura; ambas dependem da rede e do estado dos servidores no dia.
- Alguns arquivos de origem estão malformados (por exemplo, os do INPA) e são rejeitados e
  contados. O relatório lista os problemas encontrados nas fontes IPT.

## Reproduzibilidade

Seed 2026. O relatório traz `sessionInfo()` e a data do snapshot. As versões do CTFB e das
fontes ficam em `ingest_runs` no DuckDB.

## Sistema de recomendações (etapa 10)

Rodada mensal, no computador do Walter (precisa de rede para o GBIF):

```bash
scripts/rodar_recomendacoes.sh            # testes + tar_make(saidas_dest)
scripts/rodar_recomendacoes.sh --testes   # só os testes (sem rede, sem dados reais)
Rscript tests/rodar_exemplo.R             # saídas de exemplo com dados fictícios em output_teste/
Rscript scripts/importar_respostas.R      # lê planilhas devolvidas em dados/sistema/respostas_recebidas/
Rscript scripts/marcar_enviados.R AAAA-MM # depois de enviar os e-mails
```

Saídas em `output/destinatarios/AAAA-MM/<pessoa>_<curador|ctfb>/`: planilha `.xlsx`, relatório HTML e `resumo.json`
(números para o texto do e-mail), mais o manifesto `destinatarios_da_rodada.csv`. Nada é enviado automaticamente.
Destinatários em `dados/sistema/destinatarios.csv`; ligação de famílias a superfamílias em `dados/sistema/hierarquia_extra.csv`.

Distribuição além da UF (05/12/2026): o CTFB publicado só tem UF (também para as espécies marinhas, pela UF costeira) e não tem região marinha nem bacia. Registros no mar contam para a **UF costeira defronte** (setores marinhos, `R/regioes.R`), e o **domínio biogeográfico marinho** (ecorregião e província MEOW, o campo "Marine Biogeographic Domain" do workspace do CTFB, CTFB-11); as espécies de água doce ganham a **bacia hidrográfica** (IBGE DHN250, CTFB-08, proposta de campo novo); e entram o **substrato marinho** (CTFB-09) e o **material-tipo** publicado pelas coleções (CTFB-10). Mesmas regras da UF nova: ≥ 2 instituições, ≥ 3 localidades, voucher por condição e conferência no GBIF (pela geometria do setor ou da bacia).

Sugestões de espécie nova para o Brasil (CTFB-01), de UF nova (CTFB-02, CTFB-03), de bacia (CTFB-08), de substrato marinho (CTFB-09) e de material-tipo (CTFB-10) e de domínio marinho (CTFB-11) trazem os **vouchers** a citar no CTFB:
até 3 espécimes por condição (instituição, coleção, `catalogNumber` e link do registro no GBIF), nas colunas `vouchers` e
`vouchers_gbif` da planilha, numa coluna das tabelas do relatório e em cada item do portal. Os nomes novos (CTFB-01) trazem
também a série completa de espécimes que usa o nome, por coleção e com o material-tipo destacado (aba `Serie de especimes`
da planilha). Detalhes em `recomendacoes.md`.

## Portal dos curadores e coordenadores (etapa 10.7)

A entrega das sugestões é feita por um portal em que cada pessoa decide como e quando recebe (decisão 20).
Um único convite por e-mail; depois, a pessoa entra sem senha (link de uso único ou ORCID), cadastra os IPTs da
coleção ou os táxons que coordena no CTFB, responde a cada sugestão (aceito, discordo, já corrigido, vou
verificar) e escolhe entre ver tudo no painel, quando quiser, ou receber um resumo por e-mail na periodicidade
dela, com o relatório para baixar ou anexado. As respostas voltam ao pipeline por `dados/sistema/respostas.csv`.
Detalhes, fluxo e hospedagem em [`docs/portal.md`](docs/portal.md). Manual para curadores e coordenadores:
[`docs/manual_usuario.md`](docs/manual_usuario.md) (português) e [`docs/user_manual.md`](docs/user_manual.md) (English),
também abertos no próprio portal, em "Manual" (`/manual` e `/manual/en`), sem precisar entrar.

![Painel do portal (dados fictícios)](docs/img/portal_painel.png)

Coleções que ainda não publicam em IPT podem **enviar uma planilha** (`.xlsx`, `.xls` ou `.csv`) no portal, em
"Planilhas" (etapa 11 de `arquitetura.md`). O portal propõe o mapeamento das colunas para o Darwin Core, faz as
perguntas que faltam e pede a autorização para gerar sugestões ao CTFB; a coordenação aprova cada envio. As
planilhas aprovadas entram nas sugestões (às próprias coleções e, com autorização, ao CTFB, como evidência não
publicada) e ficam fora da análise principal. Linha de comando e regras em [`python/planilhas/README.md`](python/planilhas/README.md).

```bash
.venv/bin/pip install -r requirements-portal.txt && cp .env.exemplo .env
scripts/ciclo_portal.sh --sem-pipeline   # importa a rodada exportada (target portal_rodada) e gera os resumos
.venv/bin/python -m portal servir        # http://localhost:8000 (experimento local)
docker compose up --build                # o mesmo portal em contêiner, pronto para um servidor
```
