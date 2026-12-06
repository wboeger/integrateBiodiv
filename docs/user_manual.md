# User manual: Collections ↔ CTFB portal

For curators of zoological collections and coordinators of the Taxonomic Catalogue of the Brazilian Fauna (CTFB).
The portal's screens are in Portuguese; this manual gives the Portuguese label of each button in **bold**.

## What it is for

Every month, the system compares the data that collections publish on their IPTs with the CTFB and checks the
results against GBIF. The comparison produces **suggestions**:

- **for curators:** names that the CTFB treats as synonyms, spelling, coordinates that fall outside Brazil, typical
  georeferencing errors, Darwin Core and IPT publication fixes (codes COL-01 to COL-11);
- **for CTFB coordinators:** species, state distributions (also from the sea, by coastal state), river basins, marine biogeographic domain, marine substrate and type material that collections document and the catalogue does not
  yet list, little-adopted synonymies and gaps in the collections (codes CTFB-01 to CTFB-11).

They are suggestions, never requirements. Your taxonomic opinion may differ, and that is legitimate. The CTFB is the
reference for comparison, and GBIF only corroborates a signal or not; it does not decide.

## 1. Sign in

1. Open the portal and type your **institutional e-mail**.
2. Click **Receber link de entrada** (receive sign-in link). You get an e-mail with a link that is valid for
   30 minutes and only once.
3. Open the link. There is no password to create or forget.
4. The first time, confirm your name and agree to the **privacy notice** (aviso de privacidade).

If ORCID is enabled, you can also click **Entrar com ORCID**. The first time, the portal asks for your e-mail to
link your iD to the account.

If you received the invitation by e-mail, use the same address: your registration will already be in place.

## 2. Register your collection or your taxa

Go to **Meu cadastro** (my registration).

**Curator:** paste the address of the collection's resource on the IPT, for example
`https://ipt.sibbr.gov.br/sibbr/resource?r=resource_name` (it is in the browser's address bar when you open the
resource on the IPT). If the collection has more than one resource, register each one.

- If your e-mail is among the contacts in the resource metadata (EML), you are confirmed at once.
- If it is not, the request stays **pendente** (pending) until the coordination checks it. You get an e-mail with
  the answer.
- If the collection is not yet in the monthly run, it enters the next one, after the check.

**CTFB coordinator:** enter one taxon at a time, at any rank (order, superfamily, family…), such as `Siluriformes`
or `Coccinelloidea`. You will see only the suggestions within those taxa. The CTFB general coordination confirms.

One person can have both roles. To remove a resource or taxon, click **remover**.

## 3. See the suggestions

In **Sugestões**, the numbers at the top split the items into:

| Status | Meaning |
|---|---|
| **pendentes** (pending) | not yet answered, or marked "Vou verificar" |
| **respondidas** (answered) | you (or another person of the same collection or group) already answered |
| **resolvidas** (resolved) | the data changed and the suggestion no longer applies |
| **todas** (all) | everything |

Each row shows the code and type of suggestion, the **confidence** (alta, média, baixa or informativa: high,
medium, low or informative), the record (catalogue number and name) or the taxon, the state, the detail and, when
available, a link to the record on GBIF. The tag **nova** marks an item that appeared in this run; **evidência
nova** marks an item you had declined that came back because the evidence changed.

Use the filter by type and the search box (name, catalogue number) to find items. The list is sorted by confidence.

**CTFB coordinators: vouchers to cite in the catalogue.** Every suggestion of a species new to Brazil (CTFB-01) or
of a new state (CTFB-02, CTFB-03) shows, in its detail, a box **Voucher(s) para citar no CTFB** (vouchers to cite in
the CTFB) with up to three voucher specimens of that species (or of that species in that state): institution,
collection and catalogue number, each linked to the record on GBIF. **If you accept the suggestion, cite at least one
of these catalogue numbers in the CTFB**: it is what justifies the species' presence in Brazil or in that state. The
same vouchers are in the report and in the spreadsheet (column "vouchers (citar no CTFB)"). "Sem catalogNumber
publicado" means the collection does not yet publish that specimen's number on its IPT; "nenhum voucher publicado"
means no usable record carries a number.

For **new names** (CTFB-01), below the vouchers there is a **Série de espécimes** (specimen series) box: click it to see
every specimen that uses the name, grouped by collection, with type material (holotype, paratype…) in brackets when the
collection publishes it. The full series, one specimen per row, is in the **Serie de especimes** sheet of the spreadsheet.

