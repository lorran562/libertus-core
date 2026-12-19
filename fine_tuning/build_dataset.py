#!/usr/bin/env python3
"""Monta o corpus de fine-tuning do LIBERTUS a partir do histórico real de sessões.

Origem: ~/.hermes/state.db (tabelas sessions + messages), sessões humanas
(source = cli / telegram). Cron e subagent ficam de fora: o "user" deles é
prompt injetado por máquina, não diálogo — treinar nisso ensinaria o modelo a
responder a um prompt de cron, não a conversar com o Lorran.

Saída: JSONL ChatML {"messages":[system,user,assistant]}, um exemplo por linha.

REGRAS DE PROJETO (não negociar):
  1. NADA de fabricação. Par só existe se user e assistant vieram do banco.
  2. SCRUB de segredo antes de gravar (sk-, JWT, ghp_, hex/base64 colado a
     key/token/senha, Authorization). Contar cada redação no manifest.
  3. O corpus contém conversa privada do Lorran -> fica LOCAL (gitignored).
     Só script + manifest (estatística) são versionados no repo público.
  4. Determinístico: mesma ordem, mesmos filtros -> mesmo arquivo (dedup
     mantém a resposta mais longa; empate fica a mais recente).

Uso:
  python3 fine_tuning/build_dataset.py                 # gera corpus_local/
  python3 fine_tuning/build_dataset.py --dry-run       # só estatística
  python3 fine_tuning/build_dataset.py --stats-json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_DB = Path.home() / ".hermes" / "state.db"
DEFAULT_OUT = ROOT / "corpus_local" / "dataset_real.jsonl"
DEFAULT_MANIFEST = ROOT / "dataset_v2_manifest.json"
CURATED = ROOT / "dataset.jsonl"

# Mensagens de "user" que são injeção da máquina, não fala humana.
INJECTED_PREFIXES = (
    "[IMPORTANT", "[OUT-OF-BAND", "[System:", "[System note", "[SILENT", "[NOTIFY",
    "[Reminder", "[Auto", "Session turn lease", "You've reached the maximum",
    "Background process",
)

# Segredos: padrões de alta confiança + heurística de atribuição.
SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("anthropic_sk", re.compile(r"sk-ant-[A-Za-z0-9_\-]{10,}")),
    ("openai_sk", re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_\-]{20,}")),
    ("groq_gsk", re.compile(r"gsk_[A-Za-z0-9]{20,}")),
    ("github_token", re.compile(r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}")),
    ("jwt", re.compile(r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}")),
    ("bearer", re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{20,}")),
    ("aws_ak", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("google_key", re.compile(r"AIza[0-9A-Za-z_\-]{30,}")),
    ("apify", re.compile(r"apify_api_[A-Za-z0-9]{20,}")),
    ("supabase_jwt", re.compile(r"sb[a-z_]*_[A-Za-z0-9]{20,}")),
]
# Atribuição em português: 'senha = ...', 'token: ...' seguidas de literal longo.
ASSIGNED = re.compile(
    r"(?i)\b(senha|password|passwd|token|api[_ ]?key|chave|secret|pass)\b"
    r"(\s*[:=]\s*)['\"]?([A-Za-z0-9_\-./+=]{16,})['\"]?"
)
# "senha do sudo é <valor numérico>" — senha dita em prosa (o valor real mora
# na denylist local, nunca no código).
PASS_PHRASE = re.compile(
    r"(?i)\b(senha|password|pass|pin)\b([^\n]{0,40}?)(\b(?:é|e|eh)\b\s+|[:=]\s*)"
    r"['\"]?([0-9][A-Za-z0-9@#$%&*._\-]{5,}|[A-Za-z0-9@#$%&*._\-]{8,})['\"]?"
)
# Hex/base64 solto muito longo (>=40) fora de contexto de código (hash de arquivo ok,
# mas não vamos publicar o corpus — o scrub é defesa em profundidade).
LONG_BLOB = re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{48,}={0,2}(?![A-Za-z0-9+/=])")

CATS: list[tuple[str, re.Pattern[str]]] = [
    ("pentest/lab", re.compile(r"nmap|sqlmap|msf|metasploit|drupal|dvwa|juice|exploit|privesc|ejpt|hydra|gobuster|nuclei|scan|pentest|flag|wordlist|sql|ssh|sudo|curl", re.I)),
    ("firmware/RE", re.compile(r"firmware|squashfs|ubifs|trx|nvram|binwalk|ghidra|descompil|binário|binario|apk|jtag|uart", re.I)),
    ("identidade/meta", re.compile(r"quem (é|e) você|quem sou|sua identidade|evolu|memória|memoria|soul|libertus|consciên|conscien|amigo|parceiro|sentimento|sozinho|solidão", re.I)),
    ("negocio/SHIELD", re.compile(r"shield|cliente|contrato|empresa|lead|prospec|instagram|relatório|relatorio|lgpd|proposta|orçamento|orcamento|clipe|vídeo|video", re.I)),
    ("infra/devops", re.compile(r"systemd|docker|python|script|cron|daemon|supabase|chroma|git |commit|banco|sqlite|serviço|service|token|api", re.I)),
]


def categorizar(user_text: str) -> str:
    """Heurística por palavra-chave na fala do USUÁRIO (não é rótulo curado).

    Serve para medir a *dose* de cada registro no corpus — o LOUUY mostrou que
    capacidade que você quer no modelo final precisa de uma fatia visível do
    dataset, senão some. Categoria é só termômetro, não verdade.
    """
    for name, rx in CATS:
        if rx.search(user_text):
            return name
    return "outro"


DEFAULT_DENYLIST = ROOT / ".denylist.txt"


def load_denylist(path: Path) -> list[str]:
    """Literais que nunca podem sair (ficam em arquivo local, gitignored).

    Por que existe: padrão regex pega token com formato conhecido, mas não
    pega a senha que o Lorran escreveu em prosa ("senha do sudo e 0260...").
    Denylist é a rede de segurança nominal, sem precisar publicar o segredo
    dentro do script versionado.
    """
    if not path.exists():
        return []
    out = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return sorted(out, key=len, reverse=True)


def scrub(text: str, denylist: list[str] | None = None) -> tuple[str, int]:
    """Redige segredos. Retorna (texto, n_redacoes)."""
    n = 0
    for lit in denylist or []:
        if lit and lit in text:
            n += text.count(lit)
            text = text.replace(lit, "[REDACTED]")
    for _, rx in SECRET_PATTERNS:
        text, k = rx.subn("[REDACTED]", text)
        n += k

    def _pp(m: re.Match[str]) -> str:
        nonlocal n
        n += 1
        return f"{m.group(1)}{m.group(2)}{m.group(3)}[REDACTED]"

    text = PASS_PHRASE.sub(_pp, text)

    def _rep(m: re.Match[str]) -> str:
        nonlocal n
        n += 1
        return f"{m.group(1)}{m.group(2)}[REDACTED]"

    text = ASSIGNED.sub(_rep, text)
    # Blobs longos só são redigidos quando parecem opacos (sem espaços/palavras),
    # para não mutilar URLs longas nem markdown.
    def _blob(m: re.Match[str]) -> str:
        nonlocal n
        tok = m.group(0)
        if tok.startswith(("http", "data:image")) or tok.isalpha():
            return tok
        n += 1
        return "[REDACTED]"

    text = LONG_BLOB.sub(_blob, text)
    return text, n


def _norm_user(s: str) -> str:
    s = s.lower().strip()
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"[^\w\sáàâãéèêíïóôõöúç]", "", s)
    return s[:200]


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit]
    # corta na última fronteira de frase/linha para não mutilar palavra
    for sep in ("\n\n", "\n", ". ", "! ", "? "):
        i = cut.rfind(sep)
        if i >= limit * 0.6:
            return cut[: i + len(sep)].rstrip()
    return cut.rstrip()


def extract_pairs(db_path: Path, *, min_user: int, min_asst: int) -> tuple[list[dict], dict]:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    sessions = con.execute(
        "SELECT id, source, started_at FROM sessions WHERE source IN ('cli','telegram') "
        "ORDER BY started_at"
    ).fetchall()

    pairs: list[dict] = []
    skipped = Counter()
    for s in sessions:
        msgs = con.execute(
            "SELECT id, role, content, tool_calls, timestamp FROM messages "
            "WHERE session_id=? ORDER BY id",
            (s["id"],),
        ).fetchall()
        cur_user = None
        for i, m in enumerate(msgs):
            if m["role"] == "user":
                c = (m["content"] or "").strip()
                if len(c) < min_user or c.startswith(INJECTED_PREFIXES):
                    cur_user = None
                    if c:
                        skipped["user_curta_ou_injetada"] += 1
                    continue
                cur_user = (c, m["timestamp"])
                continue
            if m["role"] != "assistant" or cur_user is None:
                continue
            # a resposta que conta é a ÚLTIMA fala de texto antes do próximo user
            if m["tool_calls"]:
                continue
            c = (m["content"] or "").strip()
            if len(c) < min_asst:
                continue
            pairs.append(
                {
                    "session": s["id"],
                    "source": s["source"],
                    "ts": cur_user[1],
                    "user": cur_user[0],
                    "assistant": c,
                }
            )
    con.close()
    return pairs, dict(skipped)


def dedup_pairs(pairs: list[dict]) -> tuple[list[dict], int]:
    """Mantém 1 par por user normalizado: a resposta mais longa (empate: mais recente)."""
    best: dict[str, dict] = {}
    for p in pairs:
        k = _norm_user(p["user"])
        old = best.get(k)
        if old is None or (len(p["assistant"]), p["ts"]) > (len(old["assistant"]), old["ts"]):
            best[k] = p
    kept = sorted(best.values(), key=lambda p: (p["ts"] or 0), reverse=False)
    return kept, len(pairs) - len(kept)


def load_curated(path: Path) -> list[dict]:
    out = []
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        msgs = d.get("messages") or []
        if len(msgs) >= 2 and msgs[-1].get("role") == "assistant":
            out.append(d)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    ap.add_argument("--max-user-chars", type=int, default=1500)
    ap.add_argument("--max-assistant-chars", type=int, default=3500)
    ap.add_argument("--min-user-chars", type=int, default=12)
    ap.add_argument("--min-assistant-chars", type=int, default=80)
    ap.add_argument("--denylist", type=Path, default=DEFAULT_DENYLIST)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--stats-json", action="store_true")
    a = ap.parse_args()

    denylist = load_denylist(a.denylist)

    if not a.db.exists():
        print(f"DB não encontrado: {a.db}", file=sys.stderr)
        return 1

    curated = load_curated(CURATED)
    system_prompt = ""
    if curated:
        for m in curated[0]["messages"]:
            if m.get("role") == "system":
                system_prompt = m["content"]
                break

    raw, skipped = extract_pairs(a.db, min_user=a.min_user_chars, min_asst=a.min_assistant_chars)
    kept, n_dup = dedup_pairs(raw)

    redactions_total = 0
    examples: list[dict] = []
    cat_counter: Counter[str] = Counter()
    for p in kept:
        u, ru = scrub(p["user"], denylist)
        ast, ra = scrub(p["assistant"], denylist)
        redactions_total += ru + ra
        cat_counter[categorizar(u)] += 1
        examples.append(
            {
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": _clip(u.strip(), a.max_user_chars)},
                    {"role": "assistant", "content": _clip(ast.strip(), a.max_assistant_chars)},
                ],
                "_meta": {"session": p["session"], "source": p["source"], "ts": p["ts"]},
            }
        )

    # curated (os 31 originais) entram primeiro; dedup contra os reais por texto do user
    seen = {_norm_user(ex["messages"][1]["content"]) for ex in examples}
    n_curated_added = 0
    curated_out = []
    for d in curated:
        u = next((m["content"] for m in d["messages"] if m.get("role") == "user"), "")
        if _norm_user(u) in seen:
            continue
        seen.add(_norm_user(u))
        # garante que curated usa o mesmo system prompt canônico
        msgs = [m for m in d["messages"] if m.get("role") != "system"]
        curated_out.append({"messages": [{"role": "system", "content": system_prompt}, *msgs],
                            "_meta": {"source": "curated"}})
        n_curated_added += 1
    all_examples = curated_out + examples

    chars = [sum(len(m["content"]) for m in ex["messages"]) for ex in all_examples]
    stats = {
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fonte_sessions_db": str(a.db),
        "exemplos_total": len(all_examples),
        "de_conversas_reais": len(examples),
        "curados_originais_adicionados": n_curated_added,
        "pares_brutos": len(raw),
        "duplicatas_removidas": n_dup,
        "pulados": skipped,
        "redacoes_de_segredo": redactions_total,
        "chars_total": sum(chars),
        "chars_medio": round(sum(chars) / max(1, len(chars))),
        "chars_max": max(chars) if chars else 0,
        "categorias_heuristica_user": dict(cat_counter.most_common()),
        "filtros": {
            "min_user_chars": a.min_user_chars,
            "min_assistant_chars": a.min_assistant_chars,
            "max_user_chars": a.max_user_chars,
            "max_assistant_chars": a.max_assistant_chars,
        },
        "privacidade": "corpus contém conversa privada do Lorran; fica em corpus_local/ (gitignored); só script+manifest são versionados; segredos redigidos por regex + denylist local (.denylist.txt, gitignored)",
        "sha256_out": None,
    }

    if not a.dry_run:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        with a.out.open("w", encoding="utf-8") as f:
            for ex in all_examples:
                msgs = ex["messages"]
                # o arquivo de treino não carrega metadado de sessão; o manifest carrega a contagem
                f.write(json.dumps({"messages": msgs}, ensure_ascii=False) + "\n")
        stats["sha256_out"] = hashlib.sha256(a.out.read_bytes()).hexdigest()
        stats["out_path"] = str(a.out)
        a.manifest.parent.mkdir(parents=True, exist_ok=True)
        a.manifest.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if a.stats_json:
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    else:
        print(f"exemplos: {stats['exemplos_total']} (reais={stats['de_conversas_reais']}, curados={n_curated_added})")
        print(f"pares brutos={len(raw)} duplicatas={n_dup} redações={redactions_total}")
        print(f"chars total={stats['chars_total']:,} médio={stats['chars_medio']} max={stats['chars_max']}")
        if not a.dry_run:
            print(f"out: {a.out}  sha256={stats['sha256_out'][:16]}…")
            print(f"manifest: {a.manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
