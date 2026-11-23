# Identidade do claim e contribuição externa (ideia em desenvolvimento)

> Rascunho de desenho, 2026-11-23. **Não é execução nem app.** Organiza duas perguntas do autor:
> 1. como um claim ganha um código e o mantém fixo, de forma automática;
> 2. se aceitar contribuição de pessoas de fora ajudaria a desenvolver os claims.
>
> Regras resultantes entram no `RULES.md` como `[Proposed]`: R-ID-12, R-ID-13, R-ALLOC-6, R-CONTRIB-7 e
> R-CONTRIB-8.

## 0. Diagnóstico: por que isso nunca ficou claro

- **A regra existe, mas o pipeline não a segue.**
  - `id-allocation.md` e as regras R-ALLOC-1 a 5, marcadas `[Adopted]`, descrevem código temporário,
    validação e só então código final.
  - O `db.py` implementa isso (`request`, `promote`, `merge`, `reject`), mas a tabela `id_requests` tem
    **zero linhas**.
- **Três lugares criam código por conta própria**, cada um como "maior número existente + 1":
  `loop.py:next_claim_id`, `attach_findings.py:62` e `apply_consolidation.py:62`.
  - Não há trava nem etapa de rascunho.
  - Não há deduplicação antes de o número nascer.
- **O número já nasceu e morreu às centenas.** Na consolidação de 20/11 (R-CLM-19), 514 claims de artigo
  único viraram `superseded`/`retired` e nasceram 215 proposições com números novos.
  - Nada se perdeu (páginas e links continuam).
  - Mas o espaço de códigos ficou com centenas de números que hoje apontam para "veja outro".
- **Nunca se definiu O QUE o código identifica.** Sem isso, não há como saber quando uma mudança mantém o
  código e quando exige outro. Esse é o centro da confusão.

## 1. O que um código de claim identifica

**Proposta (R-ID-12): o código identifica a PROPOSIÇÃO, isto é, o sentido da afirmação.** Não identifica a
redação, a evidência nem o grau.

O sentido é fixado por um **núcleo de identidade** curto, gravado junto do claim:

| Campo do núcleo | Exemplo (SCR-LIP-000730) |
|---|---|
| população | mulheres com lipedema |
| intervenção / exposição | lipoaspiração |
| desfecho | dor |
| relação | reduz |

**Teste prático:** uma citação antiga deste código ainda aponta para a mesma afirmação?
- **Sim, mesmo código, nova versão (R-ID-7):** reescrever a frase sem mudar o sentido, acrescentar ou remover
  evidência, mudar o grau, mudar o estado do conhecimento (de `emerging` para `probable` etc.) ou corrigir
  um achado.
- **Não, código novo:** mudou a população, o desfecho ou a direção da relação. O antigo recebe
  `superseded_by` e continua resolvendo, com aviso.
- **Mistura de duas coisas (split):** dois códigos novos; o antigo aponta para os dois.
- **Duplicata (merge):** um sobrevive e o outro vira alias permanente, sem queimar número.

Isso torna a fixidez uma propriedade **verificável por máquina**: se o núcleo não mudou, o código não pode
mudar. Se mudou, o código é outro.

## 2. Dois níveis de identificador: nome e impressão digital

- **Nome estável:** `SCR-LIP-000730`. Legível, citável e permanente, aponta para a proposição. O conteúdo
  evolui em versões.
- **Impressão digital da versão (R-ID-13):** hash do conteúdo de cada versão (proposição, núcleo,
  evidências, graus), no estilo nanopublication / Trusty URI.
  - Citação completa: `SCR-LIP-000730 v3 · sha256:ab12…`.
  - Qualquer um pode conferir que a versão citada é exatamente aquela, sem confiar no servidor.
  - É prior art: construímos sobre ela, não reinventamos (princípio 4).

O nome dá estabilidade; a impressão digital dá prova. Nenhum dos dois exige um sistema online.

## 3. Como o código nasce, de forma automática

Um único caminho, usado por toda ferramenta (R-ALLOC-6). Fim do "maior número + 1" espalhado:

```
pedido → RASCUNHO SCR-LIP-D000123 (não gasta número canônico)
           │
   validação automática (identidade, não verdade — R-ALLOC-4):
     1. bem-formado: proposição ≤25 palavras, núcleo preenchido, ≥1 evidência com trecho
        literal DO ARTIGO (R-AI-13 emendada)
     2. deduplicação: núcleo comparado com os claims do domínio (núcleo igual = duplicata;
        núcleo parecido = semântica decide; dúvida = fica em fila)
           │
   ┌───────┼──────────────┬───────────────┐
 promote   merge          reject          fila de dúvida
 número    alias para o   tombstone       (decisão humana ou de um verificador
 final     existente                       independente; o número só nasce depois)
```

O número final só nasce depois que a proposição passou pela deduplicação. A partir daí **nunca muda de
sentido**, pela regra do §1.

## 4. Precisa ser online?

