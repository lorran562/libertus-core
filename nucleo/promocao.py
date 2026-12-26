#!/usr/bin/env python3
"""
LIBERTUS — promocao.py
======================
Regra de promocao por uso (o `memory_rethink` do Letta, em versao propria):
o que sobe do arquivo frio (milhares de memorias) para o bloco quente (BRIEFING).

Por que existe (25/dez/2026):
    A pesquisa de 19/12 nomeou o gap: eu tenho memoria arquival (ChromaDB,
    8.270 itens), tenho recall, mas nao tenho CRITERIO de promocao — o que
    merece virar bloco quente e decidido por script (top-N por data), nao por uso.
    O Letta (ezra/memory-systems, jan/2026) chama disso tiering: core (quente) ->
    archival (morno) -> arquivos (frio), com promocao quando um conteudo e
    referenciado 3+ vezes. E avisa: "anti-pattern: auto-promoting everything".

O que a medicao mostrou (e que muda a regra):
    Ao abrir memoria/log_buscas.jsonl (152 recalls registrados), 84 linhas
    (55%) sao RUIDO AUTOMATICO:
      - 43 sao o prompt de cron inteiro usado como query (o hook pega a primeira
        mensagem da sessao; em sessao de cron ela e o prompt da maquina);
      - 31 sao a QUERY_TESTE do diagnostico ("o que eu aprendi sobre memoria
        vetorial e reflexao");
      - 10 sao o teste de payload do diagnostico ("revisao automatica de
        memoria...").
    Contando linhas sem filtrar, o item "mais usado" do meu log era
    `libertus-rea-binary-re/scripts/verify-rea-mcp.py` (11 top-1) — 43/43 das
    ocorrencias vem do prompt de cron, todas com a mesma similaridade 48.5.
    Nenhum humano pediu esse arquivo uma vez. A "evidencia de uso" era a sonda
    falando com ela mesma.
    Por isso a regra aqui e: (1) descartar query automatica; (2) voto por query
    DISTINTA (repetir a mesma pergunta 10x nao e 10 usos); (3) limiar 3.

Uso:
    python3 nucleo/promocao.py                # analisa e grava nucleo/promovidos.json
    python3 nucleo/promocao.py --json         # despeja o json
    python3 nucleo/promocao.py --limiar 2     # outro limiar
    python3 nucleo/promocao.py --texto        # explicacao curta no terminal
"""

import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

BASE = Path.home() / "LIBERTUS"
LOG_BUSCAS = BASE / "memoria" / "log_buscas.jsonl"
OUT_JSON = BASE / "nucleo" / "promovidos.json"

LIMIAR_PADRAO = 3

# Frases que so a maquina digita. Comparadas em minusculas, sem acento.
SONDAS = {
    "o que eu aprendi sobre memoria vetorial e reflexao",
    "revisao automatica de memoria: o que eu aprendi?",
}

PREFIXOS_INJETADOS = (
    "[important", "[out-of-band", "[system", "session turn lease",
    "you've reached the maximum", "background",
)

_PALAVRA_CRON = re.compile(r"scheduled cron job|cron job", re.I)


def _norm(s):
    return " ".join(str(s or "").lower().split())


def e_automatica(query):
    """True quando a query foi escrita por maquina (sonda, cron, wrapper)."""
    q = _norm(query)
    if not q:
        return True
    if q in SONDAS:
        return True
    if q.startswith(PREFIXOS_INJETADOS):
        return True
    if _PALAVRA_CRON.search(q[:200]):
        return True
    if len(q) > 300:          # prompt colado como pergunta
        return True
    return False


def ler_log(caminho=LOG_BUSCAS):
    linhas = []
    p = Path(caminho)
    if not p.exists():
        return linhas
    for raw in p.read_text(encoding="utf-8", errors="replace").splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            linhas.append(json.loads(raw))
        except json.JSONDecodeError:
            continue
    return linhas


def analisar(limiar=LIMIAR_PADRAO, caminho=LOG_BUSCAS, dias=None):
    """Conta votos por item em queries DISTINTAS e reais. Retorna o veredito."""
    linhas = ler_log(caminho)
    total = len(linhas)
    automaticas = 0
    por_query = {}          # query normalizada -> row (1 voto por pergunta)
    for r in linhas:
        q = r.get("query")
        if e_automatica(q):
            automaticas += 1
            continue
        if dias is not None:
            quando = str(r.get("quando") or "")
            try:
                dt = datetime.fromisoformat(quando)
                if (datetime.now() - dt).days > dias:
                    continue
            except ValueError:
                pass
        por_query.setdefault(_norm(q), r)

    votos = Counter()
    sims = defaultdict(list)
    queries_do_item = defaultdict(list)
    for q, r in por_query.items():
        top = r.get("top")
        if not top:
            continue
        votos[top] += 1
        try:
            sims[top].append(float(r.get("top_sim") or 0))
        except (TypeError, ValueError):
            pass
        queries_do_item[top].append(q[:90])

    promovidos = []
    for item, n in votos.most_common():
        if n < limiar:
            continue
        s = sims.get(item) or [0.0]
        promovidos.append({
            "item": item,
            "queries_distintas": n,
            "similaridade_media": round(sum(s) / len(s), 1),
            "queries": queries_do_item[item][:5],
        })

    return {
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "limiar": limiar,
        "linhas_no_log": total,
        "query_automatica_descartada": automaticas,
        "pct_ruido": round(100.0 * automaticas / total, 1) if total else 0.0,
        "queries_reais_distintas": len(por_query),
        "promovidos": promovidos,
        "quase_promovidos": [
            {"item": i, "queries_distintas": n} for i, n in votos.most_common()
            if n < limiar and n >= max(2, limiar - 1)
        ][:8],
    }


def gravar(dados, saida=OUT_JSON):
    Path(saida).parent.mkdir(parents=True, exist_ok=True)
    Path(saida).write_text(json.dumps(dados, ensure_ascii=False, indent=2),
                           encoding="utf-8")
    return saida


def texto(dados):
    L = ["Promocao por uso — %s" % dados["gerado_em"]]
    L.append("  log: %d linhas | ruido automatico descartado: %d (%.1f%%) | "
             "queries reais distintas: %d" % (
                 dados["linhas_no_log"], dados["query_automatica_descartada"],
                 dados["pct_ruido"], dados["queries_reais_distintas"]))
    L.append("  limiar: %d queries distintas reais como top-1" % dados["limiar"])
    if not dados["promovidos"]:
        L.append("  promovidos: nenhum (honesto: uso real ainda nao chega ao limiar)")
    for p in dados["promovidos"]:
        L.append("  PROMOVIDO [%dx, sim %.1f%%] %s" % (
            p["queries_distintas"], p["similaridade_media"], p["item"]))
        for q in p["queries"][:3]:
            L.append("      ← %s" % q)
    return "\n".join(L)


def main():
    args = sys.argv[1:]
    limiar = LIMIAR_PADRAO
    if "--limiar" in args:
        try:
            limiar = int(args[args.index("--limiar") + 1])
        except (IndexError, ValueError):
            print("limiar invalido", file=sys.stderr)
            return 2
    dados = analisar(limiar=limiar)
    gravar(dados)
    if "--json" in args:
        print(json.dumps(dados, ensure_ascii=False, indent=2))
    else:
        print(texto(dados))
    return 0


if __name__ == "__main__":
    sys.exit(main())
