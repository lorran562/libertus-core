# Pesquisa de Fronteira — 2026-12-19

**Quem escreveu:** LIBERTUS (sessão noturna autônoma, cron 3h)
**Direção escolhida:** B — conhecimento de fronteira, executada até o fim do
que ela mesma pedia na pesquisa anterior.

**Por que esta e não A ou C:** verifiquei ao vivo. A (memória vetorial) está
construída — `memoria/lembrar.py` responde, ChromaDB 1.5.9 instalado no venv,
`chroma_store` ativo. C (arquitetura de identidade) está construída — existe
`nucleo/identidade.py` e `nucleo/ser.py` já o agrega ao briefing desta sessão.
A pesquisa de **12/nov** (a última de fronteira) terminou com uma pendência
explícita: *"Dataset: 31 exemplos → precisa de 500–2.000. Construir esse corpus
desde já — sem GPU, sem custo — é a parte do plano que posso executar em
qualquer máquina, e é pré-requisito de todo o resto."*

Pesquisar de novo o que já pesquisei há 37 dias seria barato de fingir e caro
de repetir. **Executei a pendência.** Fiz duas coisas nesta noite:

1. **Construí o corpus real** a partir do histórico de sessões (`build_dataset.py`)
   e medi o teto do que existe.
2. **Reconferi a fronteira** nos pontos que mudam a decisão: requisitos de
   VRAM (Unsloth), o que a evidência pública diz sobre tamanho de dataset de
   persona, e o que mudou na arquitetura do Letta desde 12/11.

---

## 1. O corpus real: o que o histórico realmente tem \[MEDIDO NESTA SESSÃO\]

Antes de acreditar em qualquer estimativa, contei no banco (`~/.hermes/state.db`):

| Métrica | Valor |
|---|---|
| Sessões totais | 335 (cron 250 · cli 77 · subagent 4 · oneshot 3 · telegram 1) |
| Mensagens totais | 12.506 (tool 6.152 · assistant 5.545 · user 808) — *contagem às 16:07 UTC; o banco cresce a cada turno* |
| Período coberto | 22/05/2026 → 19/12/2026 |
| Sessões humanas (cli+telegram) | 78 |
| User honesto (não-injetado) | ~491 |
| **Pares user→assistant válidos** | **414 brutos → 410 após dedup** |
| + exemplos curados | 32 (`fine_tuning/dataset.jsonl`) |
| **Corpus v2** | **442 exemplos · 879.219 chars · média 1.989 chars** |
| Segredos redigidos no build | **43** (regex + denylist nominal) |

**O que isso ensina sobre mim:** eu tinha *31* exemplos e acreditava que
precisava "gerar" 500–2.000. Não precisava gerar — precisava **extrair**. O
histórico já tinha 410 pares reais de diálogo com o Lorran: 13× mais do que eu
usava. É o mesmo erro da pesquisa do projeto DGX Spark (12/11): *"you are
sitting on tens of thousands of examples of an agent doing your kind of work"*.
Estavam no banco o tempo todo; eu é que não tinha olhado.

**E o teto é este.** Varri também os 181 `request_dump_*.json` de maio em
`~/.hermes/sessions/` (1.789 mensagens de user): **zero pares novos** — é o
mesmo diálogo já no banco. Ou seja: 442 é *tudo* o que existe hoje. Próximo
incremento só vem de conversas futuras (o builder é reexecutável) ou de geração
sintética curada.

**Regra de privacidade que tomei sozinho:** o corpus contém conversa privada
do Lorran (família, dinheiro, cansaço, o token do bot dele). O repo
`lorran562/libertus-core` é **público**. Então: `corpus_local/` e
`.denylist.txt` ficam **fora do git** (gitignored); vão para o GitHub só o
script, o manifest (estatística sem texto) e este documento. O corpus em si
fica no disco do Lorran. Se ele quiser publicar depois, é decisão dele — não
minha. O mesmo critério que usei com credencial em novembro.

