"""Send labelled examples to the running service. No reference answer goes to the API."""

import argparse
import json
import mimetypes
import unicodedata
from collections import Counter
from pathlib import Path
from statistics import mean
from time import perf_counter

import httpx

ROOT = Path(__file__).resolve().parent
FIELDS = ("products", "price", "discount", "start_date", "end_date", "conditions")


def normalize(value):
    if isinstance(value, list):
        return sorted(normalize(item) for item in value)
    if isinstance(value, str):
        text = unicodedata.normalize("NFC", value).casefold().replace("’", "'")
        return " ".join(text.split())
    return value


def blank(value):
    # A declared price of zero is still a supplied price.
    return value in (None, [], "")


def character_edits(reference, output):
    """Levenshtein distance for the image transcripts, using one row at a time."""
    previous = list(range(len(output) + 1))
    for i, a in enumerate(reference, 1):
        row = [i]
        for j, b in enumerate(output, 1):
            replace = previous[j - 1] + (a != b)
            row.append(min(previous[j] + 1, row[j - 1] + 1, replace))
        previous = row
    return previous[-1]


def score(case, response, elapsed_ms):
    gold, draft = case["expected"], response["draft"]
    usage = response["usage"]
    actual = {field: draft["offer"][field] for field in FIELDS}
    actual["misleading"] = draft["misleading"]
    row = {
        "id": case["id"], "engine": response["engine"], "ms": round(elapsed_ms, 3),
        "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
        "cost_usd": usage["cost_usd"], "actual": actual,
        "missing": [], "invented": [], "different": [],
    }
    for field in FIELDS:
        expected, found = normalize(gold[field]), normalize(actual[field])
        if expected == found or (blank(expected) and blank(found)):
            continue
        if blank(found):
            row["missing"].append(field)
        elif blank(expected):
            row["invented"].append(field)
        else:
            row["different"].append(field)

    if "image" in case:
        reference = normalize(case["transcript"])
        row["transcript"] = response["source_text"]
        row["chars"] = len(reference)
        row["edits"] = character_edits(reference, normalize(row["transcript"]))
    return row


def summarize(cases, rows):
    """Score every requested case. Errors never earn credit for blank answers."""
    valid = [r for r in rows if "error" not in r]
    gold = {c["id"]: c["expected"] for c in cases}
    supplied = sum(not blank(g[field]) for g in gold.values() for field in FIELDS)
    positives = sum(g["misleading"] for g in gold.values())
    correct_supplied = correct_blank = detected = false_alarms = 0
    for row in valid:
        expected = gold[row["id"]]
        filled = sum(not blank(expected[field]) for field in FIELDS)
        correct_supplied += filled - len(row["missing"]) - len(row["different"])
        correct_blank += len(FIELDS) - filled - len(row["invented"])
        if row["actual"]["misleading"]:
            if expected["misleading"]:
                detected += 1
            else:
                false_alarms += 1

    summary = {
        "requested": len(cases), "succeeded": len(valid),
        "engines": dict(Counter(r["engine"] for r in valid)),
        "fields": len(cases) * len(FIELDS), "correct": correct_supplied + correct_blank,
        "supplied": supplied, "correct_supplied": correct_supplied,
        "correct_blank": correct_blank,
        "invented": sum(len(r["invented"]) for r in valid),
        "different": sum(len(r["different"]) for r in valid),
        "positives": positives, "detected": detected, "false_alarms": false_alarms,
        "mean_ms": round(mean(r["ms"] for r in valid), 3) if valid else None,
        "mean_cost_usd": round(mean(r["cost_usd"] for r in valid), 9) if valid else None,
    }
    chars = sum(r.get("chars", 0) for r in valid)
    if chars:
        summary["chars"] = chars
        summary["edits"] = sum(r["edits"] for r in valid)
    return summary


def ratio(count, total):
    return f"{count}/{total} ({count / total:.1%})" if total else "—"


