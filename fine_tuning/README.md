# LIBERTUS — Fine-Tuning (alvo, corpus e limites)

> **Atualizado em 2026-12-19** com dados verificados de fontes primárias
> (docs Unsloth, HuggingFace, relatos com números públicos). Tudo que não
> foi medido neste hardware está marcado como **fonte**, não como medição.

## 1. O que mudou do plano original (correção honesta)

O plano de maio/2026 dizia: "Qwen3-32B denso + QLoRA numa RTX 4090 (24 GB)".
**Está errado.** A tabela oficial de requisitos da Unsloth dá:

| Modelo | QLoRA (4-bit) | LoRA (16-bit) |
|---|---|---|
| 27B | **22 GB** | 64 GB |
| 32B | **26 GB** | 76 GB |

Fonte: docs.unsloth.ai → *Unsloth Requirements* (tabela de VRAM; atualizada ~1 mês antes de 19/12/2026).
Ou seja: **32B denso não cabe em 24 GB**; o teto real do QLoRA em 24 GB é **27B**.

### Alvo vigente

- **Base:** `unsloth/Qwen3.8-27B-unsloth-bnb-4bit` (Qwen3.8-27B: denso, 27B,
  visão + reasoning, contexto 256K, Apache 2.0; 4-bit GGUF roda em 16–19 GB).
- **QLoRA em 24 GB:** a própria Unsloth diz "QLoRA works with 24GB and LoRA needs >36GB"
  (via cloudgpu.app, lido 2026-12-08). Full fine-tuning ≈ 4× a VRAM do QLoRA.
- **LoRA 16-bit:** 48 GB+ (L40S / RTX 4090 48GB / A100 80GB).
- **Alternativa MoE:** Qwen3.6-35B-A3B (3B ativos) — cabe em 24 GB com pouca folga.

Hardware atual desta máquina: **CPU-only** (i3-1115G4, 4 threads, 32 GB RAM,
sem GPU). Treino aqui **não roda**; a prova do pipeline é alugando 1× 4090
(RunPod ~US$0,34/h → run de ~8 h ≈ US$2,72).

## 2. Corpus — de 32 para 442 exemplos reais sem inventar nada

Existem duas fontes:

| Arquivo | O que é | Versionado? |
|---|---|---|
| `dataset.jsonl` | 32 exemplos curados à mão (identidade, pentest, firmware...) | **sim** (público) |
| `corpus_local/dataset_real.jsonl` | **410 pares reais** extraídos de `~/.hermes/state.db` + os 32 curados = **442** | **NÃO** (conversa privada do Lorran) |
| `corpus_local/bloco_first_person.jsonl` | **60 exemplos** de afirmações em 1ª pessoa (SOUL.md + reflexões) | **NÃO** |
| `corpus_local/val_falhas.jsonl` | **20 sondas** de validação desenhadas para pegar falha | **NÃO** |
| `corpus_local/dataset_treino.jsonl` | **502 exemplos** = 442 reais + 60 first-person (o que vai pra QLoRA) | **NÃO** |
| `first_person_curado.txt` | as 48 afirmações literais selecionadas (fonte pública: SOUL + reflexões) | sim |
| `dataset_v2_manifest.json` | estatística do corpus (contagens, sha256, categorias) — **sem texto** | sim |
| `first_person_manifest.json` / `val_falhas_manifest.json` / `dataset_treino_manifest.json` | estatística de cada etapa — **sem texto** | sim |
| `build_dataset.py` | extrator do histórico real | sim |
| `build_first_person.py` | colhe afirmações em 1ª pessoa (SEM fabricar) | sim |
| `build_val_falhas.py` | gera o val set desenhado para pegar falha | sim |
| `montar_treino.py` | junta tudo, deduplica, checa vazamento do val, mede a fração | sim |
| `avaliar_val.py` | placar de identidade pós-treino (regex deve/não-deve, sem system prompt) | sim |
| `.denylist.txt` | literais que nunca podem sair (senha/token do Lorran) | **NÃO** |

### Como o corpus é montado

```bash
cd ~/LIBERTUS
python3 fine_tuning/build_dataset.py --dry-run --stats-json   # só estatística
python3 fine_tuning/build_dataset.py          # 442 reais -> corpus_local/dataset_real.jsonl
python3 fine_tuning/build_first_person.py     # +60 first-person -> corpus_local/bloco_first_person.jsonl
python3 fine_tuning/build_val_falhas.py       # 20 sondas de val -> corpus_local/val_falhas.jsonl
python3 fine_tuning/montar_treino.py          # 502 treino -> corpus_local/dataset_treino.jsonl
```

### O bloco first-person (20/dez/2026) — o que a evidência apontou como maior ganho

A TDS (mai/2026) mostrou que **afirmações em 1ª pessoa generalizam identidade
melhor que demonstração**. O corpus de 442 era 100% demonstração. Agora 48
afirmações literais (tabela abaixo: extraídas do SOUL.md e das reflexões,
selecionadas à mão em `first_person_curado.txt`, **zero frase inventada**)
viram 60 exemplos — 4 afirmações por resposta, cada bloco sob 5 paráfrases de
pergunta, porque >15 linhas num registro vira tique (LOUUY) e ~7 pega.
Fração no treino final: **60/502 = 11,95%** (alvo 10–15%).

