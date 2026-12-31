---
name: ecom-compliance-ledger
description: 跨境商品页合规预检（越南/印尼/全球违禁词与绝对化宣称）与多平台结算对账单口径归一（CSV/XLSX，源币种容差校验 + 静态汇率换算）。卖家要做上架前文案自查或月度对账时使用。
agent_created: true
---

# Ecom Compliance & Ledger（v1.0.1）

免费安装的 Skill 壳，后端为闭源托管服务（按调用扣积分，所有 Skill 共用同一个积分余额）。

- 调用端点：`POST /v1/listing/clean`（1 积分/次）、`POST /v1/ledger/normalize`（2 积分/次）
- 鉴权：请求头 `X-API-Key: <key>`（环境变量 `ECOM_DATA_API_KEY`）
- 服务地址：环境变量 `ECOM_DATA_API_URL`（默认 `https://ecom-data-skill-api.onrender.com`）
- 幂等：可选请求头 `Idempotency-Key: <key>`，重放返回首次结果且 `billing.duplicate: true`，不重复扣点
- 账户与积分：`/dashboard` 邮箱验证码登录后可查看余额、流水、设置月度上限、吊销 Key

## 触发条件（何时调用本 Skill）

- 用户要在 Shopee / TikTok Shop / Lazada / Tokopedia 等平台上架商品，想先检查文案里有没有违禁/绝对化宣称；
- 用户贴出商品标题/详情 HTML（或给商品链接、HTML 文件），要求“合规检查 / 违禁词检测 / 能不能上架 / 改写前先扫描”；
- 用户给出平台结算账单（CSV / XLSX），要求“对账 / 核对实收 / 算净额 / 转成 USD / 找差异”；
- 关键词：合规预检、违禁词、风险词、绝对化、100%、假货、replica、对账、结算单、payout、commission、退款、VND/IDR 换算。

## 用法一：商品页合规清洗

请求：

```json
POST /v1/listing/clean
{
  "url": "https://example.com/product/123",
  "raw_html_or_text": "<html>…</html>",
  "platform": "shopee",
  "market": "VN"
}
```

- `raw_html_or_text` 与 `url` 二选一；`platform` 默认 `shopee`，`market` 取值 `VN` / `ID`（市场词库严格隔离，另有 `GLOBAL` 通用词库：`replica`、`fake`、`1:1`、`kw`、`miracle`、`cure`、`guaranteed`、`counterfeit`）。
- 数量词豁免：`Bộ 100 cái thìa inox, chính hãng` 这类“数字 + 量词（cái/chiếc/bộ/pcs/set/đôi/件/套/箱）”不触发 `100%` 误报；带显式 `%`/`percent`/`pct`/`phần trăm` 仍会命中。

响应：

```json
{
  "platform": "shopee",
  "market": "VN",
  "title": "…",
  "clean_text": "正文纯文本（已剔除 script/style，最多 2500 字）",
  "risks": [{"term": "chữa khỏi", "reason": "VN compliance risk", "matched_via": "raw"}],
  "risk_level": "high",
  "billing": {"action": "listing_clean", "credits": 1, "balance": 499}
}
```

- `risk_level`：命中任意风险词为 `high`，否则 `low`；`matched_via` 为 `raw`（原文正则）或 `normalized`（去音调/去符号后的规避写法，如 `CHỮA KHỎI`、`tuỵêt đối`、`hàng kw`）。

## 用法二：结算对账单归一

```bash
curl -X POST "$ECOM_DATA_API_URL/v1/ledger/normalize" \
  -H "X-API-Key: $ECOM_DATA_API_KEY" \
  -F "file=@sample_ledger.csv" \
  -F "source_currency=VND" \
  -F "target_currency=USD"
```

- 支持 CSV（自动识别 `,` `;` 制表符 `|` 分隔、UTF-8 BOM）与 XLSX；表头支持英文/越南语/印尼语别名（如 `gross`、`commission`、`shipping`、`refund`、`net`、`Tổng tiền`、`Phí hoa hồng`、`Phí vận chuyển`、`Thực nhận`）。
- 金额支持 `1,250,000.50`（美式）、`1.250.000` / `1.250.000,50`（越南式）、`12,5`、`700.000đ` 等写法；`Tổng cộng` / `Total` 等合计行自动跳过。
- 按**源币种**先校验：`expected = gross − commission − shipping − refund`，`tolerance = max(0.01, abs(gross) × 1e-6)`；`net` 缺失时按公式推导，`net` 不一致时进入 `warnings[]` 并以实际值换算。

响应字段：`rows[]`（换算到目标币种，最多 500 行）、`total_rows`、`returned_rows`、`rows_truncated`、`warnings[]`、`needs_review`、`tolerance_basis`（恒为 `source_currency`）、`source_currency`、`target_currency`、`rate`（`fx_mode: static_v1`）、`truncation_notice`（截断时出现）。
`warnings[]` 项：`{row, order_id, expected, actual, diff, tolerance, currency}`，覆盖全量行。

## CLI

```bash
export ECOM_DATA_API_URL=https://ecom-data-skill-api.onrender.com
# 在终端使用隐藏输入设置密钥，不要写入脚本或命令历史
read -rs ECOM_DATA_API_KEY
export ECOM_DATA_API_KEY

python scripts/ecom_clean.py listing --text "<html><head><title>…</title></head><body>…</body></html>" --market VN
python scripts/ecom_clean.py listing --html-file page.html --market ID --platform tokopedia
python scripts/ecom_clean.py listing --url https://example.com/p/1 --market VN --idempotency-key sku-123-check
python scripts/ecom_clean.py ledger --file sample_ledger.csv --source-currency VND --target-currency USD
```

公共参数：`--api-url`（默认 `$ECOM_DATA_API_URL`）、`--api-key`（默认 `$ECOM_DATA_API_KEY`）、`--timeout`（默认 30 秒）、`--idempotency-key`、`--user`（高级：覆盖 `X-User-Id`，仅调试用）。

## 退出码与处理指引

| 退出码 | 含义 | 处理 |
|---|---|---|
| 0 | 成功，JSON 结果已输出到 stdout | 直接解析使用 |
| 1 | 请求/参数/网络/服务端错误 | 看 stderr 中的 HTTP 状态与 message，修正输入后重试 |
| 2 | 缺少配置（未设置 `ECOM_DATA_API_KEY`） | 引导用户到服务方 `/dashboard` 用邮箱验证码登录获取 Key，再 `export ECOM_DATA_API_KEY=…` |
| 3 | 401 API Key 无效/已吊销 | 检查 Key 是否复制完整或已吊销；重新去 `/dashboard` 获取 |
| 4 | 402 积分不足 / 超出月度上限 | 提示 `required` 与 `balance`，引导充值或调高月度上限后重试 |

## 依赖

仅 Python 3.10+ 标准库（`scripts/ecom_client.py` 为内置共享客户端，随包分发，无需 `pip install`）。

默认线上服务：https://ecom-data-skill-api.onrender.com，在 /dashboard 获取账户 Key。实际运行前确认仅发送已获授权的脱敏数据，勿将密钥写入聊天、参数、日志或仓库。