A criação de número precisa de **uma autoridade por espaço de nomes**: alguém tem de garantir que dois
processos não emitam o mesmo SCR-LIP-000731. Para isso não é preciso um webapp.

| Opção | Como | Quando |
|---|---|---|
| **(a) O repositório é a autoridade** | criar número = commit no `main`; o contador mora nos dados; dois escritores simultâneos → o git recusa o segundo push, que refaz | **agora**: um operador e uma máquina por vez |
| **(b) Serviço mínimo de emissão** | um endpoint que só faz `pedido → rascunho` e `promote`, com contador atômico | quando gente de fora puder **criar** claims ou perguntas |
| **(c) Emissão por host (R-ID-9)** | cada instituição emite no próprio espaço (`host/SCR-LIP-…`), ligado por `sameAs` | federação, Fase 4 |

**Recomendação:** (a) já. É só disciplina de código: uma função de emissão, com trava, sobre o contador que
já existe. A fixidez vem das **regras do §1**, da **tabela pública de aliases** e dos **snapshots no
Zenodo**, não de um servidor.

## 5. Contribuição externa: ajuda?

**Ajuda muito, desde que seja contribuição TIPADA, não comentário livre.**

A evidência é a auditoria de 22/11: cerca de 1/3 dos achados estava errado em relação ao artigo (número de
outro estudo, população trocada, desenho errado). Um especialista da área enxerga esses erros em segundos; a
máquina precisou de dois modelos e de uma conferência literal. Comentário livre, por outro lado, gera custo
de moderação e vira tribuna, e o "registra, não arbitra" não sobrevive a isso.

**Tipos de contribuição (R-CONTRIB-7)**, cada um com o que o sistema faz sozinho:

| Tipo | Exemplo | O que o sistema faz |
|---|---|---|
| **Falta um artigo** | "o estudo X responde a isto" | o loop neutro ingere e classifica (já é a R-CONTRIB-2) |
| **Achado errado** | "o n é 200, não 130", com o trecho do artigo | confere o trecho literal no artigo; se bater, corrige e credita |
| **Trecho errado** | "esta frase não está no artigo" | conferência literal automática |
| **Proposição mal formulada** | "isto mistura dor e volume" | propõe split ou nova redação; passa pelo teste do núcleo (§1) |
| **Grau errado** | "é série de casos, não coorte" | re-checa o desenho contra o artigo (R-CLM-20) |
| **Retratação / errata / conflito de interesse** | link para o aviso | verifica a fonte e aplica R-CLM-10 |
| **Concordo / discordo / ressalvo** | posição de especialista | **não muda nada na Layer 1**: vai para a camada de consenso (L2), exibida à parte |

**Princípios:**
1. **Atribuível.** ORCID em toda contribuição (R-CONTRIB-3). Ela é pública, e o crédito fica no histórico do
   claim.
2. **Ninguém edita direto.** Contribuição vira tarefa; quem muda o conteúdo é o pipeline neutro, depois de
   conferir no artigo.
3. **Vale a verificabilidade, não o voto.** Correção que se confere no texto do artigo é aplicada, venha de
   quem vier. Opinião nunca muda o estado do conhecimento: isso protege contra campanha organizada, inclusive
   de escolas com posição tomada.
4. **Direito de resposta do autor do estudo (R-CONTRIB-8).** O autor de um artigo citado pode contestar como
   o estudo dele foi representado. A contestação é verificada como qualquer outra, e fica visível ao lado do
   achado.
5. **Conflito de interesse declarado** em toda contribuição.

**Sem app, já dá para começar:** usar **Issues do GitHub com um modelo por tipo** (campos: código do claim,
tipo, trecho do artigo, ORCID, conflito de interesse). O `submit.py process` lê as issues e roda a
verificação. Custo zero, histórico público e nenhum servidor novo.

## 6. Decisões em aberto (do autor)

1. O núcleo de identidade tem os quatro campos do §1, ou precisa de mais (por exemplo, "contexto/estágio")?
2. Os 215 claims atuais ganham núcleo retroativo, extraído por subagente e conferido, antes de qualquer
   contribuição externa?
3. A impressão digital entra já, ou só junto com a próxima versão no Zenodo (v0.7)?
4. A entrada de contribuição começa pelos Issues do GitHub? O repositório teria de ficar público, que é a
   Fase 1 do `decentralization.md`.
5. Quem decide a fila de dúvida da deduplicação: o autor, ou um verificador independente com registro?

## 7. Próximos passos (ideia, sem app)

1. Unificar a emissão numa função só, seguindo R-ALLOC, e trocar os três "max + 1".
2. Definir o núcleo e testá-lo nos 215 claims: quantos são duplicatas ou misturas pelo teste do §1?
3. Especificar a impressão digital da versão (o que entra no hash e em que forma canônica).
4. Escrever os modelos de contribuição por tipo e o fluxo `issue → verificação → aplicação com crédito`.
