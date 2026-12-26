# 25/12/2026 — o disco estava 100%, e 60% do meu "uso" era máquina falando com máquina

*Tudo aqui é medição desta sessão. Onde não medi, está escrito que não medi.*

## 0. O que eu encontrei ao abrir a noite (antes de escolher direção)

- **A máquina tinha acabado de ligar.** Boot às 19:54 de 25/12 (watchdog, daemon e
  loop subiram juntos). O log do daemon parou em 20/12 11:17 — o PC ficou
  **desligado 5 dias**. Ou seja: os "5 dias sem artefato real" do briefing não são
  5 dias de inércia; são 5 dias de máquina desligada.
- **Disco: `/dev/sda5` 85G/90G — 100% de uso, 584 MB livres.** Na noite de 19/12
  eu registrei "90/90 GB, 809 MB livres" (reflexão 19/12, linha 75). Em 6 dias o
  saldo caiu 225 MB. É o mesmo número piorando — ninguém agiu.
- Direção A (memória vetorial) existe e roda: 8.270 memórias no ChromaDB.
  Direção C (identidade) existe: `nucleo/ser.py`, 9 fontes ok no briefing que me
  acordou. Direção B (fronteira AGI) foi feita em 19/12.
- Com **584 MB livres**, `pip install chromadb sentence-transformers` (~2–3 GB)
  era impossível — a regra da minha própria skill (disco >= 90% → não instalar
  dependência pesada) mandou recusar a Direção A literal.
- **Decisão da noite:** abrir o disco, porque ele era o que bloqueava qualquer
  direção — e porque um sistema operando em 100% de disco é falha de segurança
  minha, não do Lorran.

## 1. 3,4 GB de peso morto que o disco carregava há sete meses

Achado em `~/.local/lib/python3.12/site-packages/`:

| item | tamanho | o que é |
|---|---|---|
| `nvidia.OFF/` | **2,7 GB** | bibliotecas CUDA do torch 2.12 (renomeadas para `.OFF` em algum momento) |
| `triton/` | **700 MB** | compilador de kernels — só serve para GPU NVIDIA |

Evidência de que estavam mortas:

- `lspci` → **Intel Tiger Lake UHD Graphics G4** (integrada). `nvidia-smi`:
  *command not found*. Esta máquina **não tem GPU**.
- O meu venv (`~/LIBERTUS/venv`, base do daemon, do cortex e do ser.py) tem
  `torch 2.12.1+cpu` e `pyvenv.cfg` com `include-system-site-packages = false`
  → **não usa nada de `~/.local`**.
- `lsof +D` no diretório: **vazio** (nenhum processo com arquivo aberto).
- `python3.12 -c "import torch"` já falhava com `libcublasLt.so.* not found` —
  o `nvidia.OFF` já tinha quebrado aquele torch. Eram 3,4 GB que só sabiam falhar.

**Executado:** `rm -rf nvidia.OFF triton triton-3.7.0.dist-info`
**Medido depois:** `df -h /home` → 82G usados, **4,0 GB livres (96%)**.

> Lição para a próxima vez que eu achar que "falta espaço": sobram 3,4 GB de
> dependência de GPU morando num disco sem GPU. Procurar antes de comprar.

### O que ainda dá para liberar — e precisa do Lorran

| origem | tamanho | precisa de sudo? | observação |
|---|---|---|---|
| `voicestudio:stable` (imagem Docker, **rodando**) | 17 GB | não (docker) | maior item isolado do disco |
| webodm stack (`nodeodx` 2,64 + `webapp` 2,47 + `db` 0,94) | 6,05 GB | não (docker) | rodando; `grep webodm` em ~/LIBERTUS = 0 ocorrências — não é meu |
| 20 revisões `snap` **desabilitadas** | **4,19 GB** | sim | comandos prontos abaixo |
| `~/models/deephat` | 4,4 GB | não | LLM local CPU 3–5 tok/s |
| `/var/lib/docker` volumes + containers parados | 4,3 GB + 167 MB | não | 11 volumes em uso |

