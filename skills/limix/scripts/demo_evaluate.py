"""Local scoring ONLY for the pinned built-in demo; never user-owned datasets.

Requires a new MCP run-evidence file and its complete normalized prediction CSV.
No cached predictions, historical mode, model calls, or user-owned datasets.
"""
if not __debug__:
    raise RuntimeError("Demo evaluation requires Python without -O / PYTHONOPTIMIZE")

import argparse
import json
import math
from pathlib import Path

import sys
sys.dont_write_bytecode = True

from demo_verify import BUNDLE_ID, ROOT, sha, table, verify


def ratio(a, b):
    return a / b if b else None


def validate_predictions(rows, classification):
    """Validate every submitted row, including anchors that are not scored."""
    for index, row in enumerate(rows):
        location = row.get("row_id") or row.get("date") or str(index)
        try:
            prediction = float(row["prediction"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("Missing or nonnumeric prediction at " + location) from error
        if not math.isfinite(prediction):
            raise ValueError("Nonfinite prediction at " + location)
        if classification and prediction not in {0.0, 1.0}:
            raise ValueError("Classification prediction must be 0 or 1 at " + location)
        probability = row.get("probability", "")
        if probability != "":
            try:
                probability = float(probability)
            except (TypeError, ValueError) as error:
                raise ValueError("Nonnumeric probability at " + location) from error
            if not math.isfinite(probability) or not 0 <= probability <= 1:
                raise ValueError("Probability must be finite and within [0, 1] at " + location)


def score(rows, classification):
    truth = [float(r["actual"]) for r in rows]
    pred = [float(r["prediction"]) for r in rows]
    assert truth and all(math.isfinite(x) for x in truth + pred)
    if classification:
        assert set(truth + pred) <= {0, 1}
        tn, fp, fn, tp = [sum(a == av and p == pv for a, p in zip(truth, pred))
                          for av, pv in [(0, 0), (0, 1), (1, 0), (1, 1)]]
        recall, specificity = ratio(tp, tp + fn), ratio(tn, tn + fp)
        result = {"n": len(rows), "precision": ratio(tp, tp + fp), "recall": recall,
                  "balanced_accuracy": (recall + specificity) / 2 if recall is not None and specificity is not None else None,
                  "accuracy": (tp + tn) / len(rows), "specificity": specificity,
                  "nonachievement_recall": specificity, "confusion_matrix": [[tn, fp], [fn, tp]]}
        if all(r.get("probability", "") != "" for r in rows):
            probs = [float(r["probability"]) for r in rows]
            assert all(math.isfinite(p) and 0 <= p <= 1 for p in probs)
            result.update({"brier": sum((a - p) ** 2 for a, p in zip(truth, probs)) / len(rows),
                           "probability_calibrated": False})
        return result
    errors = [p - a for a, p in zip(truth, pred)]
    result = {"n": len(rows), "mae": sum(abs(e) for e in errors) / len(rows),
              "rmse": math.sqrt(sum(e * e for e in errors) / len(rows)),
              "max_absolute_error": max(abs(e) for e in errors),
              "wape": ratio(sum(abs(e) for e in errors), sum(abs(a) for a in truth)),
              "negative_predictions": sum(p < 0 for p in pred)}
    if all("noon_revenue" in r for r in rows):
        result["below_known_noon_revenue_count"] = sum(float(r["prediction"]) + 1e-9 < float(r["noon_revenue"]) for r in rows)
    return result


def check_host_channel(evidence):
    """Require host-call references; this local check cannot authenticate them."""
    if evidence.get("execution_channel") != "host_mcp":
        raise ValueError("Demo requires the configured host MCP; direct clients are not accepted")
    host = evidence.get("host_mcp")
    if not isinstance(host, dict) or not all(isinstance(host.get(k), str) and host[k].strip()
                                            for k in ("host_name", "connection_name")):
        raise ValueError("Missing host MCP connection provenance")
    calls = host.get("calls")
    if not isinstance(calls, list):
        raise ValueError("Missing actual host call references")
    for stage in ("submit", "status", "result"):
        if not any(isinstance(c, dict) and c.get("stage") == stage
                   and all(isinstance(c.get(k), str) and c[k].strip()
                           for k in ("tool_name", "record_ref")) for c in calls):
            raise ValueError("Missing actual host call reference for " + stage)


def checked_new_result(job, evidence_path, result_path):
    evidence = json.loads(evidence_path.read_text())
    check_host_channel(evidence)
    assert evidence["bundle_id"] == BUNDLE_ID and evidence["task"] == job["name"]
    assert evidence["transport"] == "mcp" and evidence["state"] == "succeeded" and evidence["done"] is True
    assert evidence["in_sample"] is False and evidence.get("task_id")
    assert sha(result_path) == evidence["normalized_predictions_sha256"]
    raw = evidence_path.parent / evidence["raw_result_file"]
    assert raw.is_file() and sha(raw) == evidence["raw_result_sha256"]
    assert not raw.resolve().is_relative_to(ROOT.resolve()), "Results must come from a new external run directory"
    assert not result_path.resolve().is_relative_to(ROOT.resolve())
    expected_inputs = {job[role] for role in ["train", "predict", "history"] if role in job}
    assert set(evidence["input_hashes"]) == expected_inputs, "Only task model inputs may be submitted"
    for role in ["train", "predict", "history"]:
        if role in job:
            assert evidence["input_hashes"][job[role]] == sha(ROOT / job[role]), "Only exact bundled inputs may be evaluated"
    alignment = evidence["alignment"]
    assert alignment["verified"] is True
    assert alignment["method"] in {"returned_row_id", "returned_sample_id", "returned_all_features", "date"}
    normalized = table(result_path)
    verify_raw_values(job, table(raw), normalized, evidence)
    return normalized, evidence


def keyed_predictions(rows, key, expected_keys):
    """Require a complete one-to-one association, never infer it from row count."""
    expected_keys = set(expected_keys)
    result = {row[key]: row for row in rows}
    assert len(rows) == len(result) == len(expected_keys), "Duplicate or missing prediction identifiers"
    assert set(result) == expected_keys, "Prediction identifiers do not match the selected task"
    return result


def same_number(a, b):
    a, b = float(a), float(b)
    return math.isfinite(a) and math.isfinite(b) and a == b


def verify_raw_values(job, raw, normalized, evidence):
    """Reconcile decoded raw CSV with normalized values without trusting order.

    This verifies local values only, not the authenticity of host MCP records.
    Prediction-column names are supplied from the actual current result schema.
    """
    pcol = evidence.get("prediction_column")
    assert isinstance(pcol, str) and pcol, "Specify the actual raw CSV prediction_column"
    assert len(raw) == len(normalized) == job["predict_rows"]
    assert all(pcol in r for r in raw)
    if job["capability"] == "timeseries":
        answers = table(ROOT / job["truth"])
        rp = keyed_predictions(raw, job.get("date_column", "date"), [r["date"] for r in answers])
        np = keyed_predictions(normalized, "date", rp)
    else:
        mapping = table(ROOT / job["mapping"])
        np = keyed_predictions(normalized, "row_id", [r["row_id"] for r in mapping])
        if job["capability"] == "classification":
            idcol = evidence.get("raw_id_column", "sample_id")
            by_id = keyed_predictions(raw, idcol, [r["sample_id"] for r in mapping])
            rp = {r["row_id"]: by_id[r["sample_id"]] for r in mapping}
        else:
            assert evidence.get("prediction_unit") == "revenue_ratio", "Normalize raw revenue ratios; this script restores CNY once"
            inputs = table(ROOT / job["predict"])
            assert len(inputs) == len(mapping)
            rp = {}
            for r in raw:
                candidates = [m for x, m in zip(inputs, mapping)
                              if all(f in r and math.isclose(float(r[f]), float(x[f]), rel_tol=1e-8, abs_tol=1e-8)
                                     for f in job["features"])]
                assert len(candidates) == 1, "Raw regression features must identify exactly one input row"
                key = candidates[0]["row_id"]
                assert key not in rp, "Repeated raw regression result"
                rp[key] = r
            assert set(rp) == set(np)
    for key, r in rp.items():
        assert same_number(r[pcol], np[key]["prediction"]), "Normalized prediction differs from original model output"
        probability = np[key].get("probability", "")
        if probability != "":
            assert job["capability"] == "classification"
            col = evidence.get("probability_column")
            assert col and col in r and evidence.get("probability_positive_label") == 1
            assert same_number(r[col], probability), "Normalized probability differs from raw output"


def tabular_rows(job, normalized):
    """Join local answers and restore the regression unit exactly once."""
    mapping = table(ROOT / job["mapping"])
    answers = {r["sample_id"]: r for r in table(ROOT / job["truth"])}
    predictions = keyed_predictions(normalized, "row_id", [r["row_id"] for r in mapping])
    rows = []
    for row in mapping:
        assert row["role"] == "original", "This bundle has no repeated anchors"
        answer = answers[row["sample_id"]]
        p = predictions[row["row_id"]]
        raw_prediction = float(p["prediction"])
        output = {"sample_id": row["sample_id"], "date": answer["date"], "partition": row["partition"],
                  "store_id": answer["store_id"], "store_name": answer["store_name"],
                  "daily_target": answer["daily_target"], "daily_revenue": answer["daily_revenue"],
                  "noon_revenue": answer["noon_revenue"], "probability": p.get("probability", "")}
        if job["capability"] == "regression":
            assert job["business_unit"] == "CNY" and answer["currency"] == "CNY"
            scale = float(answer[job["scale_column"]])
            assert math.isfinite(scale) and scale > 0
            output.update(actual=answer[job["original_target"]], prediction=raw_prediction * scale,
                          raw_prediction_ratio=raw_prediction, prediction_scale=scale, currency="CNY")
        else:
            output.update(actual=answer[job["target"]], prediction=raw_prediction)
        rows.append(output)
    return rows


def main():
    contract = verify()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", required=True, choices=[j["name"] for j in contract["jobs"]])
    parser.add_argument("--predictions", type=Path, required=True, help="New MCP result normalized CSV: row_id,prediction[,probability], or date,prediction")
    parser.add_argument("--run-evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    assert not args.output.resolve().is_relative_to(ROOT.resolve()), "Write evaluations outside immutable assets"
    if args.output.exists():
        raise FileExistsError("Use a new output path; existing evaluation evidence will not be overwritten")
    job = next(j for j in contract["jobs"] if j["name"] == args.task)
    normalized, evidence = checked_new_result(job, args.run_evidence, args.predictions)
    validate_predictions(normalized, job["capability"] == "classification")
    if job["capability"] in {"classification", "regression"}:
        assert len(normalized) == job["predict_rows"]
        anchor_mismatches = []
        rows = tabular_rows(job, normalized)
        metrics = {part: score([r for r in rows if r["partition"] == part], job["capability"] == "classification")
                   for part in sorted({r["partition"] for r in rows})}
        metrics["by_store"] = [{"store_id": store, **score([r for r in rows if r["partition"] == "test" and r["store_id"] == store], job["capability"] == "classification")}
                               for store in sorted({r["store_id"] for r in rows})]
        metrics["unit"] = "binary_daily_target_met" if job["capability"] == "classification" else "CNY"
    else:
        answers = {r["date"]: r for r in table(ROOT / job["truth"])}
        predictions = keyed_predictions(normalized, "date", answers)
        assert len(normalized) == job["horizon"]
        rows = [{"date": date, "actual": answer[job["target"]], "prediction": predictions[date]["prediction"]} for date, answer in sorted(answers.items())]
        metrics = score(rows, False)
        metrics["unit"] = "cups"
        anchor_mismatches = []
    report = {"bundle_id": BUNDLE_ID, "scope": "bundled_demo_only", "task": args.task,
              "status": "evaluated", "execution_mode": "new_mcp_result",
              "execution": {name: evidence[name] for name in ("transport", "execution_channel", "state", "done", "in_sample")},
              "metrics": metrics, "rows": rows,
              "anchor_mismatches": anchor_mismatches,
              "host_provenance_audit": {
                  "independently_authenticated_by_this_script": False,
                  "meaning": "仅检查宿主通道声明及调用记录引用是否齐全；不能认证这些文本。Agent须核对实际宿主调用，不能自填字段冒充来源证据。"
              },
              "normalization_audit": {
                  "raw_to_normalized_mapping_independently_verified_by_this_script": True,
                  "meaning": "脚本按原始CSV的唯一ID、全部输入特征或日期逐值核对规范化结果；回归规范化保留原始倍率，评分时仅乘该行人民币历史均值还原一次人民币金额，不再乘金额尺度系数。仍不能独立认证远端任务与宿主调用来源。"
              },
              "importance": None, "calibration": None, "network_calls": 0,
              "note": "仅评价当次MCP结果及固定咖啡店教学样例；以实际任务证据为前提，不适用于用户自有数据，不可用预计算或伪造结果替代真实执行。"}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps({"task": args.task, "status": "evaluated", "execution": evidence["transport"], "rows": len(rows)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
