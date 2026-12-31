#!/usr/bin/env python3
"""ecom-compliance-ledger CLI: clean a listing or normalize a settlement ledger.

Environment:
    ECOM_DATA_API_URL   base url of the service (default https://ecom-data-skill-api.onrender.com)
    ECOM_DATA_API_KEY   X-API-Key value (required)

Usage:
    ecom_clean.py listing --text "<html>...</html>" --market VN
    ecom_clean.py listing --html-file page.html --market VN --platform shopee
    ecom_clean.py listing --url https://example.com/p/1 --market ID
    ecom_clean.py ledger --file sample_ledger.csv --source-currency VND --target-currency USD

Exit codes: 0 ok | 1 request/runtime error | 2 missing config/key | 3 invalid key (401)
            4 insufficient credits / over monthly cap (402)
"""
import argparse
import json
import os
import pathlib
import sys


def _load_client():
    """Import the shared client: next to this script in a built package, or from the repo tree."""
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

DEFAULT_BASE_URL = "https://ecom-data-skill-api.onrender.com"

MISSING_KEY_HINT = """[ecom-clean] ECOM_DATA_API_KEY is not set.
  1) 获取 Key：打开 <ECOM_DATA_API_URL>/dashboard，用邮箱验证码登录后即可看到 API Key（新用户每月有免费额度）。
  2) 配置环境变量后重试：
       export ECOM_DATA_API_URL={base}
       export ECOM_DATA_API_KEY=<your key>
"""

INSUFFICIENT_HINT = """[ecom-clean] 402 {error} (action={action}, required={required}, balance={balance}).
  -> 积分不足或超出月度上限：请到 <ECOM_DATA_API_URL>/dashboard 查看余额/充值/调高上限，或确认当前 Key 对应的账号是否正确。
"""


def _err(msg: str, code: int) -> int:
    sys.stderr.write(msg if msg.endswith("\n") else msg + "\n")
    return code


def _print_json(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _extra_headers(args) -> dict:
    h = {}
    if getattr(args, "user", None):
        h["X-User-Id"] = args.user
    return h


def _map_api_error(e: ApiError) -> int:
    if e.status_code == 401:
        return _err("[ecom-clean] 401 invalid API key: check ECOM_DATA_API_KEY.", 3)
    if e.status_code == 402:
        d = e.detail()
        sys.stderr.write(
            INSUFFICIENT_HINT.format(
                error=d.get("error", "insufficient_credits"),
                action=d.get("action", "?"),
                required=d.get("required", "?"),
                balance=d.get("balance", d.get("month_spend", "?")),
            )
        )
        return 4
    return _err(f"[ecom-clean] {e}", 1)


def cmd_listing(args) -> int:
    payload = {"platform": args.platform, "market": args.market}
    if args.text is not None:
        payload["raw_html_or_text"] = args.text
    elif args.html_file:
        p = pathlib.Path(args.html_file)
        if not p.exists():
            return _err(f"[ecom-clean] html file not found: {p}", 1)
        payload["raw_html_or_text"] = p.read_text(encoding="utf-8", errors="ignore")
    elif args.url:
        payload["url"] = args.url
    else:
        return _err("[ecom-clean] listing needs one of --text / --html-file / --url", 1)

    try:
        data = ecom_client.post_json(
            f"{args.base_url}/v1/listing/clean",
            args.api_key,
            payload,
            idempotency_key=args.idempotency_key or None,
            timeout=args.timeout,
            extra_headers=_extra_headers(args),
        )
    except ApiError as e:
        return _map_api_error(e)
    _print_json(data)
    return 0


def cmd_ledger(args) -> int:
    p = pathlib.Path(args.file)
    if not p.exists():
        return _err(f"[ecom-clean] ledger file not found: {p}", 1)
    fields = {"source_currency": args.source_currency, "target_currency": args.target_currency}
    try:
        data = ecom_client.post_multipart(
            f"{args.base_url}/v1/ledger/normalize",
            args.api_key,
            fields=fields,
            file_field="file",
            filename=p.name,
            file_bytes=p.read_bytes(),
            content_type="application/octet-stream",
            idempotency_key=args.idempotency_key or None,
            timeout=args.timeout,
            extra_headers=_extra_headers(args),
        )
    except ApiError as e:
        return _map_api_error(e)
    _print_json(data)
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="ecom_clean.py", description="ecom-compliance-ledger CLI (listing clean / ledger normalize)")
    ap.add_argument("--api-url", default=os.getenv("ECOM_DATA_API_URL", DEFAULT_BASE_URL), help="default: $ECOM_DATA_API_URL or https://ecom-data-skill-api.onrender.com")
    ap.add_argument("--api-key", default=os.getenv("ECOM_DATA_API_KEY", ""), help="default: $ECOM_DATA_API_KEY")
    ap.add_argument("--timeout", type=float, default=30.0)
    sub = ap.add_subparsers(dest="command", required=True)

    def add_common(p):
        p.add_argument("--user", default=os.getenv("ECOM_DATA_USER", ""), help="optional X-User-Id override (debug only)")
        p.add_argument("--idempotency-key", default="", help="Idempotency-Key header (replay is never charged twice)")
        # accept the global connection flags after the subcommand too (SUPPRESS keeps the top-level value)
        p.add_argument("--api-url", default=argparse.SUPPRESS, help="same as the global --api-url")
        p.add_argument("--api-key", default=argparse.SUPPRESS, help="same as the global --api-key")
        p.add_argument("--timeout", type=float, default=argparse.SUPPRESS, help="same as the global --timeout")

    lp = sub.add_parser("listing", help="clean a listing and run compliance pre-check")
    src = lp.add_mutually_exclusive_group()
    src.add_argument("--text", help="raw html or text")
    src.add_argument("--html-file", help="path to an html/text file")
    src.add_argument("--url", help="product url to fetch server-side")
    lp.add_argument("--market", default="VN")
    lp.add_argument("--platform", default="shopee")
    add_common(lp)
    lp.set_defaults(func=cmd_listing)

    gp = sub.add_parser("ledger", help="normalize a settlement CSV/XLSX ledger")
    gp.add_argument("--file", required=True)
    gp.add_argument("--source-currency", default="VND")
    gp.add_argument("--target-currency", default="USD")
    add_common(gp)
    gp.set_defaults(func=cmd_ledger)
    return ap


def main(argv=None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    args.base_url = (args.api_url or DEFAULT_BASE_URL).rstrip("/")
    args.api_key = (args.api_key or "").strip()
    if not args.api_key:
        return _err(MISSING_KEY_HINT.format(base=args.base_url), 2)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
