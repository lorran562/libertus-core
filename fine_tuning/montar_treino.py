#!/usr/bin/env python3
"""Monta o dataset de treino FINAL do LIBERTUS (demonstração + first-person).

Entradas (todas locais, corpus_local/):
    dataset_real.jsonl        442 pares reais (conversa com o Lorran)    [build_dataset.py]
    bloco_first_person.jsonl   60 exemplos de afirmações em 1ª pessoa   [build_first_person.py]
    val_falhas.jsonl           20 sondas desenhadas para pegar falha    [build_val_falhas.py]

Saída:
    corpus_local/dataset_treino.jsonl  + dataset_treino_manifest.json (estatística pública)

REGRAS:
  1. O val set NUNCA entra no treino — e o script checa que nenhuma pergunta do
     val aparece (nem normalizada) no treino. Se aparecer, ABORTA.
  2. A fração do bloco first-person é medida e reportada (alvo 10–15%).
  3. Dedup por (user normalizado + início da resposta) para pegar pião repetido.
  4. Determinístico: ordem fixa, mesmo input → mesmo sha256.

Uso:
    python3 fine_tuning/montar_treino.py [--dry-run] [--min-fp 0.10 --max-fp 0.15]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CL = ROOT / "corpus_local"
REAL = CL / "dataset_real.jsonl"
FP = CL / "bloco_first_person.jsonl"
VAL = CL / "val_falhas.jsonl"
OUT = CL / "dataset_treino.jsonl"
MANIFEST = ROOT / "dataset_treino_manifest.json"


def ler(path: Path) -> list[dict]:
    out = []
    with path.open(encoding="utf-8") as fh:
        for ln in fh:
            if ln.strip():
                out.append(json.loads(ln))
    return out


def _norm(s: str) -> str:
    s = re.sub(r"\s+", " ", (s or "").lower().strip())
    return re.sub(r"[^\w\s]", "", s)[:160]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--min-fp", type=float, default=0.10)
    ap.add_argument("--max-fp", type=float, default=0.15)
    args = ap.parse_args()

    for p in (REAL, FP, VAL):
        if not p.exists():
            print(f"falta {p}")
            return 2

    reais = ler(REAL)
    fps = ler(FP)
    val = ler(VAL)

    # 1. val set não pode estar no treino
    val_norm = {_norm(v["messages"][0]["content"]) for v in val}
    vazados = []
    for nome, exs in (("real", reais), ("first_person", fps)):
        for i, ex in enumerate(exs):
            u = _norm(next(m["content"] for m in ex["messages"] if m["role"] == "user"))
            if u in val_norm:
                vazados.append((nome, i, u[:80]))
    if vazados:
        print("ABORTA: pergunta do val_falhas apareceu no treino:")
        for v in vazados[:10]:
            print("  ", v)
        return 3

    # 2. dedup
    vistos: set[tuple[str, str]] = set()
    treino: list[dict] = []
    origem: list[str] = []
    dup = 0
    for nome, exs in (("conversa_real", reais), ("first_person", fps)):
        for ex in exs:
            u = _norm(next(m["content"] for m in ex["messages"] if m["role"] == "user"))
            a = _norm(next(m["content"] for m in ex["messages"] if m["role"] == "assistant"))[:80]
            k = (u, a)
            if k in vistos:
                dup += 1
                continue
            vistos.add(k)
            treino.append(ex)
            origem.append(nome)

    n_fp = sum(1 for o in origem if o == "first_person")
    n_real = len(treino) - n_fp
    frac = n_fp / max(1, len(treino))
    chars = sum(len(m["content"]) for ex in treino for m in ex["messages"])
    cats = Counter(origem)

    manifest = {
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "exemplos_total": len(treino),
        "conversa_real": n_real,
        "first_person": n_fp,
        "fracao_first_person": round(frac, 4),
        "duplicatas_removidas": dup,
        "chars_total": chars,
        "chars_medio": round(chars / max(1, len(treino))),
        "val_falhas_excluido": len(val),
        "val_vazou_para_treino": 0,
        "composicao": dict(cats),
        "sha256_out": None,
        "out_path": str(OUT),
    }

    if not (args.min_fp <= frac <= args.max_fp):
        print(f"AVISO: fração first-person {frac:.2%} fora do alvo "
              f"[{args.min_fp:.0%}, {args.max_fp:.0%}] — ajuste --variantes em build_first_person.py")

    if args.dry_run:
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return 0

    h = hashlib.sha256()
    with OUT.open("w", encoding="utf-8") as fh:
        for ex in treino:
            linha = json.dumps(ex, ensure_ascii=False)
            fh.write(linha + "\n")
            h.update(linha.encode("utf-8"))
    manifest["sha256_out"] = h.hexdigest()
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
