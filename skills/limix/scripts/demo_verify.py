"""Verify/export pinned coffee teaching data. No model execution or results."""
if not __debug__:
    raise RuntimeError("Demo verification requires Python without -O / PYTHONOPTIMIZE")

import argparse
import csv
from datetime import date, datetime, timedelta
import calendar
from collections import defaultdict
import math
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import stat
import zipfile

BUNDLE_ID = "limix-coffee-synthetic-v2-cny-20261209"
EXPECTED_MANIFEST_SHA256 = "677d0481af6a5248165e8e4a8396876d9bf407a57a9e8e766adb7db86bdd63a5"
EXPECTED_CONTRACT_SHA256 = "3d70c41c2f9535a2ba5f23af959b208b6c560d2d02483fa907a12287875a557f"
SKILL_ROOT = Path(__file__).resolve().parents[1]
ROOT = SKILL_ROOT / "assets/demo-v2"
# Narrow exceptions for regular host metadata files. Never exported.
HOST_METADATA_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}


def csv_manifest():
    """Only the original pinned CSV files may be read from the archive."""
    raw = (ROOT / "bundle_manifest.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != EXPECTED_MANIFEST_SHA256:
        raise RuntimeError("Not the pinned demo manifest")
    return {name: meta for name, meta in json.loads(raw)["files"].items()
            if PurePosixPath(name).suffix == ".csv"}


def checked_members(archive, expected):
    infos = archive.infolist()
    names = [info.filename for info in infos]
    if len(names) != len(set(names)) or set(names) != set(expected):
        raise RuntimeError("Archive must contain exactly the pinned CSV files, once each")
    for info in infos:
        name = info.filename
        parts = PurePosixPath(name).parts
        mode = info.external_attr >> 16
        if (info.is_dir() or name.startswith("/") or ".." in parts or "\\" in name
                or stat.S_IFMT(mode) not in {0, stat.S_IFREG} or info.flag_bits & 1):
            raise RuntimeError("Unsupported archive entry: " + name)
        if info.file_size != expected[name]["bytes"]:
            raise RuntimeError("Archive entry size mismatch: " + name)


def data_bytes(path):
    """Read ordinary files or a pinned archived CSV, without extracting assets."""
    path = Path(path).absolute()
    root = ROOT.resolve()
    resolved = path.resolve()
    if path.is_relative_to(ROOT.absolute()) and not resolved.is_relative_to(root):
        raise RuntimeError("Demo path escapes its root")
    if not resolved.is_relative_to(root):
        return path.read_bytes()
    if path.is_symlink() or any(p.is_symlink() for p in path.parents if p.is_relative_to(ROOT.absolute())):
        raise RuntimeError("Symlinks are not allowed in demo data")
    archive_path = ROOT / "data.zip"
    if path.suffix != ".csv" or not archive_path.exists():
        return path.read_bytes()
    if archive_path.is_symlink():
        raise RuntimeError("Demo archive must not be a symlink")
    name = resolved.relative_to(root).as_posix()
    expected = csv_manifest()
    if name not in expected:
        raise RuntimeError("CSV is not in the pinned demo: " + name)
    if path.exists():
        raise RuntimeError("Do not keep both archived and expanded demo CSV files")
    with zipfile.ZipFile(archive_path) as archive:
        checked_members(archive, expected)
        raw = archive.read(name)
    if len(raw) != expected[name]["bytes"] or hashlib.sha256(raw).hexdigest() != expected[name]["sha256"]:
        raise RuntimeError("Archived CSV hash mismatch: " + name)
    return raw


def sha(path):
    return hashlib.sha256(data_bytes(path)).hexdigest()


def table(path):
    with io.StringIO(data_bytes(path).decode("utf-8-sig"), newline="") as f:
        return list(csv.DictReader(f))


def amount(value, places=2):
    return Decimal(str(value)).quantize(Decimal(10) ** -places, rounding=ROUND_HALF_UP)


def close(a, b, tolerance=1e-9):
    a, b = float(a), float(b)
    assert math.isfinite(a) and math.isfinite(b) and abs(a-b) <= tolerance, (a, b)


def partition(day):
    return ("warmup" if day < "2024-01-01" else "train" if day <= "2024-12-31"
            else "validation" if day <= "2025-02-28" else "test")


def verify_daily_sources(contract):
    """Check the synthetic ledger and plans; never generate model predictions."""
    source = contract["source_data"][0]
    daily = table(ROOT / source["path"])
    config = json.loads((ROOT / contract["generation_config"]).read_text())
    assert config["source"] == "fully_synthetic_teaching_data" and config["seed"] == 20261208
    assert config["bundle_id"] == BUNDLE_ID and config["currency"] == "CNY"
    rescaling = config["amount_rescaling"]
    assert rescaling["kind"] == "fixed_synthetic_amount_rescaling"
    assert rescaling["multiplier"] == 7 and rescaling["real_time_exchange_rate"] is False
    assert rescaling["amount_decimal_places"] == 2 and rescaling["historical_mean_decimal_places"] == 12
    multiplier = Decimal(rescaling["multiplier"])
    assert source["role"] == "local_raw" and source["upload_allowed"] is False
    assert len(daily) == source["rows"] == 1542 and len(daily[0]) == source["columns"]
    assert min(r["date"] for r in daily) == source["start"] == "2023-12-04"
    assert max(r["date"] for r in daily) == source["end"] == "2025-04-30"
    assert len({r["sample_id"] for r in daily}) == len(daily)
    raw_by_key = {(r["date"], r["store_id"]): r for r in daily}
    assert len(raw_by_key) == len(daily)
    stores = {str(s["store_id"]): s for s in config["stores"]}
    by_store = defaultdict(list)
    for row in daily:
        day, store = date.fromisoformat(row["date"]), stores[row["store_id"]]
        assert row["sample_id"] == f"syn_{row['date']}_s{row['store_id']}"
        assert row["partition"] == partition(row["date"]) and int(row["weekday"]) == day.weekday()
        assert row["store_name"] == store["store_name"] and row["currency"] == "CNY"
        price = Decimal(row["unit_price"])
        assert price * 100 == store["price_cents"]
        close(row["regular_noon_share"], store["noon_share"])
        quantities = {f: int(row[f]) for f in ["noon_coffee_cups", "booked_afternoon_cups", "afternoon_walkin_cups", "fulfilled_booking_cups", "daily_coffee_cups"]}
        assert all(v >= 0 for v in quantities.values())
        assert quantities["fulfilled_booking_cups"] <= quantities["booked_afternoon_cups"]
        assert quantities["daily_coffee_cups"] == quantities["noon_coffee_cups"] + quantities["afternoon_walkin_cups"] + quantities["fulfilled_booking_cups"]
        for target, qty in [("noon_revenue", "noon_coffee_cups"), ("booked_revenue", "booked_afternoon_cups"), ("daily_revenue", "daily_coffee_cups")]:
            assert Decimal(row[target]) == quantities[qty] * price
        assert int(row["daily_target_met"]) == int(Decimal(row["daily_revenue"]) >= Decimal(row["daily_target"]))
        by_store[row["store_id"]].append(row)
    assert set(by_store) == set(stores)
    for records in by_store.values():
        records.sort(key=lambda r: r["date"])
        start = date.fromisoformat(records[0]["date"])
        assert [r["date"] for r in records] == [(start+timedelta(days=i)).isoformat() for i in range(len(records))]
        for i, row in enumerate(records):
            for field, original, n in [("past7_daily_revenue", "daily_revenue", 7), ("past28_daily_revenue", "daily_revenue", 28), ("past7_noon_revenue", "noon_revenue", 7)]:
                if i < n:
                    assert row[field] == ""
                else:
                    # The frozen generator formatted the original-scale float
                    # mean to 12 places before this version scaled it by seven.
                    # Reproduce those steps exactly, without a loose tolerance
                    # or a second rounding to currency cents.
                    original_mean = sum(float(Decimal(r[original]) / multiplier)
                                        for r in records[i-n:i]) / n
                    expected = Decimal(f"{original_mean:.12f}") * multiplier
                    assert row[field] == format(expected, ".12f"), (field, row[field], expected)
            if i < 7:
                assert row["past7_noon_share"] == ""
            else:
                close(row["past7_noon_share"], sum(float(r["noon_revenue"]) for r in records[i-7:i])/sum(float(r["daily_revenue"]) for r in records[i-7:i]))
    # Recompute each monthly plan using only fixed/calendar parameters. No sampled
    # sales or current-month outcome enters this calculation.
    monthly = table(ROOT / contract["monthly_targets"])
    params = config["parameters"]
    assert len(monthly) == 51 and len({(r["month"], r["store_id"]) for r in monthly}) == 51
    start = date.fromisoformat(config["start"])
    for plan in monthly:
        year, month = map(int, plan["month"].split("-"))
        store = stores[plan["store_id"]]
        si = list(stores).index(plan["store_id"])
        days = [date(year, month, i+1) for i in range(calendar.monthrange(year,month)[1])]
        assert int(plan["planned_open_days"]) == len(days)
        assert plan["setting_time"] == f"{year}-{month:02d}-01 before opening"
        intensity = params["monthly_goal_intensity_cycle"][((year-2024)*12+month-1+si)%3]
        close(plan["goal_intensity"], intensity)
        expected = 0.0
        for day in days:
            angle = 2*math.pi*(day.timetuple().tm_yday-1)/365.25
            baseline = store["base_cups"]*(1+params["annual_season_amplitude"]*math.sin(angle+params["annual_season_phase"]))*(1+params["daily_linear_trend"]*(day-start).days)
            # Keep the original formula's operation order and cent rounding,
            # then scale the committed plans. Reallocating CNY cents would
            # change dimensionless features and break the frozen input data.
            assert store["price_cents"] % int(multiplier) == 0
            original_price_cents = store["price_cents"] // int(multiplier)
            expected += baseline*params["weekday_weights"][day.weekday()]*(1+params["booking_fraction_by_weekday"][day.weekday()]*params["goal_booking_fulfillment_assumption"])*original_price_cents
        original_total_cents = int(amount(expected*intensity, 0))
        total_cents = original_total_cents * int(multiplier)
        assert Decimal(plan["monthly_target"])*100 == total_cents
        weights = [Decimal(str(params["weekday_weights"][day.weekday()])) for day in days]
        ideal = [Decimal(original_total_cents)*w/sum(weights) for w in weights]
        assigned = [int(v) for v in ideal]
        for i in sorted(range(len(days)),key=lambda i:(-(ideal[i]-assigned[i]),i))[:original_total_cents-sum(assigned)]:
            assigned[i] += 1
        assigned = [cents * int(multiplier) for cents in assigned]
        assert sum(assigned) == total_cents
        for day, cents in zip(days, assigned):
            row = raw_by_key.get((day.isoformat(), plan["store_id"]))
            if row is not None:
                assert Decimal(row["daily_target"])*100 == cents
                assert Decimal(row["monthly_target"])*100 == total_cents
    return raw_by_key, by_store


def expected_features(row, capability):
    def ratio(a,b):
        assert float(row[b]) > 0
        return float(row[a])/float(row[b])
    out = {"store_id": float(row["store_id"]), "weekday": float(row["weekday"]),
           "regular_noon_share": float(row["regular_noon_share"]),
           "noon_vs_recent7_noon": ratio("noon_revenue", "past7_noon_revenue"),
           "past7_noon_share": float(row["past7_noon_share"])}
    if capability == "classification":
        out.update(noon_revenue_target_ratio=ratio("noon_revenue","daily_target"),
                   booked_revenue_target_ratio=ratio("booked_revenue","daily_target"),
                   past7_revenue_target_ratio=ratio("past7_daily_revenue","daily_target"))
    else:
        out.update(noon_revenue_to_recent7=ratio("noon_revenue","past7_daily_revenue"),
                   booked_revenue_to_recent7=ratio("booked_revenue","past7_daily_revenue"),
                   past28_revenue_to_recent7=ratio("past28_daily_revenue","past7_daily_revenue"))
    return out


def verify_timeseries(job, history, pred, truth, raw_by_key):
    assert job["horizon"] == job["predict_rows"] == 7
    assert job["explicit_prediction_dates"] and job["require_predict_data_version_id"]
    assert len(history) == job["history_rows"] == 91 >= job["context_size"] + job["horizon"]
    assert job["context_size"] == 84 and len(pred) == len(truth) == 7
    assert all(list(row) == ["date", "coffee_cups"] for row in history + pred + truth)
    cutoff = date.fromisoformat(job["cutoff"])
    assert cutoff.weekday() == 6
    hdates = [(cutoff-timedelta(days=90-i)).isoformat() for i in range(91)]
    future = [(cutoff+timedelta(days=i+1)).isoformat() for i in range(7)]
    assert [r["date"] for r in history] == hdates
    assert [r["date"] for r in pred] == [r["date"] for r in truth] == future
    assert job["history_start"] == hdates[0] and job["prediction_start"] == future[0] and job["prediction_end"] == future[-1]
    assert all(r["coffee_cups"] == "" for r in pred)
    for row in history + truth:
        assert int(row["coffee_cups"]) == int(raw_by_key[(row["date"], str(job["store_id"]))]["daily_coffee_cups"])


def verify():
    assert sha(ROOT / "bundle_manifest.json") == EXPECTED_MANIFEST_SHA256, "Not the pinned demo manifest"
    assert sha(ROOT / "data_contract.json") == EXPECTED_CONTRACT_SHA256, "Not the allowed demo contract"
    manifest = json.loads((ROOT / "bundle_manifest.json").read_text())
    contract = json.loads((ROOT / "data_contract.json").read_text())
    assert manifest["bundle_id"] == contract["bundle_id"] == BUNDLE_ID
    assert contract["runtime_execution"] == "not_started"
    assert contract["data_origin"] == "fully_synthetic_teaching_data"
    assert contract["precomputed_predictions_included"] is False and contract["measured_metrics"] is None
    assert contract["units"] == {"amount": "CNY", "quantity": "cups",
                                 "regression_model_output": "ratio", "regression_business_output": "CNY"}
    allowed_files = {"bundle_manifest.json", *manifest["files"]}
    archive_path = ROOT / "data.zip"
    if archive_path.is_symlink():
        raise RuntimeError("Demo archive must not be a symlink")
    if archive_path.exists():
        expected_csv = csv_manifest()
        with zipfile.ZipFile(archive_path) as archive:
            checked_members(archive, expected_csv)
        if any((ROOT / name).exists() for name in expected_csv):
            raise RuntimeError("Do not keep both archived and expanded demo CSV files")
        allowed_files.add("data.zip")
    for path in ROOT.rglob("*"):
        if path.is_symlink():
            raise RuntimeError("Symlinks are not allowed in the verified demo: " + str(path.relative_to(ROOT)))
        if path.is_dir():
            continue
        name = path.relative_to(ROOT).as_posix()
        if not path.is_file():
            raise RuntimeError("Unsupported filesystem entry in the demo: " + name)
        if name not in allowed_files and path.name not in HOST_METADATA_NAMES:
            raise RuntimeError("Unlisted file is not part of the verified demo: " + name)
    for name, meta in manifest["files"].items():
        path = (ROOT / name).resolve()
        assert path.is_relative_to(ROOT.resolve())
        raw = data_bytes(path)
        assert hashlib.sha256(raw).hexdigest() == meta["sha256"] and len(raw) == meta["bytes"], name
        if path.suffix in {".json", ".html", ".md", ".txt", ".py"}:
            assert not re.search(r"/Users/|/home/|file://|[A-Z]:\\Users\\", path.read_text()), name
    for name, meta in contract["files"].items():
        assert sha(ROOT / name) == meta["sha256"], name
        assert meta["upload_allowed"] is (meta["role"] == "model_input")
        if "LOCAL_ONLY" in name:
            assert meta["upload_allowed"] is False
    raw_by_key, by_store = verify_daily_sources(contract)
    raw_by_sample = {r["sample_id"]: r for r in raw_by_key.values()}
    plan = json.loads((ROOT / contract["test_plan"]).read_text())
    assert plan["bundle_id"] == BUNDLE_ID and plan["measured_metrics"] is None
    assert plan["row_index"]["base"] == 0 and plan["row_index"]["header_counted"] is False
    assert plan["partitions"]["train"]["end"] < plan["partitions"]["test"]["start"]
    train_source = sorted([r for r in raw_by_key.values() if r["partition"] == "train"],key=lambda r:(r["date"],r["store_id"]))
    test_source = sorted([r for r in raw_by_key.values() if r["partition"] == "test"],key=lambda r:(r["date"],r["store_id"]))
    assert len(train_source) == 1098 and len(test_source) == 183
    expected_inputs = set()
    for job in contract["jobs"]:
        if job["capability"] in {"classification", "regression"}:
            kind = job["capability"]
            expected_inputs.update([job["train"],job["predict"]])
            train,pred,mapping,truth = [table(ROOT/job[k]) for k in ["train","predict","mapping","truth"]]
            assert len(train) == job["train_rows"] == 1098
            assert len(pred) == len(mapping) == len(truth) == job["predict_rows"] == job["original_rows"] == job["test_rows"] == 183
            assert job["anchor_rows"] == job["validation_rows"] == 0
            expected_columns = (["sample_id"] if kind == "classification" else []) + job["features"] + [job["target"]]
            assert all(list(row) == expected_columns for row in train+pred)
            assert set(job["features"]) == set(expected_features(train_source[0],kind))
            assert not {"daily_revenue","daily_target_met","daily_revenue_ratio","afternoon_walkin_cups","fulfilled_booking_cups","daily_coffee_cups","sample_id"} & set(job["features"])
            assert all(r[job["target"]] == "" for r in pred)
            for row,original in zip(train,train_source):
                for field,value in expected_features(original,kind).items():
                    close(row[field],value)
                if kind == "classification":
                    assert row["sample_id"] == original["sample_id"] and row[job["target"]] == original[job["target"]]
                else:
                    close(row[job["target"]],float(original["daily_revenue"])/float(original["past7_daily_revenue"]))
            for i,(row,original,m,t) in enumerate(zip(pred,test_source,mapping,truth)):
                assert m == t
                assert m["row_id"] == m["sample_id"] == original["sample_id"]
                assert int(m["prediction_row"]) == int(m["source_original_prediction_row"]) == i and m["role"] == "original"
                assert m["partition"] == "test" and all(m[k] == v for k,v in original.items())
                for field,value in expected_features(original,kind).items():
                    close(row[field],value);close(m["feature_"+field],value)
                if kind == "classification":
                    assert row["sample_id"] == original["sample_id"] and m[job["target"]] == original[job["target"]]
                else:
                    close(m[job["target"]],float(original["daily_revenue"])/float(original["past7_daily_revenue"]))
                    close(m["scale_past7_daily_revenue"],original["past7_daily_revenue"])
            if kind == "classification":
                assert {r[job["target"]] for r in train} == {"0","1"}
                assert len({r["sample_id"] for r in train}) == len(train)
                assert len({r["sample_id"] for r in pred}) == len(pred)
                assert not {r["sample_id"] for r in train} & {r["sample_id"] for r in pred}
            else:
                assert job["output_transform"] == "multiply_prediction_by_scale" and job["original_target"] == "daily_revenue"
                assert job["business_unit"] == "CNY" and job["unit"] == "ratio; restore to CNY before presentation and scoring"
                assert len({tuple(r[f] for f in job["features"]) for r in pred}) == len(pred)
        else:
            assert job["capability"] == "timeseries"
            expected_inputs.update([job["history"],job["predict"]])
            verify_timeseries(job,table(ROOT/job["history"]),table(ROOT/job["predict"]),table(ROOT/job["truth"]),raw_by_key)
        assert contract["files"][job["truth"]]["role"] == "local_truth"
        assert not contract["files"][job["truth"]]["upload_allowed"]
    assert {n for n,m in contract["files"].items() if m["upload_allowed"]} == expected_inputs
    assert len(expected_inputs) == 6 and len(contract["jobs"]) == 3
    assert contract["execution_scope"]["default_demo"] == [j["name"] for j in contract["jobs"]]
    preview = SKILL_ROOT/"assets/demo-preview.csv"
    assert len(table(preview)) == 10 and sha(preview) == contract["preview"]["sha256"]
    for p,r in zip(table(preview),sorted([r for r in raw_by_key.values() if r["partition"] != "warmup"],key=lambda r:(r["date"],r["store_id"]))[:10]):
        assert all(p[k] == r[k] for k in p)
    return contract


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--copy-to", type=Path, help="Export only verified coffee data and plans to an empty new directory")
    args = parser.parse_args()
    contract = verify()
    if args.copy_to:
        dest = args.copy_to.resolve()
        assert not dest.is_relative_to(SKILL_ROOT.resolve()), "Export outside the entire Skill directory"
        assert not dest.exists() or not any(dest.iterdir()), "Destination must be empty"
        # Copy only pinned names, even if another file appears after verification.
        assert sha(ROOT / "bundle_manifest.json") == EXPECTED_MANIFEST_SHA256
        manifest = json.loads((ROOT / "bundle_manifest.json").read_text())
        export_hashes = {name: meta["sha256"] for name, meta in manifest["files"].items()}
        export_hashes["bundle_manifest.json"] = EXPECTED_MANIFEST_SHA256
        for name, expected_sha in sorted(export_hashes.items()):
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data_bytes(ROOT / name))
            if sha(target) != expected_sha:
                raise RuntimeError("Exported file changed during copy: " + name)
        exported_names = {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}
        assert exported_names == set(export_hashes), "Export must contain exactly the pinned whitelist"
    compressed = (ROOT / "data.zip").is_file()
    print(json.dumps({"status": "data_verified", "runtime_execution": "not_started", "bundle_id": BUNDLE_ID,
                      "available_jobs": len(contract["jobs"]), "default_jobs": len(contract["execution_scope"]["default_demo"]),
                      "model_input_files": sum(v["role"] == "model_input" for v in contract["files"].values()),
                      "network_calls": 0, "storage": "lossless_zip" if compressed else "expanded",
                      "ready_for_upload": bool(args.copy_to),
                      "data_directory": str(args.copy_to.resolve()) if args.copy_to else (None if compressed else str(ROOT)),
                      "upload_scope": "Only the selected job's model_input files; never upload the archive, raw data or LOCAL_ONLY files"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