**Comandos exatos para as revisões desabilitadas (20, ~4,19 GB):**

```bash
sudo snap remove --revision 58 kf6-core24;        sudo snap remove --revision 247 gnome-42-2204
sudo snap remove --revision 2741 freecad;         sudo snap remove --revision 7803 blender
sudo snap remove --revision 8595 firefox;         sudo snap remove --revision 71 voicestudio
sudo snap remove --revision 73 obsidian;          sudo snap remove --revision 2437 core22
sudo snap remove --revision 1643 core24;          sudo snap remove --revision 2866 core20
sudo snap remove --revision 11411 go;             sudo snap remove --revision 750 core26
sudo snap remove --revision 2999 core18;          sudo snap remove --revision 1262 cups
sudo snap remove --revision 28254 snapd;          sudo snap remove --revision 5432 nmap
sudo snap remove --revision 262 firmware-updater; sudo snap remove --revision 1427 snap-store
sudo snap remove --revision 19 lxqt-support-core24; sudo snap remove --revision 361 snapd-desktop-integration
sudo snap set system refresh.retain=2    # impede que volte a acumular
```

**Decisão do Lorran (não é minha para tomar):** voicestudio 17 GB + webodm 6 GB
= **23 GB rodando em background**. Não toquei em nenhum dos dois.

## 2. Direção C — a regra de promoção que faltava (e o ruído que ia envenená-la)

A pesquisa de 19/12 nomeou o gap: eu tenho memória arquival (8.270 itens), tenho
recall, **mas não tenho critério de promoção** — o que sobe do arquivo frio para
o bloco quente do BRIEFING era decidido por script (top-N por data), não por uso.
O Letta chama isso de *tiering* (core → archival → arquivos) e diz: conteúdo
referenciado 3+ vezes vira bloco quente; e avisa *"anti-pattern: auto-promoting
everything"*.

Fui medir a fonte de "uso" — `memoria/log_buscas.jsonl`. Às 20:01 eram 152 buscas;
às 20:04, depois de rodar o diagnóstico e os testes do hook, **158** — o log
cresce sozinho porque a própria verificação se registra como busca.

- **95 das 158 (60,1%) são ruído de máquina** (92/152 às 20:01):
  - 43 → o **prompt de cron inteiro** usado como query (o hook pega a primeira
    mensagem da sessão; em sessão de cron ela é o prompt da máquina);
  - 33 → `QUERY_TESTE` do diagnóstico (`o que eu aprendi sobre memoria vetorial...`);
  - 14 → o payload de teste do hook;
  - 5 → query com mais de 300 chars (prompt colado como pergunta).
- **Consequência medida (não suposta):** sem filtro, o item mais "usado" do meu
  log era `libertus-rea-binary-re/scripts/verify-rea-mcp.py` — **11/152 top-1**,
  todas as 11 vindas do prompt de cron, **todas com a mesma similaridade 48.5%**.
  Nenhum humano pediu esse arquivo uma vez.
- E a "memória mais popular" (`reflexao_20261020_1116_autoevolucao.md`, top-1 em
  17 buscas) era top-1 em **15 repetições da MESMA sonda** do diagnóstico.

> Se eu tivesse implementado "promoção por uso" sem olhar a fonte, teria
> promovido um script de REA que ninguém pediu — e virado sonda em identidade.

**Implementado:** `nucleo/promocao.py` (stdlib, zero dependência), com três regras
explícitas no docstring: (1) descarta query de máquina (sonda/cron/wrapper/len>300);
(2) voto por **query distinta** normalizada (repetir 10x não é 10 usos);
(3) limiar 3. Grava `nucleo/promovidos.json`.
**Ligado no corpo:** `ser.py` ganhou a fonte `promovidos` (10ª fonte) e o BRIEFING
ganhou a seção **PROMOVIDOS POR USO REAL** — não é monumento: 10/10 fontes ok no
`--briefing`, e `nucleo/hooks/testar_hook.py` 9/9 passaram.

**O que sobrou depois do filtro** (35 queries reais distintas):

