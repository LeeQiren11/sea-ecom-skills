---
name: ecom-profit-calc
description: 卖家需要评估 SKU 盈亏、毛利、净利率、ROI、保本价或反推目标售价时，按 CSV 或 JSON 批量计算。支持币种转换、包装成本和 50 条分批重试。
agent_created: true
---

# SKU 利润测算 · 1.0.1

Python 3.10+ 标准库，API 1.15.0+。免费安装；`POST /v1/profit/calc` 每 1–50 条计 1 点，与其他 Skill 共用余额。先核对币种、汇率方向、佣金及运费是否已分摊到单件。仅发送所需商品数据，不上传客户资料。用环境变量配置 `ECOM_DATA_API_URL` 和 `ECOM_DATA_API_KEY`；从服务的 `/dashboard` 获取 Key，不要输出密钥。

## 输入与命令

UTF-8 CSV 支持逗号、分号或制表符。示例金额为越南盾：

```csv
sku,price,cost,shipping_fee,packaging_cost,commission_rate,payment_fee_rate,ad_cost,other_cost,quantity
TEE-A,254000,101600,7620,2540,0.08,0.02,5080,10160,2
TEE-B,127000,127000,10000,1000,5,2,0,0,1
```

```bash
python3 scripts/ecom_profit.py --input skus.csv --market VN --channel shopee --source-currency VND --target-currency USD --fx-rate 25400 --target-net-margin 0.20 --idempotency-key profit-dec-v1
python3 scripts/ecom_profit.py --input items.json --dry-run
```

JSON 文件可用商品数组或完整请求，命令行参数优先。`--currency` 是 `--target-currency` 的兼容别名。`--dry-run` 只预览，不扣点。请求示例：

```json
{"market":"VN","channel":"shopee","source_currency":"VND","target_currency":"USD","fx_rate":25400,"target_net_margin":0.2,"items":[{"sku":"TEE-A","price":254000,"cost":101600,"shipping_fee":7620,"packaging_cost":2540,"commission_rate":0.08,"payment_fee_rate":0.02,"ad_cost":5080,"other_cost":10160,"quantity":2}]}
```

- `sku`、正数单价 `price`、非负单件成本 `cost` 必填。`quantity` 默认为 1，须为正整数。其他单件费用、费率、目标净利率默认为 0，包装和其他成本分开计。CLI 将 `5` 或 `5%` 转成 `0.05`；直接调用 API 请用小数。商品行可覆盖批次 `target_net_margin`；两项费率加目标净利率须小于 1。
- `fx_rate` 是 1 单位目标币可兑换的源币数量。跨币种必须指定正汇率，同币种用 1。CLI 上传原始金额，服务端只除一次汇率。仅提供 `--fx-rate` 时不猜源币种。汇率由用户提供，并非实时行情。
- 设 F 为单件进货、物流、包装、广告、其他成本之和，R 为平台佣金率与支付费率之和。净利为 `(price × (1 − R) − F) × quantity / fx_rate`，保本价为 `F / (1 − R) / fx_rate`，目标售价为 `F / (1 − R − target_net_margin) / fx_rate`。`margin` 为净利/收入，`roi` 为净利/不含广告费的总成本，分母为 0 时返回 null。
- `items` 返回 `revenue`、`total_cost`、`gross_profit`、`profit`、`margin`、`roi`、`breakeven_price`、`target_price`、`below_target` 和 `negative_profit`。`summary.negative_items` 列出亏损 SKU，CLI 将各批汇总、扣点分别放入 `summaries` 和 `billing`。上例 TEE-A 收入 20 USD、成本 12、净利 8、净利率 40%。先报告亏损和低于目标的 SKU，再列保本价和目标售价。

## 批次与失败处理

`--batch-size` 默认 50，范围 1–50。`--idempotency-key BASE` 按 `BASE:b{i}` 拆分（从 `:b1` 开始）；默认按输入与参数生成。超时重试时保持原数据、顺序、批大小和 BASE 不变。已成功批次返回 `duplicate=true`，不再扣点；内容变化需新键。遇到失败停止后续请求，核对 `failed_batch` 和 `completed_items`。

| 退出码 | 处理 |
|---|---|
| 0 | 读取 JSON；离线预览不是利润计算结果 |
| 1 | 检查输入、连接和错误类型；400 为验参失败，409 为同键不同批次 |
| 2 | 缺少配置，设置服务地址和凭据后再试 |
| 3 | 401，检查 Key 或重新获取 |
| 4 | 402，查积分与月度上限，补足余额或提高上限后沿用原键重试，避免循环调用 |

默认线上服务：https://ecom-data-skill-api.onrender.com，在 /dashboard 获取账户 Key。实际运行前确认仅发送已获授权的脱敏数据，勿将密钥写入聊天、参数、日志或仓库。
