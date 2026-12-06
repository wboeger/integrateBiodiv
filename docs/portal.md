# Portal dos curadores e coordenadores (etapa 10.7)

Pedido do Walter (04/12/2026): trocar o envio de e-mail não solicitado por um sistema híbrido em que cada
pessoa controla como e quando recebe as sugestões. As sugestões continuam sendo as mesmas da etapa 10
(`recomendacoes.md`); muda só a forma de entrega e de resposta. A análise não muda.

![Painel do curador (dados fictícios dos testes)](img/portal_painel.png)

Manual para quem usa o portal: [`manual_usuario.md`](manual_usuario.md) (português) e
[`user_manual.md`](user_manual.md) (English). Os dois abrem no próprio portal, no link "Manual" do topo e do
rodapé (`/manual`, `/manual/en`), sem login. Ao mudar uma tela, atualize os dois.

## Princípios

1. **Adesão voluntária (opt-in).** Cada pessoa recebe um único convite por e-mail. Depois disso, nada é
   enviado sem a escolha dela.
2. **A pessoa escolhe o canal e pode mudar a qualquer momento.** Ela pode ver tudo só no painel, quando quiser,
   ou receber por e-mail um resumo do que mudou, mensal, trimestral, semestral ou anual. O relatório e a
   planilha podem ser baixados no painel ou vir anexados ao resumo. Como os dados mudam uma vez por mês,
   "imediato" quer dizer ver a rodada mais recente a qualquer hora.
3. **Sem senha.** A entrada é por um link de uso único enviado ao e-mail (vale 30 minutos) ou pelo ORCID (opcional).
   O portal não guarda senha, o que reduz o risco e o trabalho de suporte e segue a LGPD (dados mínimos).
4. **Vínculo conferido.** O curador informa o endereço do recurso no IPT. Se o e-mail dele estiver entre os
   contatos do EML do recurso, ou na lista do piloto (`dados/sistema/destinatarios.csv`), a confirmação é
   imediata; senão, a coordenação geral aprova. O coordenador do CTFB informa os táxons que coordena (em qualquer
   nível), e a coordenação geral confirma, a não ser que já estejam na lista dos coordenadores.
5. **Sugestões, nunca exigências.** Cada item tem quatro respostas possíveis: **Aceito**, **Discordo** (pede uma
   justificativa curta), **Já corrigido** e **Vou verificar**. Não responder também está bem. Curadores e
   coordenadores respondem.
6. **O que foi recusado não volta.** As respostas voltam ao pipeline (`dados/sistema/respostas.csv`, sem dados
   pessoais), que já encerra os itens com "Discordo" e "Já corrigido" e só os reabre se a evidência mudar
   (etapa 10.4). As discordâncias dos curadores vão ao coordenador do grupo como CTFB-07, com o nome da coleção.
7. **Respostas como resultado.** As taxas de resposta e de aceitação por tipo de sugestão e por papel
   (`python -m portal estatisticas`) são um resultado empírico para o artigo.
8. **Local agora, servidor depois.** Toda a configuração vem de variáveis de ambiente; o mesmo código roda no
   computador do Walter (SQLite) e num servidor (Docker, PostgreSQL, HTTPS), sem caminhos fixos.

## Fluxo

```mermaid
flowchart LR
  subgraph Mensal["Rodada mensal (pipeline R + Python)"]
    A["respostas.csv<br/>(etapa 10.4)"] --> B["tar_make: recs<br/>(etapa 10)"]
    B --> C["portal_rodada<br/>output/portal/AAAA-MM/"]
    B --> D["saidas_dest<br/>relatórios Quarto (opcional)"]
  end
  subgraph Portal["Portal (portal/)"]
    E["importar-rodada"] --> F[("banco do portal<br/>SQLite ou PostgreSQL")]
    F --> G["painel: sugestões<br/>do escopo de cada pessoa"]
    G --> H["respostas: aceito, discordo,<br/>já corrigido, vou verificar"]
    H --> F
    F --> I["enviar-resumos<br/>só quem escolheu e-mail"]
    F --> J["baixar relatório<br/>HTML e .xlsx"]
    F --> K["exportar-respostas"]
  end
  C --> E
  D -.-> J
  K --> A
  L["convite único<br/>(lista do piloto)"] --> M["entrada sem senha<br/>link por e-mail ou ORCID"]
  M --> N["cadastro: IPTs da coleção<br/>ou táxons do CTFB"]
  N -->|"EML ou lista confere"| F
  N -->|"senão"| O["aprovação da<br/>coordenação geral"] --> F
  P["coleção sem IPT:<br/>envio de planilha + consentimento"] --> Q["mapeamento DwC<br/>(perguntas)"] --> O
  O -->|"planilha aprovada"| R["dados/planilhas/slug/<br/>(lido pelo pipeline)"] --> B
```