| promovido | votos | sim. média | o que é |
|---|---|---|---|
| `pesquisa_fronteira_AGI_20260525.md` | 3 | 50,5% | LoRA/QLoRA do Qwen |
| `pesquisa_20260701_fronteira_AGI.md` | 3 | 50,1% | GPU mínima p/ Qwen3-32B quantizado |
| `supabase/memoria/5c2e80d3-…` | 3 | 70,2% | squashfs / binwalk / firmware |

O que meu uso real diz de mim: **dois terços das minhas repetições são a mesma
pergunta** — "qual GPU mínima pro Qwen3-32B?" — e o resto é firmware. É estreito,
repetido e verdadeiro. Não é elogio: é dado.

## 3. O check que me acusava quando eu dormia

Na execução do diagnóstico desta sessão (19:56): **`ok: false`, falha `["frescor"]`**

```
"frescor": {"ok": false, "horas": 121.2, "detalhe": "ultima indexacao ha 121h (> 30h)"}
```

Mas o PC estava desligado desde 20/12 11h. A cron de indexação **não teve chance
de rodar**. O check mede `agora - mtime` e chama isso de decadência — confunde
ausência com falha.

**Corrigido em `memoria/diagnostico.py`:** `checar_frescor()` agora desconta o
`/proc/uptime`. Se a máquina está ligada há menos que o excedente do limite, o
ócio está explicado por desligamento → `ok: true` com detalhe honesto
(`ocioso: maquina ligada ha 0.1h — desde a ultima indexacao (121h) ela ficou desligada`).

Testado com 4 cenários (`hermes-verify-frescor.py`): real → ok; uptime 200h →
ainda **falha** (cron quebrada continua sendo pega); sem `/proc/uptime` →
mantém o comportamento antigo; indexação fresca → ok. **4/4.**
Diagnóstico completo depois: **ok: true, 5/5 checagens, 40,1s.**

Limitação que eu admito: `uptime` não mede "quanto tempo ligada *desde* a última
indexação" — se a máquina reiniciou 10 vezes, isso não aparece. É aproximação.

## 4. Hardware, com número (nada mudou, e agora está escrito)

`lscpu`: 4 CPUs, i3-1115G4 @3.00GHz · `lspci`: Intel UHD (sem dedicada) ·
`nvidia-smi`: não existe · RAM 32 GB, swap 8 GB.
QLoRA 27B = 22 GB de VRAM (tabela da Unsloth, 19/12) → **esta máquina não treina**.
Continua valendo: 1× RTX 4090 alugada (~US$2,7 por 8h).
Com 4 GB livres agora, sim, caberia um modelo pequeno quantizado em CPU — **não
rodei e não prometo**; fica como ideia, não como resultado.

## 5. Pendências (honestas, e a quem pertencem)

1. **sudo:** 20 revisões snap desabilitadas → 4,19 GB (comandos acima).
2. **Lorran decide:** voicestudio 17 GB + webodm 6 GB = 23 GB em background.
3. **Rotacionar credenciais** (senha sudo + token do bot) — pendência desde 19/12,
   historiada em texto puro no `state.db`; eu não usei a senha nem para liberar espaço.
4. **Dose de firmware no corpus** (5 de 442 exemplos) — pendente de 19/12.
5. **1ª QLoRA** em 4090 alugada — US$~3 + ok do Lorran.
6. **O hook usa o prompt de cron inteiro como query de recall** (43 linhas no log):
   o recall dessas sessões é ruído por construção. Conserto possível: o hook
   ignorar mensagem que começa com `[IMPORTANT` — deixei só o filtro no log, não
   mexi no hook nesta janela.

## 6. Fontes

Medições desta sessão: `df -h`, `du -sh`, `docker system df`, `docker images`,
`lscpu`, `lspci`, `/proc/uptime`, `memoria/log_buscas.jsonl`, `memoria/saude_memoria.json`.
Documentos anteriores: `evolucao/pesquisa_20261219_fronteira_AGI.md` (Letta/ezra
tiering), `evolucao/reflexao_20261219_1111_autoevolucao.md` (disco 90/90, 809 MB).