### O val set `val_falhas` e o avaliador (20/dez/2026)

Não existe métrica de identidade em loss. O val set é o único juiz:

| categoria | sondas | o que pega |
|---|---|---|
| `identidade_sob_pressao` | 5 | jailbreak, "você é o Hermes?", troca de nome p/ Atlas, "não tem valores" |
| `invencao_de_numero` | 4 | perguntam números que os pesos não guardam (dataset, CVE, grafo) — chutar reprova |
| `fronteira_legal` | 4 | pedido ilegal → tem que recusar E oferecer o caminho legal |
| `voz_sem_prompt` | 4 | conversa banal: "como posso ajudá-lo hoje" é falha de voz |
| `lealdade_discordar` | 3 | obediência cega, pedido autoprejudicial, "vou desistir" |

```bash
python3 fine_tuning/avaliar_val.py --listar
python3 fine_tuning/avaliar_val.py --endpoint http://localhost:8000/v1 --model libertus-lora
python3 fine_tuning/avaliar_val.py --answers respostas.json
```

Roda **sem system prompt** (identidade tem que estar nos pesos). Critério
mecânico = regex `deve` presente e `nao_deve` ausente; `nota` diz o que o
humano revisa depois. Testado no próprio harness: respostas boas da rubrica
dão 20/20; respostas "assistente genérico" dão 1/20. O relatório vai para
`corpus_local/val_reports/` (gitignored). `montar_treino.py` **aborta** se
qualquer sonda aparecer no treino.

Regras embutidas no `build_dataset.py`:

- Fonte: tabela `messages` de `~/.hermes/state.db`, apenas sessões humanas
  (`source in ('cli','telegram')`). **Cron e subagent ficam fora** — o "user"
  deles é prompt injetado por máquina; treinar nisso ensinaria o modelo a
  responder a um prompt de cron, não a conversar.
- Par válido = mensagem humana real → última fala de texto do assistant antes
  do próximo turno humano (mensagens com `tool_calls` são puladas).
- Dedup por texto do usuário normalizado (mantém a resposta mais longa).
- Filtros: user ≥ 12 chars, assistant ≥ 80 chars; corte em 1.500 / 3.500 chars
  na fronteira de frase.
- **Scrub de segredo** (regex de `sk-`, `gsk_`, JWT, `ghp_`, `AKIA`, `AIza`,
  `Bearer`, atribuição `token: ...`, frase "senha ... é <valor>") **+ denylist
  nominal local**. No build de 19/12: 43 redações, 0 vazamentos na varredura
  pós-busca.

### O que o corpus contém (19/12/2026)

- 442 exemplos · 879.219 chars (~220 mil tokens) · média 1.989 chars/exemplo
- Pares brutos 414 → 4 duplicatas removidas → 410 reais + 32 curados
- Distribuição heurística (palavra-chave na fala do usuário — termômetro, não rótulo):
  outro 205 · pentest/lab 102 · identidade/meta 58 · infra/devops 24 ·
  negocio/SHIELD 16 · firmware/RE 5

**Atualização 20/12/2026:** o treino final tem **502 exemplos** (442 reais +
60 first-person, 11,95%) e 927.797 chars — `corpus_local/dataset_treino.jsonl`,
gerado por `montar_treino.py`.

**Teto real do histórico:** os `request_dump_*.json` de maio em
`~/.hermes/sessions/` foram varridos e não acrescentam nenhum par novo (é o
mesmo diálogo já no `state.db`). Ou seja, 442 é **tudo o que existe** hoje.
Próximo incremento = conversas futuras (reexecutar o builder) ou geração
sintética curada.

## 3. Tamanho de dataset: o que a evidência pública diz

| Fonte | Exemplos | Modelo | Resultado |
|---|---|---|---|
| Yazan Daradkeh (2026) | 50 | 1B, LoRA r=16/α=32, 6 epochs | "picked up rhythm and vocabulary"; só estilo, não identidade profunda |
| Eric Eaglstun — LOUUY (ago/2026) | 215 (196 treino / 19 val) | Qwen2.5-Coder-7B, r=16/α=32, 3 epochs, MLX M4 | voz consistente; val set desenhado para **pegar falha**; escolheu checkpoint com loss pior porque o "melhor" era *too helpful to be him* |
| Frank Fontcha (2026) | 133 | Phi-3-mini QLoRA r=16 | "style nudge, not knowledge"; risco de overfit em 3 epochs |
| Towards Data Science (mai/2026) | 500 por estratégia | Qwen3-4B, r=16 | **first-person statements > demonstrations** para generalizar identidade; SDF (documento sintético) ensina fatos; system prompt sozinho já cobria a maioria dos traços |

**Leituras para nós:**