## Quem vê o quê

| Papel | Vê | Regra |
|---|---|---|
| Curador(a) | Sugestões COL-01 a COL-11 dos recursos IPT aprovados no cadastro dele(a) | `tipo_destino = colecao` e `destino` no cadastro |
| Coordenador(a) do CTFB | Sugestões CTFB-01 a CTFB-11 dentro dos táxons cadastrados | o táxon aparece na `hierarquia` do item (mesma regra de `casa_taxa()` no R, com `hierarquia_extra.csv`) |
| Coordenação geral (`ADMIN_EMAILS`) | Cadastros pendentes, planilhas pendentes, pessoas, rodadas e estatísticas de resposta | aprova ou recusa vínculos e planilhas |

Uma pessoa pode ter os dois papéis (ex.: curadora de uma coleção e coordenadora de um grupo).

**Vouchers (CTFB-01, CTFB-02, CTFB-03).** Os itens de espécie nova para o Brasil ou de UF nova trazem as colunas
`vouchers` e `vouchers_gbif` da rodada (até 3 espécimes por condição, separados por ` | `), guardadas em `Item.extra`
e lidas por `Item.vouchers_lista`. O painel mostra, no detalhe do item, o quadro "Voucher(s) para citar no CTFB" com
os links ao GBIF; o relatório e a planilha gerados na hora trazem os mesmos vouchers. O coordenador que aceitar a
sugestão cita pelo menos um desses números de catálogo no CTFB. Os nomes novos (CTFB-01) trazem também a série de
espécimes (`serie_especimes`, `serie_json`; `Item.serie`), num quadro que se abre no item, e a planilha gerada na hora
ganha a aba "Serie de especimes". Regras em `recomendacoes.md`.

![Vouchers no painel do coordenador (dados fictícios dos testes)](img/portal_vouchers.png)

## Situação de cada item no painel

| Situação | Quando |
|---|---|
| pendente | aberto na rodada (`nova`, `persistente`, `reaberta`) e sem resposta, ou com "Vou verificar" |
| respondida | "Aceito", "Discordo" ou "Já corrigido"; "Discordo" volta a pendente só se a evidência mudar |
| resolvida | sumiu dos dados (a coleção ou o CTFB mudou) |

## Ciclo mensal

```bash
scripts/ciclo_portal.sh                 # exportar-respostas -> pipeline -> importar-rodada -> enviar-resumos
scripts/ciclo_portal.sh --sem-pipeline  # só importa a rodada já exportada e gera os resumos
```

Os passos, um a um:

```bash
python -m portal exportar-respostas     # respostas novas -> dados/sistema/respostas.csv (fonte "portal:<papel>")
Rscript -e 'targets::tar_make(names = c("saidas_dest", "portal_rodada"))'
python -m portal importar-rodada        # a rodada mais recente de output/portal/
python -m portal enviar-resumos         # só quem escolheu e-mail e cuja periodicidade venceu; sem novidade, não envia
python -m portal exportar-fontes        # IPTs cadastrados que a rodada ainda não lê -> conferir antes de ipt_sources.csv
python -m portal estatisticas           # output/tabelas/portal_respostas.csv (para o artigo)
```

Uma única vez, para o piloto:

```bash
python -m portal convidar               # lista quem seria convidado (confira)
python -m portal convidar --enviar      # gera os convites; com EMAIL_MODO=arquivo ficam em .eml para revisão
python -m portal admin walter@...       # papel de administração (ou ADMIN_EMAILS no .env)
```

## Rodar localmente (experimento)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-portal.txt
cp .env.exemplo .env                    # ajuste ADMIN_EMAILS; deixe EMAIL_MODO=arquivo e PORTAL_MOSTRAR_LINK=1
.venv/bin/python -m portal importar-rodada
.venv/bin/python -m portal servir       # http://localhost:8000 ; o link de entrada aparece na tela
```

Com Docker: `docker compose up --build`. O contêiner lê as rodadas de `output/portal/` e `dados/sistema/`
como volumes.

## Hospedar num servidor

1. `BASE_URL=https://...`, `SECRET_KEY` longa e aleatória, `PORTAL_COOKIE_SEGURO=1`, `PORTAL_MOSTRAR_LINK=0`.
2. `EMAIL_MODO=smtp` com um remetente institucional (com SPF e DKIM, para os e-mails não caírem no spam).
3. `DATABASE_URL=postgresql+psycopg://...` (o serviço `db` está comentado em `docker-compose.yml`).
4. Proxy HTTPS na frente (Caddy ou nginx). A rota `/saude` serve de verificação.
5. O pipeline continua rodando onde tiver acesso aos IPTs e ao GBIF; ele só precisa entregar
   `output/portal/AAAA-MM/` ao servidor (rsync, artefato do GitHub Actions) e buscar de volta as respostas
   (`python -m portal exportar-respostas` no servidor e cópia de `respostas.csv`).
