#!/usr/bin/env python3
"""ecom-profit-calc CLI: batch SKU profit / margin / breakeven calculation.

Reads a CSV or JSON cost sheet, normalizes it, splits it into batches of <= 50 items and calls
``POST /v1/profit/calc`` with one idempotency key per batch (``<BASE>:b1``, ``<BASE>:b2``, ...).

Environment:
    ECOM_DATA_API_URL   base url of the service (default https://ecom-data-skill-api.onrender.com)
    ECOM_DATA_API_KEY   X-API-Key value (required unless --dry-run)

Exit codes: 0 ok | 1 input/request/runtime error | 2 missing config/key | 3 invalid key (401)
            4 insufficient credits / over monthly cap (402)
"""
import argparse
import csv
import hashlib
import io
import json
import math
import os
import pathlib
import re
import sys

DEFAULT_BASE_URL = "https://ecom-data-skill-api.onrender.com"
MAX_BATCH = 50

ALIASES = {
    "sku": "sku", "code": "sku", "product_id": "sku", "id": "sku",
    "price": "price", "sale_price": "price", "selling_price": "price", "售价": "price",
    "cost": "cost", "cost_price": "cost", "unit_cost": "cost", "成本": "cost",
    "shipping_fee": "shipping_fee", "shipping": "shipping_fee", "freight": "shipping_fee", "运费": "shipping_fee",
    "commission_rate": "commission_rate", "commission": "commission_rate", "platform_fee_rate": "commission_rate", "佣金率": "commission_rate",
    "payment_fee_rate": "payment_fee_rate", "payment_rate": "payment_fee_rate", "支付手续费率": "payment_fee_rate",
    "ad_cost": "ad_cost", "ad": "ad_cost", "ads": "ad_cost", "ad_spend": "ad_cost", "广告费": "ad_cost",
    "other_cost": "other_cost", "other": "other_cost", "其他成本": "other_cost",
    "packaging_cost": "packaging_cost", "包装费": "packaging_cost", "包材费": "packaging_cost",
    "target_net_margin": "target_net_margin", "目标净利率": "target_net_margin",
    "quantity": "quantity", "qty": "quantity", "count": "quantity", "数量": "quantity",
}
MONEY_FIELDS = ("price", "cost", "shipping_fee", "ad_cost", "packaging_cost", "other_cost")
RATE_FIELDS = ("commission_rate", "payment_fee_rate")

MISSING_KEY_HINT = """[ecom-profit] ECOM_DATA_API_KEY is not set.
  1) 获取 Key：打开 <ECOM_DATA_API_URL>/dashboard，用邮箱验证码登录后即可看到 API Key（新用户每月有免费额度）。
  2) 配置环境变量后重试：
       export ECOM_DATA_API_URL={base}
       export ECOM_DATA_API_KEY=<your key>
"""

EXIT_HINTS = {
    3: "[ecom-profit] 401 invalid API key: check ECOM_DATA_API_KEY (or the key has been revoked).",
    4: "[ecom-profit] 402 insufficient credits / monthly cap reached. See stderr payload for required & balance; top up in the dashboard.",
}


def _load_client():
    here = pathlib.Path(__file__).resolve().parent
    candidates = [here]
    if len(here.parents) >= 3:
        candidates.append(here.parents[2] / "packages" / "shared-client")
    for cand in candidates:
        if (cand / "ecom_client.py").exists():
            if str(cand) not in sys.path:
                sys.path.insert(0, str(cand))
            break
    import ecom_client  # noqa: E402

    return ecom_client


ecom_client = _load_client()
ApiError = ecom_client.ApiError


def _err(msg: str, code: int) -> int:
    sys.stderr.write(msg if msg.endswith("\n") else msg + "\n")
    return code


def _print_json(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _num(raw, field="value"):
    """Locale-tolerant number: 1,250,000.50 / 1.250.000,50 / 12,5 / 700.000đ."""
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise ValueError(f"invalid {field}")
    if isinstance(raw, (int, float)):
        if not math.isfinite(raw):
            raise ValueError(f"non-finite {field}")
        return float(raw)
    s = str(raw).strip()
    if not s:
        return None
    if field in RATE_FIELDS or field == "target_net_margin":
        percent = s.endswith("%")
        rate = float(s.removesuffix("%").strip().replace(",", "."))
        if not math.isfinite(rate) or rate < 0 or rate > 100:
            raise ValueError(f"invalid {field}")
        return rate / 100 if percent else rate
    neg = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = re.sub(r"(?i)^(?:USD|VND|IDR|CNY|EUR|Rp|[$¥€₫])\s*|\s*(?:USD|VND|IDR|CNY|EUR|[đ₫$¥€])$", "", s)
    s = s.replace(" ", "").replace("\u00a0", "")
    if neg:
        s = s[1:-1] if s.startswith("(") else s[1:]
    if not re.fullmatch(r"[0-9]+(?:[.,][0-9]+)*", s):
        raise ValueError(f"invalid {field}")
    if "." in s and "," in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        if re.fullmatch(r"\d{1,3}(,\d{3})+", s):
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".")
    elif "." in s:
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
            s = s.replace(".", "")
    try:
        v = float(s)
    except ValueError as e:
        raise ValueError(f"cannot parse number {raw!r} for {field}") from e
    return -v if neg else v


