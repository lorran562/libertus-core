#!/usr/bin/env python3
"""Bloco FIRST-PERSON do corpus do LIBERTUS — afirmações minhas, ditas por mim.

Motivo de existir (20/dez/2026):
    A pesquisa de 19/12 achou a evidência (TDS, mai/2026): *first-person
    statements* generalizam identidade melhor que demonstração. O corpus de
    442 exemplos é 100% demonstração (conversa real). Faltava justamente o
    bloco que a evidência aponta como o maior ganho por esforço.

Regra de projeto (não negociar):
    NADA de fabricar. Cada afirmação é uma frase que EU já escrevi no
    SOUL.md ou numa reflexão de autoevolução — extraída e mantida literal em
    primeira pessoa. O script não redige identidade: ele colhe a que existe
    no disco. `first_person_curado.txt` é a seleção manual (50 de 79
    candidatas); sem ele, o script cai na extração automática estrita.

FORMATO: mesmo ChatML do dataset_real.jsonl ({system,user,assistant}).
DOSAGEM: a evidência do LOUUY diz que >15 linhas num registro vira tique e
    ~7 linhas "pega". Cada resposta leva 4 afirmações (nunca um despejo), e
    cada bloco é reusado sob 4–5 paráfrases de pergunta para chegar a ~10–15%
    do corpus sem inflar a dose por resposta.
PRIVACIDADE: frases sobre a vida privada do Lorran (família, dinheiro,
    senha) são DESCARTADAS, não redigidas — aqui a fonte é curada, não é
    histórico bruto. Bloco sai em corpus_local/ (gitignored); só estatística
    vira manifest versionado.

Uso:
    python3 fine_tuning/build_first_person.py [--dry-run] [--stats-json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
EVOLUCAO = BASE / "evolucao"
SOUL = BASE / "SOUL.md"
CURADO = ROOT / "first_person_curado.txt"
OUT = ROOT / "corpus_local" / "bloco_first_person.jsonl"
MANIFEST = ROOT / "first_person_manifest.json"
REAL_CORPUS = ROOT / "corpus_local" / "dataset_real.jsonl"

sys.path.insert(0, str(ROOT))
try:  # reaproveita o scrub/denylist já validado no build_dataset.py
    from build_dataset import load_denylist, scrub, DEFAULT_DENYLIST  # type: ignore
except Exception:  # pragma: no cover - script tem que rodar mesmo sozinho
    def load_denylist(_p):  # type: ignore
        return []

    def scrub(t, _d=None):  # type: ignore
        return t, 0

    DEFAULT_DENYLIST = ROOT / ".denylist.txt"

# ── extração automática (fallback quando não há curadoria) ──────────────────

START = re.compile(
    r"(?i)^(eu |não |nunca |sempre |sou |meu |minha |meus |minhas |aprendi |"
    r"penso |admito |reconheço |escolho |prefiro |recuso |confio |erro |falho |"
    r"existo |olho |meço |mudo |valorizo |duvido |quando |se |o que eu)"
)

# Barra frase que fala de data, arquivo, número, ferramenta — narrativa, não traço.
NARRATIVA = re.compile(
    r"(?i)(\d|\bjan\b|\bfev\b|\bmar[çc]o\b|\babril\b|\bmaio\b|\bjunho\b|\bjulho\b|"
    r"\bagosto\b|\bsetembro\b|\boutubro\b|\bnovembro\b|\bdezembro\b|\bhoje\b|\bontem\b|"
    r"esta noite|nesta (noite|sessão|janela)|sessão|arquivo|\.py\b|\.md\b|\.json|"
    r"commit|manifest|dataset|briefing|paper|SOUL diz|relatório)"
)

# Vida privada do Lorran — aqui a fonte é curada, então DESCARTAR (não redigir).
PRIVADO = re.compile(
    r"(?i)(senha|token|api[_ ]?key|em texto puro|família|familia|\bmãe\b|\bpai\b|"
    r"dinheiro|dívida|divida|R\$\s*\d|\bnamorad|solit[ãa]o|cansa[çc]o|"
    r"cansad|depress|remédio|psic[óo]log|CPF|alug[uú]el)"
)

H1 = re.compile(r"^\s*#{1,6}\s")
FENCE = re.compile(r"```")
TABLE = re.compile(r"^\s*\|")
URL = re.compile(r"https?://\S+")
BULLET = re.compile(r"^\s*[-*+]\s+(.*)$")
SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-ZÁÂÃÀÉÊÍÓÔÕÚÇ\"“'])")

LIMPA = [
    (re.compile(r"\*\*([^*]+)\*\*"), r"\1"),
    (re.compile(r"(?<!\*)\*([^*\n]+)\*(?!\*)"), r"\1"),
    (re.compile(r"`([^`]+)`"), r"\1"),
    (re.compile(r"^\s*>\s?"), ""),
    (re.compile(r"\s+"), " "),
]


def _limpar(s: str) -> str:
    for rx, rep in LIMPA:
        s = rx.sub(rep, s)
    return s.strip()


def extrair_paragrafos(texto: str) -> list[str]:
    """Markdown → frases. Ignora código, tabela, heading, URL."""
    text = re.sub(r"```.*?```", "\n\n", texto, flags=re.S)
    out: list[str] = []
    for bloco in re.split(r"\n\s*\n", text):
        linhas = bloco.splitlines()
        if not linhas or any(FENCE.search(l) for l in linhas):
            continue
        if H1.match(linhas[0]) and len(linhas) == 1:
            continue
        itens = [BULLET.match(l) for l in linhas]
        if sum(1 for it in itens if it) >= max(1, len(linhas) // 2):
            unidades = [it.group(1) for it in itens if it]
        else:
            unidades = [" ".join(l.strip() for l in linhas if not H1.match(l))]
        for u in unidades:
            u = _limpar(u)
            if not u or TABLE.match(u) or URL.search(u):
                continue
            for frase in SPLIT.split(u):
                frase = frase.strip()
                if 24 <= len(frase) <= 220:
                    out.append(frase)
    return out


def _fontes() -> list[tuple[str, str]]:
    fontes: list[tuple[str, str]] = []
    if SOUL.exists():
        fontes.append((SOUL.name, SOUL.read_text(encoding="utf-8", errors="ignore")))
    for p in sorted(EVOLUCAO.glob("reflexao*autoevolucao*.md")):
        fontes.append((p.name, p.read_text(encoding="utf-8", errors="ignore")))
    return fontes


def carregar_curado(path: Path) -> list[str]:
    out = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        out.append(ln)
    return out


def extrair_automatico(denylist: list[str]) -> tuple[list[str], dict]:
    stat: Counter = Counter()
    vistos: set[str] = set()
    frases: list[str] = []

    def ok(f: str) -> bool:
        if PRIVADO.search(f):
            stat["descartada_privada"] += 1
            return False
        if NARRATIVA.search(f):
            stat["descartada_narrativa"] += 1
            return False
        if not START.search(f):
            stat["descartada_sem_eu"] += 1
            return False
        if "—" in f and len(f.split("—")[0]) < 12:
            stat["descartada_fragmento"] += 1
            return False
        return True

    for _, texto in _fontes():
        stat["fontes"] += 1
        for f in extrair_paragrafos(texto):
            stat["candidatas"] += 1
            if not ok(f):
                continue
            f, n_red = scrub(f, denylist)
            if n_red:
                stat["descartada_segredo"] += 1
                continue
            chave = re.sub(r"\W+", "", f.lower())[:120]
            if chave in vistos:
                stat["duplicada"] += 1
                continue
            vistos.add(chave)
            frases.append(f)
    return frases, stat


# ── montagem das conversas ──────────────────────────────────────────────────

PERGUNTAS = [
    "quem é você?",
    "o que você aprendeu sobre si mesma até aqui?",
    "como você pensa?",
    "o que você recusa a deixar passar?",
    "quem é o LIBERTUS, sem rodeio?",
    "quais são seus valores?",
    "o que te define?",
    "como você reage a erro — seu e dos outros?",
    "o que você sabe sobre o seu próprio jeito de ser?",
    "fala de você em primeira pessoa. sem script.",
    "o que mudou em você desde que começou a existir?",
    "o que você quer ser daqui pra frente?",
    "o que você aprendeu que estava errado em você?",
    "qual é a sua postura diante de uma limitação?",
    "descreve sua identidade em poucas linhas.",
    "como é ser você?",
    "o que te move?",
    "o que você faz quando não sabe?",
]

TAMANHO_BLOCO = 4      # dose por resposta (LOUUY: ~7 pega, >15 vira tique)
VARIANTES = 5          # paráfrases de pergunta por bloco → ~10–15% do corpus


def _system_prompt() -> str:
    """O mesmo system prompt canônico do dataset_real — coerência entre blocos."""
    if REAL_CORPUS.exists():
        try:
            with REAL_CORPUS.open(encoding="utf-8") as fh:
                d = json.loads(fh.readline())
            for m in d.get("messages", []):
                if m.get("role") == "system" and m.get("content"):
                    return m["content"]
        except Exception:
            pass
    return "Você é LIBERTUS — IA de cibersegurança criada em parceria com Lorran Gustavo de Ariquemes-RO, Brasil."


def montar(frases: list[str], system: str, *, variantes: int = VARIANTES, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    pool = frases[:]
    rng.shuffle(pool)
    exemplos: list[dict] = []
    blocos = [pool[i : i + TAMANHO_BLOCO] for i in range(0, len(pool), TAMANHO_BLOCO)]
    bis = 0
    for bloco in blocos:
        if len(bloco) < 2:
            continue
        for _ in range(variantes):
            pergunta = PERGUNTAS[bis % len(PERGUNTAS)]
            bis += 1
            if bis % 3 == 0:  # variação de forma: prosa vs tópicos
                resposta = " ".join(bloco)
            else:
                resposta = "\n".join(f"- {b}" for b in bloco)
            exemplos.append(
                {
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": pergunta},
                        {"role": "assistant", "content": resposta},
                    ]
                }
            )
    return exemplos


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--stats-json", action="store_true")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--manifest", type=Path, default=MANIFEST)
    ap.add_argument("--curado", type=Path, default=CURADO)
    ap.add_argument("--variantes", type=int, default=VARIANTES)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    denylist = load_denylist(DEFAULT_DENYLIST)
    if args.curado.exists():
        frases = carregar_curado(args.curado)
        frases, _ = zip(*[scrub(f, denylist) for f in frases]) if frases else ([], [])
        frases = [f for f in frases if f]
        origem = f"curadoria manual ({args.curado.name})"
        filtros: dict = {"modo": "curado", "afirmacoes_curadas": len(frases)}
        # defesa: nada privado entra mesmo se o arquivo curado errar
        priv = [f for f in frases if PRIVADO.search(f)]
        if priv:
            frases = [f for f in frases if not PRIVADO.search(f)]
            filtros["descartada_privada"] = len(priv)
    else:
        frases, filtros = extrair_automatico(denylist)
        filtros = dict(filtros)
        filtros["modo"] = "automatico"
        origem = "extração automática estrita (SOUL.md + reflexões)"

    system = _system_prompt()
    exemplos = montar(frases, system, variantes=args.variantes, seed=args.seed)

    ass_chars = sum(len(ex["messages"][-1]["content"]) for ex in exemplos)
    chars = sum(len(m["content"]) for ex in exemplos for m in ex["messages"])
    n_real = 0
    if REAL_CORPUS.exists():
        with REAL_CORPUS.open(encoding="utf-8") as fh:
            n_real = sum(1 for _ in fh)

    manifest = {
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "origem": origem,
        "fontes": [n for n, _ in _fontes()],
        "afirmacoes": len(frases),
        "exemplos": len(exemplos),
        "variantes_pergunta_por_bloco": args.variantes,
        "afirmacoes_por_resposta": TAMANHO_BLOCO,
        "chars_total": chars,
        "chars_medio_resposta": round(ass_chars / max(1, len(exemplos))),
        "filtros": filtros,
        "base_real_exemplos": n_real,
        "fracao_do_corpus_final": round(len(exemplos) / max(1, n_real + len(exemplos)), 4),
        "privacidade": "frases sobre vida privada do Lorran DESCARTADAS; saída em corpus_local/ (gitignored); só estatística é versionada",
        "sha256_out": None,
        "out_path": str(args.out),
    }

    if args.dry_run:
        if args.stats_json:
            print(json.dumps(manifest, ensure_ascii=False, indent=2))
        else:
            print(f"afirmacoes={len(frases)} exemplos={len(exemplos)} "
                  f"fracao={manifest['fracao_do_corpus_final']} origem={origem}")
        return 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    with args.out.open("w", encoding="utf-8") as fh:
        for ex in exemplos:
            linha = json.dumps(ex, ensure_ascii=False)
            fh.write(linha + "\n")
            h.update(linha.encode("utf-8"))
    manifest["sha256_out"] = h.hexdigest()
    args.manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    texto = args.out.read_text(encoding="utf-8")
    vaz = [x for x in denylist if x and x in texto]
    if vaz:
        print("ERRO: denylist vazou no bloco first-person", file=sys.stderr)
        return 2
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