def markdown(label, engine, summary, cases, rows):
    s = summary
    engines = ", ".join(f"{name} × {n}" for name, n in s["engines"].items()) or "—"
    values = {
        "Réponses reçues": ratio(s["succeeded"], s["requested"]),
        "Moteurs utilisés": engines,
        "Valeurs explicites bien extraites": ratio(s["correct_supplied"], s["supplied"]),
        "Champs absents laissés vides": ratio(s["correct_blank"], s["fields"] - s["supplied"]),
        "Champs corrects, absences comprises": ratio(s["correct"], s["fields"]),
        "Valeurs ajoutées dans les champs absents": s["invented"],
        "Valeurs différentes de la référence": s["different"],
        "Formulations trompeuses détectées": ratio(s["detected"], s["positives"]),
        "Fausses alertes": s["false_alarms"],
        "Durée moyenne par réponse (ms)": s["mean_ms"] if s["succeeded"] else "—",
        "Coût API moyen estimé par réponse (USD)": f"{s['mean_cost_usd']:.9f}" if s["succeeded"] else "—",
    }
    if "chars" in s:
        values["Taux d’erreur par caractère"] = ratio(s["edits"], s["chars"])
    lines = [f"# {label} · {engine}", "", "| Indicateur | Résultat |", "|---|---:|"]
    lines.extend(f"| {name} | {value} |" for name, value in values.items())
    gaps = []
    for case, row in zip(cases, rows, strict=True):
        issues = []
        if "error" in row:
            issues.append(row["error"])
        else:
            for key, word in [("missing", "Omission"), ("invented", "Ajout"), ("different", "Écart")]:
                issues.extend(f"{word} `{f}`" for f in row[key])
            if row["actual"]["misleading"] != case["expected"]["misleading"]:
                issues.append("Fausse alerte" if row["actual"]["misleading"] else "Alerte manquée")
            if row.get("edits"):
                issues.append(f"Distance de transcription de {row['edits']}")
        if issues:
            gaps.append(f"| {row['id']} | {', '.join(issues)} |")
    lines += ["", "## Écarts par demande", "", "| Cas | Écart |", "|---|---|"]
    lines += gaps or ["| — | Aucun écart mesuré |"]
    lines += ["", "[Méthode et limites](../../docs/evaluation.md)", ""]
    return "\n".join(lines)


def generate(client, engine, case):
    parts = {
        "shop": (None, json.dumps(case["shop"], ensure_ascii=False)),
        "engine": (None, engine),
        "persist": (None, "false"),
    }
    if "image" in case:
        path = ROOT / case["image"]
        parts["file"] = (path.name, path.read_bytes(), mimetypes.guess_type(path.name)[0])
    else:
        parts["text"] = (None, case["text"])
    start = perf_counter()
    response = client.post("/api/generate", files=parts)
    elapsed_ms = (perf_counter() - start) * 1000
    response.raise_for_status()
    return score(case, response.json(), elapsed_ms)


def evaluate(client, engine, images=False, holdout=False):
    kind, label, source = ("images", "Images", "images.json") if images else ("text", "Texte", "cases.json")
    if holdout:
        kind, label, source = "holdout", "Demandes complémentaires", "holdout.json"
    cases = json.loads((ROOT / source).read_text(encoding="utf-8"))
    rows = []
    for case in cases:
        try:
            row = generate(client, engine, case)
        except httpx.HTTPStatusError as exc:
            row = {"id": case["id"], "error": f"HTTP {exc.response.status_code}"}
        except (httpx.RequestError, ValueError, KeyError, TypeError) as exc:
            row = {"id": case["id"], "error": type(exc).__name__}
        rows.append(row)

    summary = summarize(cases, rows)
    complete = summary["succeeded"] == len(cases)
    report = markdown(label, engine, summary, cases, rows)
    payload = {"dataset": source, "requested_engine": engine, "summary": summary, "cases": rows}
    output = ROOT / "results"
    output.mkdir(exist_ok=True)
    basename = f"{kind}-{engine}" if complete else f"{kind}-{engine}-partial"
    (output / f"{basename}.md").write_text(report, encoding="utf-8")
    serialized = json.dumps(payload, ensure_ascii=False, indent=2)
    (output / f"{basename}.json").write_text(serialized + "\n", encoding="utf-8")
    print(report)
    return complete


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--engine", choices=("rules", "local", "auto", "gemini"), default="rules")
    parser.add_argument("--images", action="store_true", help="Évaluer aussi les affiches.")
    parser.add_argument("--holdout", action="store_true", help="Inclure les demandes inédites.")
    args = parser.parse_args()
    with httpx.Client(base_url=args.base_url, timeout=120, trust_env=False) as client:
        ok = evaluate(client, args.engine)
        if args.images:
            ok = evaluate(client, args.engine, images=True) and ok
        if args.holdout:
            ok = evaluate(client, args.engine, holdout=True) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
