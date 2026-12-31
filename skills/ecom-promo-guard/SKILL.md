---
name: ecom-promo-guard
description: 卖家报名大促、设置商品折扣、店铺券、平台券、满减或达人佣金时，测算叠加后买家到手价、商家净回款、订单盈亏和保本券额，找出亏损 SKU。
agent_created: true
---

# 大促防亏检查 · 1.0.1

需要 Python 3.10+、API 1.15.0+。免费安装，`POST /v1/promo/audit` 每批 1 点，1–50 个方案，与其他 Skill 共用余额。未明确币种、成本或补贴承担方时先确认；这是卖家承担优惠的保守估算，不代表平台结算承诺。

## 运行

从服务的 `/dashboard` 获取 Key，通过环境变量配置 `ECOM_DATA_API_URL` 和 `ECOM_DATA_API_KEY`。不要把密钥写入文件、聊天或命令行。仅发送测算字段，不上传客户资料。从当前 Skill 目录运行：

```bash
python3 scripts/ecom_promo_guard.py --input promo_plan.json --dry-run
python3 scripts/ecom_promo_guard.py --input promo_plan.json --idempotency-key sale-dec-v1
```

支持单个 JSON 方案、方案数组（默认 USD），或以下完整请求。`--dry-run` 预览请求体且不扣点，完整业务校验由 API 执行。

```json
{
  "currency":"USD",
  "plans":[{
    "sku":"P1", "price":100, "cost":60, "shipping_fee":1, "quantity":1,
    "product_discount_rate":0.10, "platform_fee_rate":0.05, "payment_fee_rate":0.03,
    "coupons":[
      {"scope":"shop","type":"fixed","value":10,"threshold":90,"stackable":true},
      {"scope":"platform","type":"percent","value":0.10,"max_discount":5}
    ],
    "full_reduction":[{"threshold":75,"reduce":5},{"threshold":90,"reduce":10}],
    "affiliate":{"commission_rate":0.10,"bonus_rate":0.02},
    "target_net_margin":0.10, "budget_cap":50
  }]
}
```

## 计算口径和输出

1. 单价 `price` 必须大于 0，单件成本 `cost` 非负，`sku` 必填；`quantity` 为正整数，默认 1。单件 `packaging_cost`、`shipping_fee`、`ad_cost`、`other_cost` 默认 0。费率 0.10 或 10 均为 10%，1 表示 100%，平台、支付、达人佣金和奖励之和须低于 100%。
2. 原价乘数量再扣商品折扣。用券、满减门槛和比例券以折后小计为基准。满减选满足条件的最高门槛（同档取最大减额）。店铺券（`shop` 或 `store`）和平台券（`platform`）均按卖家出资估算，`fixed` 表示整单面额，`percent` 表示比例；可用 `max_discount` 封顶。所有可叠加券（默认）之和与最大单张不可叠加券二选一，取优惠较大者；满减独立生效，实付不低于 0。
3. `plans[]` 逐项返回 `stack_breakdown` 和总优惠 `best_discount`。`worst_case_price` 是买家整单实付，`worst_case_unit_price` 是均摊单价。再扣平台、支付和达人费用得到 `net_receipt`，扣单件成本合计 × 数量得到 `worst_case_profit`。`margin` 为利润/实付，分母为 0 时返回 null。`breakeven_price` 是整单保本实付；`recommended_max_coupon` 是商品折扣和满减后可承受的整单券额上限，不代表满足目标利润率或预算。
4. `status` 优先为 `loss_making`（亏损），非亏损但低于目标净利率（默认 10%）、零实付或营销支出（总优惠加达人佣金及奖励）超过 `budget_cap` 为 `warning`，其余 `healthy`。`summary` 给出三类数量。上例实付 65，商家回款 52，利润 −9，保本券额上限 3.75。先报告亏损 SKU，再报告警告和建议。

## 幂等与失败

请求头为 `X-API-Key` 与 `Idempotency-Key`。未指定幂等键时按输入生成。相同输入重试沿用原键，`billing.duplicate=true` 不重复扣费；换方案需换键。0 成功；1 输入或请求异常（400 先纠正参数，409 核对键与方案）；2 缺少配置，先设置环境变量；3 登录凭据无效或已吊销，重新获取；4 积分不足或超出月度上限，查余额和上限后再试。不要反复重试 401/402，不要把失败解释为无亏损。

默认线上服务：https://ecom-data-skill-api.onrender.com，在 /dashboard 获取账户 Key。实际运行前确认仅发送已获授权的脱敏数据，勿将密钥写入聊天、参数、日志或仓库。