6. Opcional: ORCID (`ORCID_CLIENT_ID`, `ORCID_CLIENT_SECRET`), registrado em https://orcid.org/developer-tools com o
   endereço de retorno `BASE_URL/orcid/retorno`.

## Planilhas de coleções sem IPT (etapa 11; 06/12/2026)

Página **Planilhas** (`/planilhas`): o(a) curador(a) envia `.xlsx`, `.xls` ou `.csv` com a sigla da instituição, o
nome da coleção e, se quiser, o consentimento "Autorizo que estes dados não publicados gerem sugestões ao CTFB"
(texto e data guardados em `envio_planilha`). A tela de mapeamento (`/planilhas/<id>`) usa `python/planilhas`:
primeira pergunta (o que cada linha representa), tabela de colunas (definição em português, 5 exemplos, termo
proposto, `ignorar`), nomes de parasitos (modo hospedeiro) e, quando preciso, hemisfério, UTM e país/UF da
localidade. Pronto o mapeamento, o envio fica **pendente** (`estado`: mapeando → pendente → aprovado | recusado)
até a coordenação aprovar em **Administração**. Na aprovação, o portal grava `dados/planilhas/<slug>/`
(`registros.parquet`, `mapeamento.json`, `relatorio_mapeamento.json`, `metadados.json` com consentimento e aprovação)
e cria o vínculo de curador(a) com a coleção `planilha:<slug>`; as sugestões dela entram no painel a partir da
rodada seguinte. O relatório gerado na hora ganha a seção "Dados recebidos por planilha" (mapeamento, colunas
ignoradas, matriz de aplicabilidade e limitações). O arquivo original fica em `dados/portal/planilhas/<id>/`
(`PORTAL_DIR_PLANILHAS_RECEBIDAS`), com nome interno fixo. Toda célula de texto escrita em `.xlsx` passa por
`celula_segura()` (`= + - @` ganham apóstrofo). Na exclusão da conta, o envio fica registrado sem a pessoa.

## Privacidade (LGPD)

O portal guarda e-mail, nome, ORCID (se usado), cadastro, preferências, respostas e a data dos e-mails. Não guarda
senhas. Os contatos do convite vêm de fontes públicas (EML dos recursos e lista de coordenadores do CTFB). A
pessoa concorda com o aviso de privacidade ao entrar pela primeira vez e pode excluir a conta a qualquer momento;
as respostas ficam, desligadas da identidade, porque já alimentam o pipeline. As respostas exportadas ao pipeline
não levam o nome nem o e-mail.

## Escolhas de implementação

| Escolha | Por quê |
|---|---|
| Python (Flask + SQLAlchemy) | O projeto já usa Python na ponta de dados; Flask é pequeno e fácil de hospedar; SQLAlchemy troca SQLite por PostgreSQL só pela `DATABASE_URL` |
| Exportação da rodada em CSV + JSON (`exportar_portal()` no R) | Formato neutro; o portal não depende do R nem do `{arrow}` |
| Rodada inteira, não só os destinatários "devidos" | No portal, cada pessoa vê o mais recente quando quiser, então a periodicidade vale só para os e-mails |
| Relatório e planilha gerados na hora | Refletem as respostas já dadas; o relatório completo do pipeline (Quarto) fica disponível quando existe |
| `EMAIL_MODO=arquivo` como padrão | No piloto, nada sai sozinho: os e-mails ficam em `.eml` para revisão, como os rascunhos de antes |
| Link de uso único com validade curta e limite por hora | Entrada sem senha segura o bastante para dados não sensíveis, sem revelar quem tem conta |
| Respostas no vocabulário de `respostas.csv` | O pipeline (etapa 10.4) já sabe encerrar e reabrir itens; nada muda no R |
| Planilha pode voltar pelo painel | Para quem prefere responder no Excel |
| Envio de planilha aberto a quem tem conta, com aprovação de cada envio | A aprovação é a barreira, como no cadastro de IPT sem EML; exigir curador(a) já aprovado(a) fica em aberto |
