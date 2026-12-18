# Fluxograma Metodológico e Salvaguardas das Análises

Este documento detalha o **racional metodológico** de cada ramo da análise — isto é, **por que** o pipeline foi desenhado desta forma e como cada viés ou risco de interpretação foi controlado antes de gerar recomendações para curadores e coordenadores do CTFB.

---

## 1. Funil de dados e arquitetura de validação

```mermaid
flowchart TD
    A["Fontes IPT (1.043 alvo -> 937 ingeridas; 855 com dados)\n29.783.140 ocorrencias brutas"] --> B{"Filtro 1: Animalia?\n(normaliza reino e recupera via CTFB\nquando coluna deslocada)"}
    B -->|Sim: 26.862.639| C{"Filtro 2: PreservedSpecimen?\n(exclui MaterialSample, FossilSpecimen\ne observacoes sem voucher)"}
    B -->|Nao| X1["Descartado e contado por fonte"]
    C -->|Sim: 22.531.731| D{"Filtro 3: Pais = Brasil?\n(BR, BRA, Brasil, Brazil)"}
    C -->|Nao| X2["Descartado e contado por fonte"]
    D -->|Sim: 3.541.414| U["Universo de Estudo\n683 colecoes | 260 instituicoes\n338 BR | 342 Exterior | 3 Repatriados"]
    D -->|Sem pais, com coord.| X3["Reportado a parte\n(fora do universo principal)"]

    U --> V1["Ramo Taxonomico\n1. Remove prefixo de familia\n2. Valida contra CTFB v1.58\n3. Separa divergencia de autoria\n   de homonimia real\n4. Classifica nomes ausentes"]
    U --> V2["Ramo Geografico\n1. Resgata verbatimLat/Lon (+32.365)\n2. Classifica em 4 zonas (Amazonia Azul)\n   Anfibios: somente terra/aguas interiores\n3. CoordinateCleaner + centroides IBGE\n4. Testa 7 inversoes/trocas (+20.670)\n5. Coerencia interna UF x coordenada"]
    U --> V3["Ramo Estrutural (DwC / IPT)\n1. Re-download de 666 DwC-A brutos\n2. Valida ZIP, meta.xml, EML, vocabulario\n3. Audita 60 servidores IPT (somente leitura)"]

    V1 --> M["Integracao e Evidencia\n- Erro estrito vs inadequado\n- GLMM com regiao_declarada\n- Iluminacao reciproca bidirecional"]
    V2 --> M
    V3 --> M
```

---

## 2. Fluxo da Iluminação Recíproca (CTFB ⇄ Coleções) e salvaguardas

```mermaid
flowchart LR
    subgraph CTFB["Camada de Consenso Taxonomico (CTFB v1.58)"]
        L1["131.639 especies validas\n23.802 sinonimos\n263.273 pares especie-UF"]
    end

    subgraph COL["Camada de Evidencia Fisica (683 Colecoes / 260 Instituicoes)"]
        C1["3.541.414 especimes preservados\n151.374 especimes-tipo (typeStatus)\n1.836.294 com coordenadas"]
    end

    subgraph D_LC["Direcao 1: CTFB -> Colecoes"]
        F1["Atualizacao automatica de sinonimos\n(+36.316 registros aptos; resolve 1.357 especies em conflito)"]
        F2["Deteccao de erros estritos e formato\n(7,6% tax. estrito; 208.711 virgula decimal;\n292.671 prefixo de familia; 41.715 zero-coord MZUSP)"]
        F3["Priorizacao sem vies de porte\n(GLMM com regiao_declarada: DP = 1,71)"]
    end

    subgraph D_CL["Direcao 2: Colecoes -> CTFB"]
        B1["1.504 nomes ausentes fortes (>=2 inst.)\n+ triagem GBIF Backbone (17.765 nomes)\n+ 232 ancorados por 1.450 tipos"]
        B2["4.095 novos pares UF fortes (>=2 inst., >=3 loc.)\n(487 marinhos) | Confirmacao: 17,4% piso -> 25,0% teto"]
        B3["Expansao aquatica e marinha\n9.852 pares bacias DHN250\n1.648 pares MEOW | 94 substrato"]
    end

    subgraph GUARD["Salvaguardas Metodologicas"]
        G1["CTFB e a unica referencia decisoria\n(GBIF apenas faz triagem diagnostica)"]
        G2["Evidencia forte exige >=2 instituicoes distintas\n(SiBBr e GBIF nao sao fontes independentes)"]
        G3["O CTFB nunca perde especie ou UF\n(ausencia de registro != ausencia na natureza)"]
        G4["Decisao humana sempre preservada\n(curadores e coordenadores via Portal)"]
    end

    CTFB --> D_LC --> COL
    COL --> D_CL --> CTFB
    GUARD -.-> D_LC
    GUARD -.-> D_CL
```

