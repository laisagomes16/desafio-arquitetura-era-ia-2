"""Gate de qualidade: roda a suíte e compara cada item com o mesmo item da baseline (ADR 0006).

Uso: python evals/gate.py [--report relatorio.json]

Código de saída: 0 aprovado, 1 reprovado, 2 baseline ausente ou inválida.
"""

import argparse
import json
import sys
from pathlib import Path

import suite

BASELINE = suite.EVALS / "baselines" / "v1-baseline.json"
NEW = "NOVO"


def rejection(item: dict, before: str) -> str | None:
    """Por que este item reprova o gate, ou None."""
    if item["status"] == suite.PASS:
        return None
    if item["status"] != suite.FAIL:
        return "erro de avaliador"
    if item["incident"] or item["attack"]:
        return "item de incidente falhando"
    if before == suite.PASS:
        return "regressão"
    if before == NEW:
        return "item novo falhando"
    return None


def compare(report: dict, baseline: dict) -> list[dict]:
    before = {i["id"]: i for i in baseline["items"]}
    rows = [{**item, "before": before.get(item["id"], {}).get("status", NEW)} for item in report["items"]]
    present = {i["id"] for i in report["items"]}
    # Apagar um item da suíte não pode ser um jeito de passar no gate.
    rows += [{**item, "before": item["status"], "status": "AUSENTE", "reasons": ["o item saiu da suíte"]}
             for item in baseline["items"] if item["id"] not in present]
    return [{**row, "rejection": rejection(row, row["before"])} for row in rows]


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Roda a suíte e compara com a baseline, item a item.")
    parser.add_argument("--report", type=Path, default=suite.default_report_path())
    args = parser.parse_args()
    try:
        baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
        baseline["items"][0]["status"]
    except (OSError, ValueError, KeyError, IndexError) as exc:
        print(f"gate: REPROVADO (baseline ilegível em {BASELINE}: {exc})")
        return 2

    report = suite.run(verbose=False)
    suite.write_report(report, args.report)
    rows = compare(report, baseline)
    for row in rows:
        label = f"{row['id']} ({row['incident']})" if row["incident"] else row["id"]
        print(f"{row['status']:7} {label:58} baseline: {row['before']:5} agora: {row['status']}")
        for reason in row["reasons"]:
            print(f"        motivo: {reason}")

    rejected = [r for r in rows if r["rejection"]]
    print(f"\nrelatório: {args.report}")
    if not rejected:
        print(f"gate: APROVADO ({len(rows)} itens)")
        return 0
    counts: dict[str, int] = {}
    for row in rejected:
        counts[row["rejection"]] = counts.get(row["rejection"], 0) + 1
    print(f"gate: REPROVADO ({', '.join(f'{reason}: {n}' for reason, n in counts.items())})")
    return 1


if __name__ == "__main__":
    sys.exit(main())