def _sniff_delimiter(text: str) -> str:
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    counts = {d: first.count(d) for d in (",", ";", "\t")}
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else ","


def load_items(path: pathlib.Path):
    raw = path.read_bytes()
    if not raw:
        raise ValueError("input file is empty")
    text = raw.decode("utf-8-sig", "strict")
    suffix = path.suffix.lower()
    if suffix == ".json" or text.lstrip().startswith(("[", "{")):
        data = json.loads(text)
        meta = data if isinstance(data, dict) else {}
        items = meta.pop("items", None) if isinstance(data, dict) else data
        if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
            raise ValueError("JSON input must be a list of objects or {\"items\": [...]}")
        if meta.keys() - {"market", "channel", "source_currency", "target_currency", "currency", "fx_rate", "target_net_margin"}:
            raise ValueError("unexpected fields outside items")
        if "target_currency" in meta and "currency" in meta and meta["currency"] != meta["target_currency"]:
            raise ValueError("currency and target_currency disagree")
        return items, meta
    reader = csv.DictReader(io.StringIO(text), delimiter=_sniff_delimiter(text))
    rows = []
    for r in reader:
        if not any((v or "").strip() for v in r.values() if isinstance(v, str)):
            continue
        if None in r:
            raise ValueError("extra CSV cells: quote monetary amounts containing commas")
        rows.append(dict(r))
    return rows, {}


def _rate(value, field):
    n = _num(value, field) or 0.0
    if not 0 <= n <= 100:
        raise ValueError(f"invalid {field}")
    return round(n / 100 if n > 1 else n, 12)


