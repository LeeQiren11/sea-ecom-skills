#!/usr/bin/env python3
"""ecom-promo-guard: campaign discount-stacking loss guard.

POST 1–50 plans to /v1/promo/audit. Use --dry-run for offline payload inspection.

Environment:
    ECOM_DATA_API_URL   base url of the service (default https://ecom-data-skill-api.onrender.com)
    ECOM_DATA_API_KEY   X-API-Key value (required unless --dry-run)

Exit codes: 0 ok | 1 input/request/runtime error | 2 missing config/key | 3 invalid key (401)
            4 insufficient credits / over monthly cap (402)
"""
import argparse
import hashlib
import json
import os
import pathlib
import sys

DEFAULT_BASE_URL = "https://ecom-data-skill-api.onrender.com"
ENDPOINT = "/v1/promo/audit"

MISSING_KEY_HINT = """[ecom-promo-guard] ECOM_DATA_API_KEY is not set.
  1) 获取 Key：打开 <ECOM_DATA_API_URL>/dashboard，用邮箱验证码登录后即可看到 API Key（新用户每月有免费额度）。
  2) 配置环境变量后重试：
       export ECOM_DATA_API_URL={base}
       export ECOM_DATA_API_KEY=<your key>
"""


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


def load_plans(path: pathlib.Path):
    raw = path.read_bytes()
    if not raw:
        raise ValueError("input file is empty")
    data = json.loads(raw.decode("utf-8-sig"))
    json.dumps(data, allow_nan=False)
    currency = "USD"
    if isinstance(data, list):
        plans = data
    elif isinstance(data, dict) and isinstance(data.get("plans"), list):
        if data.keys() - {"currency", "plans"}:
            raise ValueError("unexpected fields outside plans")
        plans = data["plans"]
        currency = str(data.get("currency") or "USD").upper()
    elif isinstance(data, dict):
        currency = str(data.pop("currency", "USD")).upper()
        plans = [data]
    else:
        raise ValueError("JSON input must be a plan object, a plan array, or {\"currency\",\"plans\":[...]}")
    if not 1 <= len(plans) <= 50:
        raise ValueError("expected 1–50 plans in a single request")
    for i, p in enumerate(plans):
        if not isinstance(p, dict) or not str(p.get("sku") or "").strip():
            raise ValueError(f"plan {i + 1}: missing sku")
        if p.get("price") is None or p.get("cost") is None:
            raise ValueError(f"plan {i + 1} ({p.get('sku')}): price and cost are required")
    return currency, plans, raw


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="ecom_promo_guard.py", description="Audit a batch of up to 50 promotional plans (API 1.15+)")
    ap.add_argument("--input", required=True, help="JSON file: one plan, an array of plans, or {currency, plans[]}")
    ap.add_argument("--idempotency-key", default="", help="Idempotency-Key header (replay is never charged twice)")
    ap.add_argument("--dry-run", action="store_true", help="validate input and print the request payload without calling the API")
    ap.add_argument("--api-url", default=os.getenv("ECOM_DATA_API_URL", DEFAULT_BASE_URL))
    ap.add_argument("--api-key", default=os.getenv("ECOM_DATA_API_KEY", ""))
    ap.add_argument("--timeout", type=float, default=30.0)
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    base_url = (args.api_url or DEFAULT_BASE_URL).rstrip("/")
    api_key = (args.api_key or "").strip()

    path = pathlib.Path(args.input)
    if not path.exists():
        return _err(f"[ecom-promo-guard] input file not found: {path}", 1)
    try:
        currency, plans, raw = load_plans(path)
    except (OSError, ValueError, OverflowError) as e:
        return _err(f"[ecom-promo-guard] invalid input: {e}", 1)

    payload = {"currency": currency, "plans": plans}
    idem = (args.idempotency_key or "").strip() or ("promo-" + hashlib.sha256(raw).hexdigest()[:16])

    if args.dry_run:
        _print_json({"ok": True, "dry_run": True, "input": str(path), "endpoint": ENDPOINT, "idempotency_key": idem, "payload": payload})
        return 0

    if not api_key:
        return _err(MISSING_KEY_HINT.format(base=base_url), 2)

    try:
        resp = ecom_client.post_json(
            f"{base_url}{ENDPOINT}",
            api_key,
            payload,
            idempotency_key=idem,
            timeout=args.timeout,
        )
    except ApiError as e:
        if e.status_code == 401:
            _err("[ecom-promo-guard] 401 invalid API key: check ECOM_DATA_API_KEY.", 0)
            return 3
        if e.status_code == 402:
            d = e.detail()
            _err(
                f"[ecom-promo-guard] 402 {d.get('error', 'insufficient_credits')} (required={d.get('required', '?')}, balance={d.get('balance', d.get('month_spend', '?'))}). "
                "Top up or raise the monthly cap in the dashboard.",
                0,
            )
            return 4
        return _err(f"[ecom-promo-guard] {e}", 1)

    if not isinstance(resp, dict) or not isinstance(resp.get("plans"), list) or len(resp["plans"]) != len(plans):
        return _err("[ecom-promo-guard] invalid or incomplete API response", 1)
    _print_json(resp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
