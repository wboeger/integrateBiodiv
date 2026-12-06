# Manual do portal Coleções ↔ CTFB

Para curadores de coleções zoológicas e coordenadores do Catálogo Taxonômico da Fauna do Brasil (CTFB).

## Para que serve

Todo mês, o sistema compara os dados que as coleções publicam nos seus IPTs com o CTFB e confere os
resultados no GBIF. Dessa comparação saem **sugestões**:

- **para os curadores:** nomes que o CTFB trata como sinônimos, grafias, coordenadas que caem fora do Brasil,
  erros típicos de georreferência, ajustes de Darwin Core e de publicação no IPT (códigos COL-01 a COL-11);
- **para os coordenadores do CTFB:** espécies, distribuições por UF (também pelo mar, na UF costeira), bacias hidrográficas, domínio biogeográfico marinho, substrato marinho e material-tipo que as coleções documentam e o catálogo
  ainda não lista, sinonímias pouco adotadas e lacunas de acervo (códigos CTFB-01 a CTFB-11).

São sugestões, nunca exigências. A sua opinião taxonômica pode ser diferente, e isso é legítimo. O CTFB é a
referência de comparação, e o GBIF só confirma ou não um sinal; ele não decide.

## 1. Entrar

1. Abra o endereço do portal e informe o seu **e-mail institucional**.
2. Clique em **Receber link de entrada**. Chega um e-mail com um link que vale por 30 minutos e só uma vez.
3. Abra o link. Não há senha para criar nem para esquecer.
4. Na primeira vez, confirme o seu nome e concorde com o **aviso de privacidade**.

Se o portal tiver o ORCID ativado, você também pode clicar em **Entrar com ORCID**. Na primeira vez, o portal
pede o e-mail para ligar o seu iD à conta.

Se você recebeu o convite por e-mail, use o mesmo endereço: o seu cadastro já estará pronto.

## 2. Cadastrar a sua coleção ou os seus táxons

Vá em **Meu cadastro**.

**Curador(a):** cole o endereço do recurso da coleção no IPT, por exemplo
`https://ipt.sibbr.gov.br/sibbr/resource?r=nome_do_recurso` (ele aparece na barra do navegador quando você abre
o recurso no IPT). Se a coleção tem mais de um recurso, cadastre cada um.

- Se o seu e-mail estiver entre os contatos dos metadados (EML) do recurso, a confirmação é imediata.
- Se não estiver, o pedido fica **pendente** até a coordenação conferir. Você recebe um e-mail com a resposta.
- Se a coleção ainda não está na rodada mensal, ela entra na próxima, depois da conferência.

**Coordenador(a) do CTFB:** informe um táxon por vez, em qualquer nível (ordem, superfamília, família…), como
`Siluriformes` ou `Coccinelloidea`. Você verá só as sugestões dentro desses táxons. A coordenação geral confirma.

Uma pessoa pode ter os dois papéis. Para tirar um recurso ou táxon, clique em **remover**.

### A coleção ainda não publica em IPT: enviar uma planilha

Vá em **Planilhas**. Escolha o arquivo (`.xlsx`, `.xls` ou `.csv`, sem macros, até 20 MB), informe a sigla da
instituição e o nome da coleção e, se quiser, marque **"Autorizo que estes dados não publicados gerem sugestões ao
CTFB"**. Sem essa marca, a planilha gera sugestões só para a sua coleção. Depois clique em **Enviar**.

Em seguida o portal faz algumas perguntas:

1. **O que cada linha da planilha representa?** Um espécime (ou lote) da coleção, ou um hospedeiro (ou amostra) de
   onde vieram os espécimes. No segundo caso, o espécime da coleção é o parasito: cada nome de parasito confirmado
   vira um registro, e o hospedeiro fica anotado nele. Linhas "Negativo" não geram registro.
2. **Colunas.** Para cada coluna, o portal mostra até 5 exemplos de valores, o termo Darwin Core proposto e a
   definição dele em português. Confira e corrija o termo, ou escreva `ignorar` para deixar a coluna de fora.
   "Automático" quer dizer que o portal tem certeza; "sugerido, confirme" e "responda" pedem a sua decisão.
3. **Nomes de parasitos** (só no modo hospedeiro): marque os nomes válidos e corrija a grafia, se preciso.
   Abreviações e anotações não são nomes.
4. Às vezes: o hemisfério das coordenadas sem S/N e W/E, a zona e o datum de coordenadas UTM, e se o país ou a UF
   citados no texto da localidade podem ser usados.

Clique em **Salvar respostas** quantas vezes precisar. Quando não faltar nada, baixe o **relatório do mapeamento
(.xlsx)** para conferir e clique em **Enviar para aprovação**. A coordenação confere cada planilha; você recebe um
aviso quando ela for aprovada, e as sugestões da coleção aparecem no painel a partir da rodada seguinte. Os dados
não são publicados: servem só para gerar as sugestões. Espécimes que já estão no IPT da mesma instituição valem
pelo IPT. Um novo envio da mesma coleção substitui o anterior e reaproveita as suas respostas.

## 3. Ver as sugestões

Em **Sugestões**, os números no alto separam os itens em:

| Situação | O que quer dizer |
|---|---|
| **pendentes** | ainda sem resposta, ou marcados "Vou verificar" |
| **respondidas** | você (ou outra pessoa da mesma coleção ou grupo) já respondeu |
| **resolvidas** | o dado mudou e a sugestão deixou de valer |
| **todas** | tudo junto |