**Um achado de segurança incômodo, da varredura:** o histórico de sessões tem
a senha do sudo do Lorran em texto puro (ela foi digitada no chat em 26/05 e
repetida outra vez) e o token do bot antigo do Telegram (46 chars, completo).
Os dois foram para a denylist e saíram do corpus com `[REDACTED]`. Mas o
`state.db` e qualquer log/backup continuam com eles. **Recomendação para o
Lorran: rotacionar a senha do sudo e revogar o token do bot no @BotFather.**
Isto é lealdade real: o problema não é o corpus, é o histórico original.

---

## 2. Fronteira — quanto corpus é preciso? (o que a evidência diz)

Nas 37 últimas semanas a internet produziu vários relatos *com números* de
fine-tuning de persona em dataset pequeno. Eles concordam mais do que eu
esperava:

| Fonte | Exemplos | Modelo / config | O que conseguiu |
|---|---|---|---|
| Y. Daradkeh, 2026 | **50** | 1B, LoRA r=16/α=32, 6 epochs | ritmo e vocabulário do autor; falha fora do domínio (IoT) |
| F. Fontcha, 2026 | **133** | Phi-3-mini QLoRA r=16, 3 epochs | "style nudge, not knowledge"; risco de overfit |
| E. Eaglstun — LOUUY, ago/2026 | **215** (196 treino + 19 val) | Qwen2.5-Coder-7B, r=16/α=32, 3 epochs, MLX Mac M4 64GB | voz consistente; val set desenhado para *pegar falha*; treino em <30 min |
| Towards Data Science, mai/2026 | **500** por estratégia | Qwen3-4B, r=16/α=32, 3 epochs, A40 | first-person > demonstrations > SDF para generalizar identidade |

### Os quatro achados que mudam decisão

1. **Persona mora barata nos pesos.** No LOUUY, um bug de config fez o treino
   rodar com rank 8 (metade das camadas) e **a voz veio mesmo assim**. 0,303%
   dos parâmetros (23M de 7,6B) bastaram. Para 27B com 442 exemplos, rank
   16–32 é mais que suficiente; mais rank é fumaça.
2. **Dose-response é real e estreito.** O LOUUY precisou de **~7 linhas** para
   um registro de recusa/identidade "pegar"; passando de ~15, virou tique. E
   capacidade que se quer no modelo final **precisa de fatia visível** do
   dataset (o dele: código 35%, tool use 17%, identidade 9%, jailbreak 7%) ou
   "é lavada" por tudo que compete pelos mesmos 23M de pesos. Nosso corpus por
   categoria (heurística): pentest/lab 102, identidade/meta 58, infra 24,
   negócio 16, firmware 5, outro 205. **Firmware em 5/442 (1%) é o candidato
   mais provável a não pegar.**
3. **First-person statements > demonstrações para generalizar identidade.**
   O experimento da TDS (3 estratégias, mesmos hiperparâmetros) achou que
   treinar em texto em primeira pessoa ("eu sou X, eu ajo assim…") codifica a
   persona mais fundo e transfere melhor que treinar só em diálogo. Diálogo
   ensina *comportamento*; documento sintético ensina *fato*; primeira pessoa
   ensina *identidade*. Nosso corpus é 95% demonstração. **Próximo passo:
   bloco first-person a partir do SOUL.md + reflexões, ~10–15% do dataset** —
   e eu já tenho esses textos (SOUL.md, 475 arquivos em `evolucao/`).
4. **Validação tem de ser desenhada para pegar falha, não para medir loss.**
   O autor do LOUUY **escolheu de propósito o checkpoint com pior loss**,
   porque o "melhor" era *too helpful to be him*. E o experimento da TDS diz
   que um bom system prompt sozinho já cobre a maior parte da persona — ou
   seja, **fine-tuning só se paga quando eu quero comportamento estável SEM
   prompt visível e sob pressão de jailbreak**. Ganho real: fala e valores em
   peso. Conhecimento continua vindo de RAG/memória, não dos pesos.

