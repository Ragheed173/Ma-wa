"""Evaluation helpers: measure AI mapping accuracy and extraction precision/recall against labeled cases."""
from __future__ import annotations


def evaluate_mapping(cases: list, predictions: list) -> dict:
    total = correct = 0
    for case, pred in zip(cases, predictions):
        for col, expected in case["expected"].items():
            total += 1
            got = (pred.get(col) or {}).get("target")
            correct += got == expected
    return {"fields_total": total, "fields_correct": correct, "accuracy": (correct / total) if total else 0.0}


def evaluate_extraction(expected: list, got: list) -> dict:
    exp = set(expected)
    hits = sum(1 for g in got if g in exp)
    found = len({g for g in got if g in exp})
    return {"precision": (hits / len(got)) if got else 0.0, "recall": (found / len(exp)) if exp else 0.0,
            "expected": len(exp), "returned": len(got)}
