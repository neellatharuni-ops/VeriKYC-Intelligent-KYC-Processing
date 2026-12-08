"""Dataset adapters and field-level OCR benchmark metrics.

A field is an exact-match true positive only when its normalized value matches.
A wrong non-empty prediction contributes both one false negative and one false
positive. Missing predictions contribute false negatives; unlabelled extra
predictions contribute false positives. Metrics are computed per field and
micro/macro averaged over labelled fields.
"""
from __future__ import annotations
import json, re, unicodedata
from pathlib import Path
from typing import Any, Dict, List
from collections import defaultdict

FIELD_ALIASES = {"name":"full_name", "company":"merchant_name", "date":"document_date",
                 "receipt_date":"document_date", "address":"address", "total":"total",
                 "id":"id_number", "id_no":"id_number", "dob":"date_of_birth"}

def normalize_text(value: Any) -> str:
    value = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)).strip()

def _f1_chars(expected: str, actual: str) -> float:
    a, b = normalize_text(expected), normalize_text(actual)
    if not a and not b: return 1.0
    if not a or not b: return 0.0
    prev = list(range(len(b)+1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1): cur.append(min(cur[-1]+1, prev[j]+1, prev[j-1]+(ca != cb)))
        prev = cur
    return max(0.0, 1.0 - prev[-1] / max(len(a), len(b)))

def _canonical_fields(fields):
    result = {}
    for key, value in (fields or {}).items():
        result[FIELD_ALIASES.get(str(key).lower(), str(key))] = value
    return result

def _prf(tp, fp, fn):
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4),
            "precision_percent": round(precision*100, 2), "recall_percent": round(recall*100, 2),
            "f1_percent": round(f1*100, 2), "tp": tp, "fp": fp, "fn": fn}

def score_record(expected: Dict[str, Any], actual_text: str, actual_fields: Dict[str, Any] | None = None) -> Dict[str, Any]:
    text_score = _f1_chars(expected.get("text", ""), actual_text) if expected.get("text") else None
    gt = _canonical_fields(expected.get("fields") or {})
    pred = _canonical_fields(actual_fields or {})
    checks, counts = [], defaultdict(lambda: [0, 0, 0])
    for key, val in gt.items():
        want, got = normalize_text(val), normalize_text(pred.get(key))
        matched = bool(want) and want == got
        tp, fp, fn = counts[key]
        if matched: tp += 1
        else:
            if got: fp += 1
            fn += 1
        counts[key] = [tp, fp, fn]
        checks.append({"field": key, "expected": val, "predicted": pred.get(key),
                       "exact_match": matched, **_prf(tp if matched else 0, 0 if matched else (1 if got else 0), 0 if matched else 1)})
    # Penalize non-empty predictions for fields not annotated in ground truth.
    for key, got_value in pred.items():
        if key not in gt and normalize_text(got_value):
            tp, fp, fn = counts[key]; counts[key] = [tp, fp + 1, fn]
            checks.append({"field": key, "expected": None, "predicted": got_value,
                           "exact_match": False, "unlabelled_prediction": True})
    field_metrics = {k: _prf(*v) for k, v in sorted(counts.items())}
    total = [sum(v[i] for v in counts.values()) for i in range(3)]
    micro = _prf(*total)
    macro_f1 = round(sum(m["f1"] for m in field_metrics.values()) / len(field_metrics), 4) if field_metrics else None
    accuracy = round(100*sum(1 for x in checks if x["exact_match"])/len(checks),2) if checks else None
    return {"text_similarity_percent": round(text_score*100,2) if text_score is not None else None,
            "field_accuracy_percent": accuracy, "field_precision_recall_f1": micro,
            "field_macro_f1": macro_f1, "per_field_metrics": field_metrics, "field_checks": checks}

def load_manifest(path: Path) -> List[Dict[str, Any]]:
    rows=[]
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip(): rows.append(json.loads(line))
    return rows

def aggregate(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    def avg(key):
        vals=[r[key] for r in results if r.get(key) is not None]
        return round(sum(vals)/len(vals),4) if vals else None
    totals = [0, 0, 0]
    per_field = defaultdict(lambda: [0, 0, 0])
    for row in results:
        metric = row.get("field_precision_recall_f1") or {}
        for i, key in enumerate(("tp", "fp", "fn")): totals[i] += int(metric.get(key, 0))
        for field, m in (row.get("per_field_metrics") or {}).items():
            for i, key in enumerate(("tp", "fp", "fn")): per_field[field][i] += int(m.get(key, 0))
    return {"samples":len(results),"text_similarity_percent":avg("text_similarity_percent"),
            "field_accuracy_percent":avg("field_accuracy_percent"),
            "field_precision_recall_f1":_prf(*totals),
            "field_macro_f1": round(sum(_prf(*v)["f1"] for v in per_field.values())/len(per_field),4) if per_field else None,
            "per_field_metrics":{k:_prf(*v) for k,v in sorted(per_field.items())},
            "records":results}