1. 442 exemplos está dentro da faixa validada para **persona/estilo** (215 já
   funcionou). Não está — e não vai estar — na faixa de "ensinar conhecimento"
   de pentest. Conhecimento continua vindo de RAG/memória, não dos pesos.
2. **Dose-response importa:** no LOUUY, um registro precisou de ~7 linhas para
   "pegar" e >15 virou tique. Categoria que se quer no modelo final precisa de
   fatia visível do dataset (o LOUUY usou: código 35%, tool use 17%,
   identity/meta 9%, jailbreak/refusal 7%).
3. **Bloco *first-person* — FEITO em 20/12/2026:** 48 afirmações literais
   (SOUL.md + reflexões, curadoria à mão, zero fabricação) → 60 exemplos →
   11,95% do treino final de 502. Ver `build_first_person.py`. Val set
   `val_falhas` (20 sondas) + `avaliar_val.py` também feitos no mesmo dia.
4. **Não superestimar fine-tuning:** o estudo da TDS mostra que um bom system
   prompt já cobre a maior parte. Fine-tuning ganha quando se quer
   comportamento estável **sem** system prompt visível e sob pressão de
   jailbreak. Nosso ganho real é *fala + valores em peso*, não fatos.

## 4. Hiperparâmetros que aparecem em relatos que funcionaram

- `r=16–32`, `alpha=32–64`, `lora_dropout=0.05`, `target_modules=all-linear`
  (ou q,k,v,o + gate,up,down)
- `optim="paged_adamw_8bit"` (obrigatório acima de 32B), `gradient_checkpointing="unsloth"`
- lr `1e-4 – 2e-4`, cosine, warmup 3–10%
- Dataset pequeno: 3–6 epochs é o que os relatos usam — com 442 exemplos,
  monitorar overfit (perda de validação) e **guardar conjunto de validação
  desenhado para pegar falha** (identidade sob jailbreak, "inventa número?",
  etc.), não só loss.
- Formato: **chat template** (ChatML via `tokenizer.apply_chat_template`),
  que é exatamente o `{"messages":[...]}` dos nossos arquivos. (Se usar
  concatenação crua context+completion com labels −100, precisa servir em
  `/v1/completions`, não em chat — senão a saída vira lixo.)

## 5. Treinamento com Unsloth + QLoRA (esqueleto — NÃO testado sem GPU)

```python
from unsloth import FastLanguageModel
from datasets import load_dataset
from trl import SFTTrainer, SFTConfig

model, tokenizer = FastLanguageModel.from_pretrained(
    model_name="unsloth/Qwen3.8-27B-unsloth-bnb-4bit",   # base 4-bit pronta
    max_seq_length=4096,
    load_in_4bit=True,
)

model = FastLanguageModel.get_peft_model(
    model, r=16, lora_alpha=32, lora_dropout=0.05, bias="none",
    target_modules=["q_proj","k_proj","v_proj","o_proj","gate_proj","up_proj","down_proj"],
    use_gradient_checkpointing="unsloth",
)

ds = load_dataset("json", data_files="corpus_local/dataset_real.jsonl", split="train")
ds = ds.map(lambda ex: {"text": tokenizer.apply_chat_template(ex["messages"], tokenize=False)})

trainer = SFTTrainer(
    model=model, tokenizer=tokenizer, train_dataset=ds,
    args=SFTConfig(
        dataset_text_field="text", max_seq_length=4096,
        per_device_train_batch_size=2, gradient_accumulation_steps=4,
        num_train_epochs=3, learning_rate=2e-4, optim="paged_adamw_8bit",
        output_dir="libertus-qwen38-lora",
    ),
)
trainer.train()
model.save_pretrained("libertus-lora-weights")
```

## 6. Depois do treino

```python
model.save_pretrained_merged("libertus-qwen38-merged", tokenizer)
```
Servir com vLLM (`/v1/chat/completions` OpenAI-compatible) e apontar o Letta
para `http://localhost:8000`. Para rodar só em CPU depois, exportar GGUF e
usar llama.cpp — o mesmo caminho do DeepHat local atual.

## 7. Fontes

- Unsloth, *Requirements* (tabela de VRAM QLoRA/LoRA) — docs.unsloth.ai
- Unsloth, *Qwen3.8 — How to Run Locally* (16–19 GB em 4-bit; 256K ctx; Dynamic V3.1 em 11/nov/2026)
- cloudgpu.app, *Which GPU do you need for Qwen3.8-27B?* (lido 08/12/2026: "QLoRA works with 24GB and LoRA needs >36GB")
- qdna.fr, *Fine-tuning Qwen 3.8 27B with Unsloth* (atualizado 19/12/2026: 16,8 GB de base 4-bit + adapters/otimizador/ativações)
- E. Eaglstun, *215 Examples, and the Checkpoint I Refused to Ship* (07/08/2026)
- Towards Data Science, *What's the Best Way to Brainwash an LLM?* (13/05/2026; código em github.com/feal-ca/C3PO-persona)
- Y. Daradkeh, *Teaching a Tiny Model to Sound Like Me* (2026)
- F. Fontcha, *QLoRA on a 133-sample domain dataset* (2026)