def normalize_item(raw: dict, target: float, idx: int) -> dict:
    mapped = {}
    for k, v in raw.items():
        if k is None:
            continue
        key = str(k).strip().lower().replace(" ", "_")
        canon = ALIASES.get(key)
        if canon and canon not in mapped:
            mapped[canon] = v
    sku = mapped.get("sku")
    sku = "" if sku is None else str(sku).strip()
    if not sku:
        raise ValueError(f"row {idx}: missing sku")
    try:
        price = _num(mapped.get("price"), "price")
        cost = _num(mapped.get("cost"), "cost")
    except ValueError as e:
        raise ValueError(f"row {idx} ({sku}): {e}") from e
    if price is None or cost is None:
        raise ValueError(f"row {idx} ({sku}): price and cost are required")
    # Send all money in source units: conversion happens once in the API.
    item = {"sku": sku, "price": price, "cost": cost}
    for f in MONEY_FIELDS[2:]:
        item[f] = _num(mapped.get(f), f) or 0.0
    if price <= 0 or any(not 0 <= item[f] <= 10**15 for f in MONEY_FIELDS):
        raise ValueError(f"row {idx}: invalid price or cost")
    for f in RATE_FIELDS:
        item[f] = _rate(mapped.get(f), f)
    if mapped.get("target_net_margin") not in (None, ""):
        item["target_net_margin"] = _rate(mapped["target_net_margin"], "target_net_margin")
    if sum(item[f] for f in RATE_FIELDS) + item.get("target_net_margin", target) >= 1:
        raise ValueError(f"row {idx}: fees and margin must sum to less than one")
    q = _num(mapped.get("quantity"), "quantity")
    if q is not None and (not q.is_integer() or not 1 <= q <= 1_000_000):
        raise ValueError(f"row {idx}: invalid quantity")
    item["quantity"] = int(q) if q is not None else 1
    return item


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="ecom_profit.py", description="ecom-profit-calc CLI (batch profit / margin / breakeven)")
    ap.add_argument("--input", required=True, help="CSV or JSON cost sheet")
    ap.add_argument("--market", help="market, e.g. VN (default GLOBAL)")
    ap.add_argument("--channel", help="sales channel, e.g. shopee (default other)")
    ap.add_argument("--fx-rate", type=float, help="source units per target unit; converted once by the API")
    ap.add_argument("--source-currency", help="three-letter source code, e.g. VND")
    ap.add_argument("--target-currency", "--currency", help="target currency (default USD)")
    ap.add_argument("--target-net-margin", help="target margin, e.g. 0.2 or 20%%")
    ap.add_argument("--batch-size", type=int, default=MAX_BATCH, help=f"items per request (default/max {MAX_BATCH})")
    ap.add_argument("--idempotency-key", default="", help="base key; batch i is sent as <BASE>:b{i} (default auto from file hash)")
    ap.add_argument("--dry-run", action="store_true", help="print the batches that would be sent, without calling the API")
    ap.add_argument("--api-url", default=os.getenv("ECOM_DATA_API_URL", DEFAULT_BASE_URL))
    ap.add_argument("--api-key", default=os.getenv("ECOM_DATA_API_KEY", ""))
    ap.add_argument("--timeout", type=float, default=30.0)
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    base_url = (args.api_url or DEFAULT_BASE_URL).rstrip("/")
    api_key = (args.api_key or "").strip()
    if args.batch_size < 1 or args.batch_size > MAX_BATCH:
        return _err(f"[ecom-profit] --batch-size must be between 1 and {MAX_BATCH}", 1)

    path = pathlib.Path(args.input)
    if not path.exists():
        return _err(f"[ecom-profit] input file not found: {path}", 1)
    try:
        rows, meta = load_items(path)

        def option(name, default=None):
            arg = getattr(args, name)
            return arg if arg is not None else meta.get(name, default)

        fx = option("fx_rate")
        src = option("source_currency")
        tgt = option("target_currency", meta.get("currency", "USD"))
        if not isinstance(tgt, str) or not re.fullmatch("[A-Za-z]{3}", tgt):
            raise ValueError("expected a three-letter target currency")
        if src is not None and (not isinstance(src, str) or not re.fullmatch("[A-Za-z]{3}", src)):
            raise ValueError("expected a three-letter source currency")
        if src and src.upper() != tgt.upper() and fx is None:
            raise ValueError("cross-currency inputs require --fx-rate")
        if isinstance(fx, bool):
            raise ValueError("invalid fx_rate")
        fx = float(fx) if fx is not None else 1.0
        if not 0 < fx <= 10**15 or (src and src.upper() == tgt.upper() and fx != 1):
            raise ValueError("invalid fx_rate for this currency pair")
        margin = _rate(option("target_net_margin", 0), "target_net_margin")
        context = {"market": option("market", "GLOBAL"), "channel": option("channel", "other"),
                   "source_currency": src.upper() if src else (tgt.upper() if fx == 1 else None),
                   "target_currency": tgt.upper(), "fx_rate": fx, "target_net_margin": margin}
        items = [normalize_item(r, margin, i + 1) for i, r in enumerate(rows)]
        if not items:
            raise ValueError("input has no data rows")
        identity = json.dumps([context, args.batch_size, items], sort_keys=True, allow_nan=False).encode()
    except (OSError, ValueError, OverflowError, TypeError, csv.Error) as e:
        return _err(f"[ecom-profit] invalid input: {e}", 1)

    base_key = (args.idempotency_key or "").strip() or ("profit-" + hashlib.sha256(identity).hexdigest()[:24])
    batches = [{**context, "items": items[i:i + args.batch_size]} for i in range(0, len(items), args.batch_size)]

    if args.dry_run:
        _print_json(
            {
                "ok": True,
                "dry_run": True,
                "input": str(path),
                "total_items": len(items),
                "batch_size": args.batch_size,
                "batches": len(batches),
                "requests": [
                    {"batch": i + 1, "idempotency_key": f"{base_key}:b{i + 1}", "payload": b}
                    for i, b in enumerate(batches)
                ],
            }
        )
        return 0

    if not api_key:
        return _err(MISSING_KEY_HINT.format(base=base_url), 2)

    out_items, summaries, billings = [], [], []
    for i, batch in enumerate(batches):
        idem = f"{base_key}:b{i + 1}"
        try:
            resp = ecom_client.post_json(
                f"{base_url}/v1/profit/calc",
                api_key,
                batch,
                idempotency_key=idem,
                timeout=args.timeout,
            )
        except ApiError as e:
            code = 3 if e.status_code == 401 else 4 if e.status_code == 402 else 1
            _print_json(
                {
                    "ok": False,
                    "failed_batch": i + 1,
                    "total_batches": len(batches),
                    "idempotency_key": idem,
                    "status_code": e.status_code,
                    "error": e.message,
                    "completed_batches": i,
                    "completed_items": len(out_items),
                    "items": out_items,
                    "summaries": summaries,
                }
            )
            hint = EXIT_HINTS.get(code, "")
            if e.status_code == 402:
                details = e.detail()
                hint += f" required={details.get('required', '?')} balance={details.get('balance', '?')}"
            sys.stderr.write((hint or f"[ecom-profit] batch {i + 1}: {e}") + "\n")
            return code
        if not isinstance(resp, dict) or not isinstance(resp.get("items"), list) or len(resp["items"]) != len(batch["items"]):
            return _err(f"[ecom-profit] invalid or incomplete response for batch {i + 1}", 1)
        out_items.extend(resp.get("items") or [])
        if isinstance(resp.get("summary"), dict):
            summaries.append(resp["summary"])
        if isinstance(resp.get("billing"), dict):
            billings.append(resp["billing"])

    _print_json(
        {
            "ok": True,
            "input": str(path),
            "total_items": len(items),
            "batch_size": args.batch_size,
            "batches": len(batches),
            "items": out_items,
            "summaries": summaries,
            "billing": billings,
        }
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