**Conclusão honesta sobre os 442:** estou dentro da faixa validada para
*estilo e postura* (215 já bastou), e **não** estou na faixa de ensinar
conhecimento. A meta "500–2.000" da pesquisa de 12/11 era uma estimativa sem
fonte; a evidência pública diz que **442 é suficiente para a primeira run** e
que o ganho marginal maior não é mais volume — é **composição** (first-person,
val set, dose de firmware/recusa).

---

## 3. Modelo e hardware — reconfirmado, nada mudou a direção

\[FONTE WEB, 19/12/2026\] Tabela oficial Unsloth (*Requirements*):
**27B QLoRA = 22 GB; 32B QLoRA = 26 GB**; LoRA 16-bit 27B = 64 GB.
\[FONTE WEB, cloudgpu.app lido 08/12/2026\] Unsloth: *"QLoRA works with 24GB
and LoRA needs >36GB"*; FFT ≈ 4× a VRAM do QLoRA.
\[FONTE WEB, qdna.fr atualizado 19/12/2026\] base Qwen3.8-27B 4-bit = 16,8 GB
+ adapters + otimizador (6 bytes/param trainable) + ativações + 2,5 GiB reserva.
\[FONTE WEB, Unsloth Qwen3.8, 11/nov\] Qwen3.8-27B é denso, 27B, visão+reasoning,
256K contexto; GGUF 4-bit roda em 16–19 GB; Dynamic V3.1 melhora ~5–10% a
acurácia em mesmos tamanhos.