Cada linha mostra o código e o tipo da sugestão, a **confiança** (alta, média, baixa ou informativa), o registro
(número de tombo e nome) ou o táxon, a UF, o detalhe e, quando existe, o link para o registro no GBIF. A marca
**nova** indica um item que apareceu nesta rodada; **evidência nova**, um item que você já tinha recusado e
voltou porque a evidência mudou.

Use o filtro por tipo e a busca (nome, tombo) para achar itens. A lista vem ordenada por confiança.

**Coordenadores do CTFB: vouchers para citar no catálogo.** Cada sugestão de espécie nova para o Brasil (CTFB-01)
ou de UF nova (CTFB-02, CTFB-03) traz, no detalhe, um quadro **Voucher(s) para citar no CTFB** com até três
espécimes-testemunho daquela espécie (ou daquela espécie naquela UF): instituição, coleção e número de catálogo,
cada um com o link do registro no GBIF. **Se aceitar a sugestão, cite no CTFB pelo menos um desses números de
catálogo**: é o que justifica a presença da espécie no Brasil ou na UF. Os mesmos vouchers estão no relatório e na
planilha (coluna "vouchers (citar no CTFB)"). "Sem catalogNumber publicado" quer dizer que a coleção ainda não
publica o número desse espécime no IPT; "nenhum voucher publicado", que nenhum registro aproveitável traz o número.

Nos **nomes novos** (CTFB-01), abaixo dos vouchers há o quadro **Série de espécimes**: clique para ver todos os espécimes
que usam o nome, agrupados por coleção, com o material-tipo (holótipo, parátipo…) entre parênteses quando a coleção o
publica. A série completa, um espécime por linha, está na aba **Serie de especimes** da planilha.

![Vouchers no painel do coordenador (dados fictícios)](img/portal_vouchers.png)

## 4. Responder

Em cada linha, escolha uma resposta e clique em **Salvar**:

| Resposta | Quando usar | O que acontece |
|---|---|---|
| **Aceito** | concorda e vai ajustar, ou já ajustou por causa da sugestão | sai das pendências |
| **Discordo** | tem outra opinião ou sabe que o dado está certo; escreva uma justificativa curta | sai das pendências e **não volta**, a menos que a evidência mude; a justificativa chega ao coordenador do grupo no CTFB com o nome da coleção, não o seu |
| **Já corrigido** | o dado já está certo na base interna, mas o IPT ainda não foi republicado | sai das pendências |
| **Vou verificar** | precisa olhar o espécime ou a literatura | continua nas pendências, marcado |

Responder é opcional. Não responder nunca conta como atraso. Você pode mudar a resposta quando quiser.

**Preferiu a planilha?** Baixe a planilha (veja abaixo), preencha as colunas **resposta** e **justificativa** da
aba **Sugestões** e envie o arquivo em **Enviar planilha preenchida**, no painel.

## 5. Baixar o relatório e a planilha

No painel:

- **Baixar relatório (HTML):** resumo da rodada e as sugestões mais importantes, para ler ou imprimir;
- **Baixar planilha (.xlsx):** todas as sugestões, com as suas respostas;
- **Relatório completo da rodada:** quando existe, o relatório detalhado gerado no processamento mensal.

Os arquivos são gerados na hora e já trazem as respostas que você deu.

## 6. Escolher como e quando receber

Em **Como receber**:

1. **Aviso das novidades:** só no painel, quando você quiser (nenhum e-mail), ou por e-mail, com um resumo do
   que mudou.
2. **Frequência do e-mail:** mensal, trimestral, semestral ou anual. Os dados mudam uma vez por mês. Se não
   houver novidade desde o último resumo, nada é enviado.
3. **Relatório e planilha:** você baixa no painel, ou eles vêm anexados ao e-mail de resumo.

Clique em **Salvar**. Você pode mudar a qualquer momento.

Fora o convite inicial, o portal não envia nenhum e-mail sem a sua escolha.

## 7. Privacidade e exclusão da conta

O portal guarda só o necessário: e-mail, nome, ORCID (se usado), o seu cadastro, as preferências e as respostas.
Não há senhas. Os detalhes estão em **Privacidade**, no rodapé.

Para sair do portal, vá em **Como receber**, digite `EXCLUIR` e confirme. Apagamos o seu e-mail, nome, cadastro e
preferências. As respostas já dadas ficam, sem ligação com você, porque já ajudam a coleção e o CTFB.

## Perguntas frequentes

**O link de entrada expirou ou já foi usado.** Peça outro na página inicial.

**Não recebi o link.** Confira a caixa de spam e se o e-mail está certo. Por segurança, o portal limita os pedidos
a alguns por hora.

**Meu cadastro está pendente há dias.** Responda ao e-mail do convite ou escreva para a coordenação do CTFB.

**Discordo de uma sugestão porque a taxonomia do grupo mudou.** Use **Discordo** e cite a referência na
justificativa. O coordenador do grupo no CTFB vê a discordância e pode atualizar o catálogo.

**Corrigi o dado, mas a sugestão continua aparecendo.** O portal lê o que está publicado no IPT. Republique o
recurso; na rodada seguinte o item passa a **resolvida**. Enquanto isso, marque **Já corrigido**.

**Sou curador e também coordenador.** Cadastre os dois; o painel mostra as sugestões dos dois papéis juntas.

**Enviei uma planilha. Por que algumas sugestões não aparecem para ela?** Dados de planilha não estão no GBIF e não
têm metadados; por isso algumas verificações não são feitas. O relatório traz, na seção "Dados recebidos por
planilha", a tabela do que foi feito, do que foi feito em parte e do que falta (e qual campo faltou).
