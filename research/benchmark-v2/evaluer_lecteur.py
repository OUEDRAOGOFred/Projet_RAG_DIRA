"""Harnais unifié d'évaluation des lecteurs LLM pour le benchmark v2 (Piste A).

Compare proprement, à budget de tokens identique (`--max-tokens 512` par défaut) :
- Format d'ancrage : `--format copie` (citations recopiées) vs `--format ids` (identifiants d'extraits `[id]`).
- Contexte fourni  : `--contexte top5` (sorties du retriever) vs `--contexte oracle` (preuves annotées garanties).
- Backends         : Ollama (`/api/chat`) OU toute API compatible OpenAI (`--backend openai`, ex. vLLM, OpenRouter,
                     Together, Groq, Gemini OpenAI-compat via `--api-base` et `OPENAI_API_KEY`).

Sortie : un journal JSONL horodaté et reproductible (empreinte protocole, modèle, tokens entrée/sortie,
vérification automatique de provenance et garde-fou lexical optionnel), prêt pour notation humaine.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
COUPURE = re.compile(r"(?<=[.!?;])\s+(?=[A-ZÀ-ÖØ-Þ«])|\n[ \t]*\n")
NOMBRE_RE = re.compile(r"\d+(?:[.,]\d+)?")
ARTICLE_RE = re.compile(r"\barticle\s+(\d+|premier)(?:er)?\b", re.I)

PROMPT_IDS = """Lis les extraits numérotés comme des sources exclusives. Réponds en français et traite
tous les éléments demandés. Utilise uniquement les informations établies par les extraits.
Rends un objet JSON avec trois champs : decision, reponse, citations.
- decision : "repondre" ou "insuffisant".
- Si tu peux répondre, mets une réponse concise, précise et complète (unités, dates, conditions, exceptions) dans reponse.
- Si les extraits ne permettent pas de conclure (renvoi à un autre texte, donnée absente, périmètre insuffisant),
  mets decision = "insuffisant" et explique brièvement ce qui manque dans reponse sans inventer la valeur demandée.
- citations : liste d'entiers contenant les identifiants [id] des extraits qui justifient la réponse ou l'abstention.
  Ne recopie pas le texte dans citations. Si aucun extrait pertinent n'est disponible, mets []."""

PROMPT_COPIE = """Lis les passages numérotés comme des sources exclusives. Réponds en français et traite
tous les éléments demandés. Utilise uniquement les informations établies par les passages.
Rends un objet JSON avec trois champs : decision, reponse, citations.
- decision : "repondre" ou "insuffisant".
- Si tu peux répondre, mets une réponse concise, précise et complète dans reponse.
- Si les passages ne permettent pas de conclure, mets decision = "insuffisant" et explique brièvement
  ce qui manque dans reponse sans inventer la valeur demandée.
- citations : liste d'objets {"passage": <entier 1..N>, "extrait": "<citation littérale copiée du passage>"}
  soutenant la réponse ou l'abstention. Si aucun passage ne s'applique, mets []."""


def normaliser_espace(s: str) -> str:
    return " ".join((s or "").split())