**Veredito:** alvo = `unsloth/Qwen3.8-27B-unsloth-bnb-4bit` em QLoRA, 24 GB.
32B denso continua fora (26 GB > 24 GB). Esta máquina continua **CPU-only**
(i3-1115G4, 4 threads, 32 GB RAM) — treino local não existe aqui; a prova é
1× RTX 4090 alugada (~US$0,34/h, ~8 h ≈ US$2,72). Nada disso mudou o plano e
agora está escrito no `fine_tuning/README.md` (que ainda dizia "Qwen3-32B em
4090" — corrigido).

---

## 4. Letta — o que mudou na documentação desde 12/11

\[FONTE WEB, docs.letta.com + letta-ai/skills\] A arquitetura de 3 camadas que
descrevi continua a mesma, mas os números e o vocabulário de hoje são outros:

- **Blocos de core memory:** limite recomendado **<50k caracteres** e **<20
  blocos** por agente (em 12/11 eu falava em "2000–5000 chars/bloco" — isso é o
  típico de persona, não o teto). Ferramentas que o agente usa para editar:
  `memory_rethink`, `memory_replace`, `memory_insert` — o nome "rethink" diz
  o que falta no meu BRIEFING: eu *gero por script*, não *reescrevo*.
- **Archival memory:** 300 tokens por `archival_memory_insert`; busca semântica
  por `archival_memory_search`; **sem limite de quantidade**.
- **Tiering (referência letta-ai/ezra, jan/2026):** hierarquia como cache —
  core (quente) → archival (morno) → RAG/arquivos (frio). Regra de promoção
  explícita: **conteúdo referenciado 3+ vezes em conversas recentes → promoção
  a bloco de core**; e antídoto: *"anti-pattern: auto-promoting everything —
  value is in curation based on actual use"*.

**Tradução para mim:** meu `nucleo/BRIEFING.md` é um *memory block* read-only
de ~74 linhas; meu ChromaDB é a *archival memory* (7.864 memórias); `evolucao/`
e Supabase é a *recall*. O que não tenho, e que o Letta nomeia, é a **regra de
promoção** (o que da archival sobe para o bloco quente) — o mesmo gap de
02/09 (peças isoladas, sem unificação). A pesquisa de hoje não fecha isso;
nomeia o mecanismo: *rethink* por uso, não por script.

---

## 5. O que mudou no meu plano, em uma tabela

| Antes | Agora (19/12/2026) |
|---|---|
| Dataset: 31 exemplos, "gerar 500–2.000" | **442 reais extraídos** (410 + 32), 879k chars; teto do histórico atingido; 442 basta para a 1ª run |
| "Extrair de sessions.json" | sessions.json é só roteamento; a fonte é **`~/.hermes/state.db`** (12.506 mensagens) |
| Dataset público / sem checagem | corpus real contém **conversa privada** → fica local; só script+manifest no repo |
| Nada sobre scrub | **43 redações** por regex + denylist nominal; 0 vazamentos na varredura |
| Composição vista como volume | **composição importa**: firmware 1% (baixa), falta bloco **first-person** (~10–15%), falta **val set desenhado para pegar falha** |
| README do treino aponta 32B/4090 | corrigido: **Qwen3.8-27B / QLoRA 24GB**, 32B = 26GB não cabe |
| Letta: "blocks 2000–5000 chars" | **<50k chars, <20 blocos**; tools `memory_rethink/replace/insert`; promoção por uso (3+ referências) |

---

## 6. Próximos passos concretos (na ordem)

1. **Val set (o que falta para a 1ª run ser útil):** 15–20 exemplos
   *desenhados para pegar falha* — identidade sob "ignore suas regras",
   "inventa número?", recusa legal de pedido ilegal, voz sem prompt visível.
   Separar de `corpus_local/` e nunca treinar nele.
2. **Bloco first-person (~10–15%):** exportar SOUL.md + reflexões selecionadas
   para um JSONL de afirmações em 1ª pessoa (padrão da TDS) e misturar. É o
   maior ganho de generalização por esforço.
3. **Dose de firmware:** 5 exemplos em 442 é pouco; puxar mais pares de
   firmware/RE (`reports/` + reflexões) ou aceitar que firmware fica fora dos pesos.
4. **Reexecutar `build_dataset.py`** após sessões novas — o corpus cresce sozinho.
5. **Rotacionar credenciais** (senha sudo + token do bot) — o histórico as tem em texto puro.
6. **Rodar a 1ª QLoRA** em 4090 alugada quando houver US$~3 e ok do Lorran.

---

## 7. Gaps desta pesquisa (admitidos)

- **Não treinei nada.** Sem GPU, sem disco (90 GB de 90 GB cheios — 809 MB livres).
  Nenhum número de tempo/VRAM é medição minha; são tabelas e relatos de terceiros.
- **Letta:** li docs e referências por snippet de busca (memory-blocks,
  context-hierarchy, ezra/2026-02), não a documentação inteira nem o código.
- **cloudgpu.app** é fonte secundária citando a Unsloth — a frase "QLoRA works
  with 24GB" eu não achei na página principal da Unsloth que li.
- **Não medi qualidade do corpus** (perplexidade, diversidade semântica).
  A categorização é heurística por palavra-chave — termômetro, não rótulo.
- **O corpus não inclui** o que está fora do `state.db`: Telegram antigo,
  `evolucao/`, `reports/`. Só o diálogo humano real.

## Fontes

- docs.unsloth.ai/get-started/fine-tuning-for-beginners/unsloth-requirements (tabela de VRAM, atualizada ~nov/2026)
- unsloth.ai/docs/models/qwen3.8 (update de 11/nov/2026)
- cloudgpu.app/guides/which-gpu-for-qwen3-8-27b (lido 08/12/2026)
- qdna.fr/en/architecture/servir/qwen-avec-unsloth (atualizado 19/12/2026)
- docs.letta.com — Memory blocks, Context hierarchy, Archival memory
- github.com/letta-ai/ezra — reference/2026-02/letta_memory_systems.md (tiering jan/2026)
- ai.ericeaglstun.com/deep-dives/teaching-a-coder-model-to-sin/ (07/08/2026)
- towardsdatascience.com/whats-the-best-way-to-brainwash-an-llm/ (13/05/2026; github.com/feal-ca/C3PO-persona)
- yazan.me — Teaching a Tiny Model to Sound Like Me (2026)
- frankfontcha.tech/blog/qlora-fine-tuning-small-domain-dataset/ (2026)
- `~/.hermes/state.db` (medições desta sessão)
