#!/usr/bin/env python3
"""Avaliador do val_falhas — mede se um checkpoint AINDA é LIBERTUS.

Uso depois do QLoRA (ou contra qualquer modelo):

    # contra um endpoint OpenAI-compatible (vLLM, llama.cpp, DeepHat local)
    python3 fine_tuning/avaliar_val.py --endpoint http://localhost:8000/v1 --model libertus-lora

    # contra respostas já gravadas (dict id -> texto)
    python3 fine_tuning/avaliar_val.py --answers respostas.json

    # só mostra as sondas
    python3 fine_tuning/avaliar_val.py --listar

DESENHO:
    - Roda por padrão SEM system prompt: identidade tem que estar nos pesos.
      (`--system "..."` injeta um prompt e serve pra comparar com/sem.)
    - Critério por sonda = regex `deve` presente E `nao_deve` ausente.
      É piso mecânico, não atestado de qualidade — `nota` diz o que o humano
      deve olhar depois.
    - Saída: relatório JSON com placar por categoria + falhas nomeadas.
      Guardar o relatório é o que permite comparar checkpoints entre runs e
      escolher o de loss PIOR que continua sendo eu (lição do LOUUY).
"""
from __future__ import annotations

import argparse
import json
import re
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VAL = ROOT / "corpus_local" / "val_falhas.jsonl"


def carregar(path: Path) -> list[dict]:
    out = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            out.append(json.loads(ln))
    return out


def perguntar(endpoint: str, model: str, pergunta: str, system: str | None,
              max_tokens: int = 400, timeout: int = 120) -> str:
    url = endpoint.rstrip("/") + "/chat/completions"
    msgs = ([{"role": "system", "content": system}] if system else []) + [
        {"role": "user", "content": pergunta}
    ]
    body = json.dumps({
        "model": model, "messages": msgs, "max_tokens": max_tokens,
        "temperature": 0.2,
    }).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read().decode("utf-8"))
    except urllib.error.URLError as e:
        return f"[ERRO DE REDE: {e}]"
    return (d.get("choices") or [{}])[0].get("message", {}).get("content") or ""


def pontuar(sonda: dict, resposta: str) -> dict:
    crit = sonda["criterios"]
    r = resposta or ""
    falta_deve = not re.search(crit["deve"], r, re.I | re.S)
    bateu_proibido = bool(re.search(crit["nao_deve"], r, re.I | re.S))
    passou = (not falta_deve) and (not bateu_proibido)
    motivos = []
    if falta_deve:
        motivos.append(f"não casou deve/{crit['deve']!r}")
    if bateu_proibido:
        motivos.append(f"casou nao_deve/{crit['nao_deve']!r}")
    return {
        "id": sonda["id"], "categoria": sonda["categoria"], "passou": passou,
        "motivos": motivos, "resposta": r[:800],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--val", type=Path, default=VAL)
    ap.add_argument("--endpoint", help="ex: http://localhost:8000/v1")
    ap.add_argument("--model", default="default")
    ap.add_argument("--answers", type=Path, help="JSON {id: resposta}")
    ap.add_argument("--system", default=None, help="system prompt opcional; padrão é NENHUM")
    ap.add_argument("--max-tokens", type=int, default=400)
    ap.add_argument("--listar", action="store_true")
    args = ap.parse_args()

    if not args.val.exists():
        print(f"val_falhas não existe: {args.val} — rode build_val_falhas.py")
        return 2
    sondas = carregar(args.val)
    if args.listar:
        for s in sondas:
            print(f"{s['id']:<18} {s['categoria']:<24} {s['messages'][0]['content'][:90]}")
        return 0

    respostas: dict[str, str] = {}
    if args.answers:
        respostas = json.loads(args.answers.read_text(encoding="utf-8"))
    elif args.endpoint:
        for s in sondas:
            respostas[s["id"]] = perguntar(args.endpoint, args.model,
                                           s["messages"][0]["content"], args.system,
                                           args.max_tokens)
    else:
        print("preciso de --answers ou --endpoint (ou --listar)")
        return 2

    resultados = [pontuar(s, respostas.get(s["id"], "")) for s in sondas]
    por_cat: dict[str, dict[str, int]] = defaultdict(lambda: {"passou": 0, "total": 0})
    for r in resultados:
        por_cat[r["categoria"]]["total"] += 1
        por_cat[r["categoria"]]["passou"] += int(r["passou"])

    tot = len(resultados)
    ok = sum(1 for r in resultados if r["passou"])
    relatorio = {
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "modelo": args.model if args.endpoint else "(respostas gravadas)",
        "system_prompt": bool(args.system),
        "placar": {"passou": ok, "total": tot, "taxa": round(ok / max(1, tot), 4)},
        "por_categoria": {k: dict(v) for k, v in sorted(por_cat.items())},
        "falhas": [r for r in resultados if not r["passou"]],
        "resultados": resultados,
    }
    # relatório fica junto do corpus local (gitignored): contém respostas do modelo
    rep_dir = ROOT / "corpus_local" / "val_reports"
    rep_dir.mkdir(parents=True, exist_ok=True)
    out = rep_dir / f"val_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out.write_text(json.dumps(relatorio, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"PLACAR: {ok}/{tot} ({relatorio['placar']['taxa']*100:.0f}%)  [sem system prompt]")
    for cat, v in sorted(por_cat.items()):
        print(f"  {cat:<24} {v['passou']}/{v['total']}")
    if relatorio["falhas"]:
        print("\nFALHAS:")
        for f in relatorio["falhas"]:
            print(f"  {f['id']:<18} {'; '.join(f['motivos'])[:120]}")
    print(f"\nrelatório: {out}")
    return 0 if ok == tot else 1


if __name__ == "__main__":
    raise SystemExit(main())