def normaliser_typo(s: str) -> str:
    t = unicodedata.normalize("NFD", normaliser_espace(s).lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return t.replace("’", "'").replace("`", "'")


def etiqueter_extraits(passages):
    extraits = []
    vus = set()
    for p in passages:
        for fr in p["fragments"]:
            for morceau in COUPURE.split(fr["texte"]):
                txt = normaliser_espace(morceau)
                cle = (p["original"], txt)
                if txt and cle not in vus:
                    vus.add(cle)
                    extraits.append({
                        "id": len(extraits) + 1,
                        "rang": p["rang"],
                        "original": p["original"],
                        "page_debut": fr["page_debut"],
                        "page_fin": fr["page_fin"],
                        "texte": txt,
                    })
    return extraits


def extraire_articles(texte: str):
    return {"1" if a.lower() == "premier" else str(int(a)) for a in ARTICLE_RE.findall(texte or "")}


def verifier_garde_fou_lexical(reponse: str, textes_cites):
    preuve = " ".join(textes_cites)
    nums_rep = set(NOMBRE_RE.findall(reponse or ""))
    nums_prv = set(NOMBRE_RE.findall(preuve)) | extraire_articles(preuve)
    arts_rep = extraire_articles(reponse or "")
    arts_prv = extraire_articles(preuve)
    nums_manquants = sorted(nums_rep - nums_prv)
    arts_manquants = sorted(arts_rep - arts_prv)
    return {
        "ok": not nums_manquants and not arts_manquants,
        "nombres_non_ancres": nums_manquants,
        "articles_non_ancres": arts_manquants,
    }


def valider_ids(objet, extraits, fin: str):
    if fin not in ("stop", "end_turn") or not isinstance(objet, dict):
        return {"statut": "sortie_invalide", "decision": "", "reponse": "", "citations": [], "provenance_ok": False}
    decision = (objet.get("decision") or "").strip().lower()
    if decision == "répondre":
        decision = "repondre"
    reponse = objet.get("reponse") if isinstance(objet.get("reponse"), str) else (
        objet.get("response") if isinstance(objet.get("response"), str) else None
    )
    ids = objet.get("citations")
    if (
        decision not in ("repondre", "insuffisant")
        or reponse is None
        or not isinstance(ids, list)
        or any(type(i) is not int or not 1 <= i <= len(extraits) for i in ids)
    ):
        return {"statut": "sortie_invalide", "decision": decision, "reponse": "", "citations": [], "provenance_ok": False}
    if decision == "repondre" and (not reponse.strip() or not ids):
        return {"statut": "reponse_sans_citation", "decision": decision, "reponse": reponse.strip(), "citations": [], "provenance_ok": False}
    cites = [extraits[i - 1] for i in dict.fromkeys(ids)]
    garde = verifier_garde_fou_lexical(reponse, [c["texte"] for c in cites]) if decision == "repondre" else {"ok": True}
    return {
        "statut": "a_relire" if decision == "repondre" else "abstention",
        "decision": decision,
        "reponse": reponse.strip(),
        "citations": cites,
        "provenance_ok": bool(cites) or decision == "insuffisant",
        "garde_fou_lexical": garde,
    }


def valider_copie(objet, passages, fin: str):
    if fin not in ("stop", "end_turn") or not isinstance(objet, dict):
        return {"statut": "sortie_invalide", "decision": "", "reponse": "", "citations": [], "provenance_ok": False}
    decision = (objet.get("decision") or "").strip().lower()
    if decision == "répondre":
        decision = "repondre"
    reponse = objet.get("reponse") if isinstance(objet.get("reponse"), str) else (
        objet.get("response") if isinstance(objet.get("response"), str) else None
    )
    bruts = objet.get("citations")
    if decision not in ("repondre", "insuffisant") or reponse is None or not isinstance(bruts, list):
        return {"statut": "sortie_invalide", "decision": decision, "reponse": "", "citations": [], "provenance_ok": False}

    verifiees = []
    strict_ok = True
    typo_ok = True
    for item in bruts:
        if not isinstance(item, dict) or type(item.get("passage")) is not int or not isinstance(item.get("extrait"), str):
            strict_ok = typo_ok = False
            continue
        idx = item["passage"]
        ext = normaliser_espace(item["extrait"])
        if not 1 <= idx <= len(passages) or not ext:
            strict_ok = typo_ok = False
            continue
        p = passages[idx - 1]
        plein = normaliser_espace(" ".join(fr["texte"] for fr in p["fragments"]))
        if ext in plein:
            verifiees.append({"passage": idx, "original": p["original"], "extrait": ext, "correspondance": "stricte"})
        elif normaliser_typo(ext) in normaliser_typo(plein):
            strict_ok = False
            verifiees.append({"passage": idx, "original": p["original"], "extrait": ext, "correspondance": "typo"})
        else:
            strict_ok = typo_ok = False

    if decision == "repondre" and (not reponse.strip() or not verifiees or not typo_ok):
        return {
            "statut": "citation_invalide",
            "decision": decision,
            "reponse": reponse.strip(),
            "citations": verifiees,
            "provenance_stricte": False,
            "provenance_ok": False,
        }
    garde = verifier_garde_fou_lexical(reponse, [c["extrait"] for c in verifiees]) if decision == "repondre" else {"ok": True}
    return {
        "statut": "a_relire" if decision == "repondre" else "abstention",
        "decision": decision,
        "reponse": reponse.strip(),
        "citations": verifiees,
        "provenance_stricte": strict_ok and (bool(verifiees) or decision == "insuffisant"),
        "provenance_ok": typo_ok and (bool(verifiees) or decision == "insuffisant"),
        "garde_fou_lexical": garde,
    }


def construire_passages_oracle(corrige_row, sources, cache: Path):
    """Construit les passages Oracle à partir des pages exactes annotées dans le corrigé."""
    ancrages = corrige_row.get("preuves") or corrige_row.get("contexte_limite") or []
    par_doc_page = {}
    for a in ancrages:
        src = sources[a["source"]] if "source" in a and a["source"] in sources else a
        key = src["empreinte_sha256"]
        chemin = src.get("chemin_local") or a.get("chemin_local") or key
        page = a["page_pdf"]
        par_doc_page.setdefault((key, chemin), set()).add(page)

    passages = []
    for rang, ((key, chemin), pages_set) in enumerate(par_doc_page.items(), 1):
        txt = (cache / f"{key}.txt").read_text(encoding="utf-8", errors="replace")
        pages = txt.removesuffix("\f").split("\f")
        frags = []
        for pno in sorted(pages_set):
            if 1 <= pno <= len(pages):
                frags.append({"page_debut": pno, "page_fin": pno, "texte": pages[pno - 1]})
        passages.append({"rang": rang, "titre": Path(chemin).stem, "original": chemin, "fragments": frags})
    return passages


def appeler_modele(session, backend: str, api_base: str, modele: str, prompt_sys: str, msg_user: str, max_tokens: int, seed: int):
    if backend == "ollama":
        r = session.post(
            api_base.rstrip("/") + "/api/chat",
            json={
                "model": modele,
                "format": "json",
                "stream": False,
                "options": {"temperature": 0, "seed": seed, "num_ctx": 8192, "num_predict": max_tokens},
                "messages": [
                    {"role": "system", "content": prompt_sys},
                    {"role": "user", "content": msg_user},
                ],
            },
            timeout=1200,
        )
        if r.status_code == 500 and "repeat limit" in r.text.lower():
            return r.text, "error_repeat_limit", None, None
        r.raise_for_status()
        d = r.json()
        return d["message"]["content"], d.get("done_reason", ""), d.get("prompt_eval_count"), d.get("eval_count")

    if backend == "ant":
        payload = {
            "model": modele,
            "max_tokens": max_tokens,
            "thinking": {"type": "disabled"},
            "system": prompt_sys + "\nRéponds uniquement par un objet JSON valide, sans bloc markdown ni texte autour.",
            "messages": [{"role": "user", "content": msg_user}],
        }
        last_err = ""
        for attempt in range(5):
            proc = subprocess.run(
                ["ant", "--format", "json", "--no-color", "messages", "create"],
                input=json.dumps(payload, ensure_ascii=False),
                text=True,
                capture_output=True,
                timeout=300,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                d = json.loads(proc.stdout)
                texte = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text").strip()
                if texte.startswith("```"):
                    texte = re.sub(r"^```(?:json)?\s*|\s*```$", "", texte, flags=re.S).strip()
                usage = d.get("usage") or {}
                return texte, d.get("stop_reason", ""), usage.get("input_tokens"), usage.get("output_tokens")
            last_err = (proc.stderr or proc.stdout or f"rc={proc.returncode}").strip()
            if any(code in last_err for code in ("429", "529", "500", "502", "503", "overloaded", "rate_limit")):
                time.sleep(min(30, 2 ** (attempt + 1)))
                continue
            raise RuntimeError(f"ant CLI error: {last_err}")
        raise RuntimeError(f"ant CLI failed after retries: {last_err}")

    if backend == "anthropic":
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        r = session.post(
            api_base.rstrip("/") + "/v1/messages",
            headers={
                "Content-Type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            },
            json={
                "model": modele,
                "max_tokens": max_tokens,
                "temperature": 0,
                "system": prompt_sys + "\nRéponds uniquement par un objet JSON valide, sans bloc markdown.",
                "messages": [{"role": "user", "content": msg_user}],
            },
            timeout=300,
        )
        r.raise_for_status()
        d = r.json()
        texte = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text").strip()
        if texte.startswith("```"):
            texte = re.sub(r"^```(?:json)?\s*|\s*```$", "", texte, flags=re.S).strip()
        usage = d.get("usage") or {}
        return texte, d.get("stop_reason", ""), usage.get("input_tokens"), usage.get("output_tokens")

    # Backend OpenAI-compatible (vLLM, OpenRouter, Together, Gemini OpenAI-compat, etc.)
    headers = {"Content-Type": "application/json"}
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    r = session.post(
        api_base.rstrip("/") + "/chat/completions",
        headers=headers,
        json={
            "model": modele,
            "temperature": 0,
            "seed": seed,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": prompt_sys},
                {"role": "user", "content": msg_user},
            ],
        },
        timeout=300,
    )
    r.raise_for_status()
    d = r.json()
    choice = d["choices"][0]
    usage = d.get("usage") or {}
    return choice["message"]["content"], choice.get("finish_reason", ""), usage.get("prompt_tokens"), usage.get("completion_tokens")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lot", type=Path, required=True, help="Dossier contenant questions.csv, corrige.jsonl, sources.json (et passages.json si --contexte top5).")
    parser.add_argument("--passages", type=Path, help="Fichier passages.json (par défaut <lot>/passages.json en mode top5).")
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache/dira/recherche")
    parser.add_argument("--contexte", choices=("top5", "oracle"), default="top5")
    parser.add_argument("--format", dest="fmt", choices=("ids", "copie"), default="ids")
    parser.add_argument("--backend", choices=("ollama", "openai", "anthropic", "ant"), default="ollama")
    parser.add_argument("--api-base", default="http://127.0.0.1:11434")
    parser.add_argument("--modele", required=True)
    parser.add_argument("--max-tokens", type=int, default=512)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--limite", type=int, default=0, help="Limiter aux N premières questions (0 = toutes).")
    parser.add_argument("--reprendre", action="store_true")
    parser.add_argument("--sortie", type=Path, required=True)
    args = parser.parse_args()

    with (args.lot / "questions.csv").open(encoding="utf-8-sig", newline="") as f:
        questions = list(csv.DictReader(f))
    corrige = {r["id"]: r for r in map(json.loads, (args.lot / "corrige.jsonl").read_text(encoding="utf-8").splitlines())}
    sources = json.loads((args.lot / "sources.json").read_text(encoding="utf-8")) if (args.lot / "sources.json").is_file() else {}

    classements = {}
    if args.contexte == "top5":
        p_path = args.passages or (args.lot / "passages.json")
        classements = {r["question"]: r["passages"] for r in json.loads(p_path.read_text(encoding="utf-8"))}

    protocole = hashlib.sha256(
        f"{args.modele}|{args.contexte}|{args.fmt}|{args.max_tokens}|{args.seed}".encode()
        + Path(__file__).read_bytes()
    ).hexdigest()

    faits = set()
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    if args.reprendre and args.sortie.is_file():
        for l in args.sortie.read_text(encoding="utf-8").splitlines():
            row = json.loads(l)
            if row.get("protocole") != protocole:
                raise SystemExit("Journal incompatible avec ce protocole.")
            faits.add(row["id"])

    todo = [q for q in questions if q["id"] not in faits]
    if args.limite > 0:
        todo = todo[: args.limite]

    def traiter_question(q):
        ident = q["id"]
        passages = (
            construire_passages_oracle(corrige[ident], sources, args.cache)
            if args.contexte == "oracle"
            else classements[q["question"]]
        )
        if args.fmt == "ids":
            extraits = etiqueter_extraits(passages)
            ctx = "\n".join(f"[{e['id']}] {e['texte']}" for e in extraits)
            prompt_sys = PROMPT_IDS
        else:
            extraits = None
            blocs = []
            for p in passages:
                corps = "\n".join(fr["texte"].strip() for fr in p["fragments"])
                blocs.append(f"=== PASSAGE {p['rang']} ({p.get('titre','')}) ===\n{corps}")
            ctx = "\n\n".join(blocs)
            prompt_sys = PROMPT_COPIE

        with requests.Session() as sess:
            brut, fin, tok_in, tok_out = appeler_modele(
                sess, args.backend, args.api_base, args.modele,
                prompt_sys, q["question"] + "\n\n" + ctx, args.max_tokens, args.seed,
            )
        try:
            objet = json.loads(brut)
        except json.JSONDecodeError:
            objet = None
        controle = valider_ids(objet, extraits, fin) if args.fmt == "ids" else valider_copie(objet, passages, fin)
        return {
            "id": ident,
            "question": q["question"],
            "modele": args.modele,
            "contexte": args.contexte,
            "format": args.fmt,
            "max_tokens": args.max_tokens,
            "protocole": protocole,
            "fin": fin,
            "tokens_entree": tok_in,
            "tokens_sortie": tok_out,
            "brut": brut,
            "controle": controle,
        }

    with args.sortie.open("a" if args.reprendre else "x", encoding="utf-8") as out:
        if args.workers <= 1:
            for q in todo:
                row = traiter_question(q)
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
                out.flush()
                print(f"[{row['id']}] fin={row['fin']} statut={row['controle']['statut']} tok_in={row['tokens_entree']} tok_out={row['tokens_sortie']}", flush=True)
        else:
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                futs = {pool.submit(traiter_question, q): q["id"] for q in todo}
                for fut in as_completed(futs):
                    row = fut.result()
                    out.write(json.dumps(row, ensure_ascii=False) + "\n")
                    out.flush()
                    print(f"[{row['id']}] fin={row['fin']} statut={row['controle']['statut']} tok_in={row['tokens_entree']} tok_out={row['tokens_sortie']}", flush=True)


if __name__ == "__main__":
    main()