![Vouchers on the coordinator's dashboard (fictitious data)](img/portal_vouchers.png)

## 4. Answer

In each row, choose an answer and click **Salvar** (save):

| Answer | When to use it | What happens |
|---|---|---|
| **Aceito** (accept) | you agree and will fix it, or already fixed it because of the suggestion | leaves the pending list |
| **Discordo** (disagree) | you hold another opinion or know the data are right; write a short justification | leaves the pending list and **does not come back** unless the evidence changes; the justification reaches the group's CTFB coordinator with the collection's name, not yours |
| **Já corrigido** (already fixed) | the data are already right in your internal database, but the IPT has not been republished | leaves the pending list |
| **Vou verificar** (will check) | you need to look at the specimen or the literature | stays pending, marked |

Answering is optional. Not answering is never counted as late. You can change an answer at any time.

**Prefer the spreadsheet?** Download it (see below), fill in the **resposta** and **justificativa** columns of
the **Sugestões** sheet using the Portuguese answers above, and upload it with **Enviar planilha preenchida**
(send filled spreadsheet) on the dashboard.

## 5. Download the report and the spreadsheet

On the dashboard:

- **Baixar relatório (HTML):** summary of the run and the most important suggestions, to read or print;
- **Baixar planilha (.xlsx):** all suggestions, with your answers;
- **Relatório completo da rodada:** when available, the detailed report produced by the monthly run.

Files are generated on the spot and include the answers you have given.

## 6. Choose how and when to receive

In **Como receber** (how to receive):

1. **News:** only on the dashboard, whenever you want (no e-mail), or by e-mail, with a summary of what changed.
2. **E-mail frequency:** monthly, quarterly, every six months or yearly (mensal, trimestral, semestral, anual).
   The data change once a month. If nothing is new since the last summary, nothing is sent.
3. **Report and spreadsheet:** you download them on the dashboard, or they come attached to the summary e-mail.

Click **Salvar**. You can change this at any time.

Apart from the initial invitation, the portal sends no e-mail without your choice.

## 7. Privacy and deleting your account

The portal keeps only what it needs: e-mail, name, ORCID (if used), your registration, preferences and answers.
There are no passwords. Details are under **Privacidade**, in the footer.

To leave the portal, go to **Como receber**, type `EXCLUIR` and confirm. We delete your e-mail, name, registration
and preferences. Answers already given stay, unlinked from you, because they already help the collection and
the CTFB.

## The collection does not publish on an IPT yet: send a spreadsheet

Go to **Planilhas** (spreadsheets). Choose the file (`.xlsx`, `.xls` or `.csv`, no macros, up to 20 MB), enter the
institution acronym and the collection name and, if you agree, tick **"Autorizo que estes dados não publicados
gerem sugestões ao CTFB"** ("I authorise these unpublished data to generate suggestions to the CTFB"). Without this
tick, the spreadsheet produces suggestions only for your own collection. Then click **Enviar** (send).

The portal then asks a few questions:

1. **"O que cada linha da planilha representa?"** (what does each row represent?): a specimen (or lot) of the
   collection, or a host (or sample) the specimens came from. In the second case, the collection specimen is the
   parasite: each confirmed parasite name becomes a record, with the host noted on it. "Negativo" rows produce no
   record.
2. **Columns.** For each column the portal shows up to 5 example values, the proposed Darwin Core term and its
   definition (in Portuguese). Check and correct the term, or type `ignorar` to leave the column out.
   "automático" means the portal is sure; "sugerido, confirme" and "responda" need your decision.
3. **Parasite names** (host mode only): tick the valid names and correct the spelling if needed. Abbreviations and
   notes are not names.
4. Sometimes: the hemisphere of coordinates without N/S and E/W, the zone and datum of UTM coordinates, and whether
   the country or state named in the locality text may be used.

Click **Salvar respostas** (save answers) as often as needed. When nothing is missing, download the **mapping report
(.xlsx)** to check it and click **Enviar para aprovação** (send for approval). The coordination checks each
spreadsheet; you get a notice when it is approved, and the collection's suggestions appear in the dashboard from
the next run on. The data are not published: they are used only to generate suggestions. Specimens already on the
same institution's IPT count from the IPT. A new upload for the same collection replaces the previous one and
reuses your answers.

## Frequently asked questions

**The sign-in link expired or was already used.** Ask for another on the home page.

**I did not get the link.** Check your spam folder and the address. For security, the portal limits requests to a
few per hour.

**My registration has been pending for days.** Reply to the invitation e-mail or write to the CTFB coordination.

**I disagree with a suggestion because the group's taxonomy changed.** Use **Discordo** and cite the reference in
the justification. The group's CTFB coordinator sees the disagreement and can update the catalogue.

**I fixed the record, but the suggestion is still there.** The portal reads what is published on the IPT.
Republish the resource; in the next run the item becomes **resolvida**. Meanwhile, mark it **Já corrigido**.

**I am a curator and also a coordinator.** Register both; the dashboard shows the suggestions of both roles together.

**I sent a spreadsheet. Why are some suggestions missing for it?** Spreadsheet data are not on GBIF and have no
metadata, so some checks are not done. The report has a section "Dados recebidos por planilha" (data received by
spreadsheet) with a table of what was done, partly done and not done (and which field was missing).