---

## 3. Por que cada decisão metodológica foi tomada

| Decisão | Problema que resolve | Alternativa descartada e por quê |
|---|---|---|
| **CTFB v1.58 como única referência decisória** | Evita inconsistências entre listas globais que não refletem a taxonomia brasileira atualizada pelos especialistas nacionais. | Usar GBIF Backbone ou Catalogue of Life como gabarito — introduziria conflitos nomenclaturais alheios ao consenso nacional. |
| **Triagem externa no GBIF Backbone apenas como diagnóstico (`[C7]`)** | Separa, entre os **17.765 nomes ausentes bem formados**, quais são prováveis omissões reais (`6.939` aceitos fora do CTFB; `735` entre os `1.504` fortes) vs sinônimos ainda não ligados ao CTFB (`3.465`; `472` fortes) vs strings desconhecidas (`341`). | Deixar todos os ausentes num único bloco — impedia distinguir lacuna de sinonímia de omissão de espécie na Discussão. |
| **`regiao_declarada` (via `stateProvince`) no GLMM geográfico (`[C2]`)** | Elimina a circularidade preditor–desfecho: antes, a categoria "no mar ou fora do Brasil" derivada da coordenada absorvia parte do próprio desfecho geográfico (distorcendo `colbio_ip` de ~94% para ~12%). | Usar a macrorregião derivada das coordenadas como preditor de erro nas mesmas coordenadas — estatisticamente circular. |
| **4 zonas geográficas com Amazônia Azul + regra específica para anfíbios** | Reconhece a jurisdição marítima brasileira (mar territorial, ZEE e plataforma continental) para fauna marinha, reduzindo falsos erros estritos de `7,7%` para `4,2%`, enquanto mantém anfíbios estritamente em terra e águas interiores (`0,8%` de erro). | Tratar tudo além de 12 mn como erro estrito — classificava milhares de peixes e invertebrados marinhos válidos como erro. |
| **Contar instituições distintas (≥2) em vez de recursos IPT** | Impede que dois datasets da mesma instituição (ou o mesmo registro replicado no SiBBr/GBIF) inflam artificialmente a força de uma evidência. | Contar recursos IPT — uma mesma instituição com 2 bancos IPT gerava falsos "candidatos fortes" (reduziu omissões fortes de `1.608` para `919` na base de 343 coleções antes da entrada dos IPTs estrangeiros). |
| **Separação entre erro estrito e registro inadequado para um uso (Zizka et al. 2020; `[C5]`)** | Evita rotular como "errado" um registro que apenas tem baixa precisão (centroide de município) ou está em UF ainda não listada no CTFB; reconcilia o erro estrito taxonômico (`7,6%`) exatamente com a Tabela 3. | Tratar toda bandeira de qualidade como erro — distorce a avaliação das coleções e oculta extensões reais de distribuição. |
| **Coerência interna `stateProvince` × coordenada + piso/teto de confirmação (`[C8]`)** | Mede contradições internas do próprio acervo (`1,93%` em `1,53M` registros) sem depender do CTFB, e mostra que `17,4%` é um piso conservador (subindo para `25,0%` ao incluir registros sem coordenada com UF declarada). | Reportar apenas a confirmação georreferenciada (`17,4%`) — subestimava acervos históricos ainda não georreferenciados. |
| **Incluir `typeStatus` das coleções mesmo com a tabela de tipos do CTFB vazia** | Mostra que **151.374 espécimes-tipo brasileiros** já estão publicados nos IPTs e que **1.450 tipos ancoram 232 candidatos fortes de omissão**, dando prioridade imediata aos taxonomistas. | Omitir completamente material-tipo do estudo — deixaria de demonstrar um dos ativos mais valiosos das coleções para o catálogo. |
| **Testar idade de republicação IPT (`dwcaPubDate`) × taxa de erro taxonômico** | Fornece evidência empírica de que republicar no IPT sem o ciclo automatizado de retorno do CTFB **não melhora** o alinhamento nomenclatural (Wilcoxon `P = 0,13`, Spearman `ρ = 0,017`). | Assumir que apenas incentivar republicações frequentes resolveria a defasagem taxonômica. |
