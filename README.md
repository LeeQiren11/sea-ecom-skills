# SEA Ecom Skills · 跨境卖家工具箱

**[在线体验 / Try online](https://ecom-data-skill-api.onrender.com/skills)** · **[下载全部 8 款 / Download ZIP](https://github.com/LeeQiren11/sea-ecom-skills/releases/download/v1.16.0/sea-ecom-skills-all-v1.16.0.zip)** · [单独下载](https://github.com/LeeQiren11/sea-ecom-skills/releases/tag/v1.16.0) · [账户与积分](https://ecom-data-skill-api.onrender.com/dashboard) · [API](https://ecom-data-skill-api.onrender.com/docs) · [English](#english)

给跨境卖家的 8 款开源客户端，覆盖 9 项业务。可放入支持 `SKILL.md` 的助手，也可以直接运行 Python 脚本。**不想安装？** 打开在线工具箱，选一个问题，先看免费模拟结果。

**价格：** 每月免费 500 点（免绑卡，额度和领取条件以账户页为准）；Starter $9 = 1,200 点，一次性购买，不自动续费；Growth $29 = 4,500 点。[查看定价与用量 →](https://ecom-data-skill-api.onrender.com/pricing) 示例为模拟数据，不是客户实绩；结果仅供人工复核，不保证收益。发布包附 SHA-256 校验。

**Tiếng Việt:** 8 công cụ Python mã nguồn mở cho shop Shopee/TikTok Shop. Chạy quảng cáo có lãi không? Bán 20 áo, ước tính quảng cáo giúp bán thêm 5–10 áo, cần bán thêm 14 áo mới hòa vốn. [Xem ví dụ tiếng Việt →](https://leeqiren11.github.io/sea-ecom-skills/) · [Công cụ trực tuyến](https://ecom-data-skill-api.onrender.com/skills) (mục 02). Giao diện công cụ và trang tài khoản hiện bằng tiếng Trung; bảng giá có tiếng Việt.

> **[¥600 推广预算，为什么只建议投 ¥320？](https://github.com/LeeQiren11/sea-ecom-skills/discussions/1)**
>
> TikTok Shop 和 Shopee 共用 65 件水杯，预留 40 件给自然订单后，两个渠道合计只剩 25 件可推广。这个模拟案例建议试投 ¥320，保留 ¥280。工具只给建议，不会自动投放或支付广告费。
>
> [查看免费模拟结果](https://ecom-data-skill-api.onrender.com/skills?utm_source=github&utm_medium=organic&utm_campaign=budget600&utm_content=readme_v1) · [看预算明细，参与讨论](https://github.com/LeeQiren11/sea-ecom-skills/discussions/1)

## 按问题选工具

点工具名查看输入字段和运行方法。表中的积分是使用托管服务成功计算时的费用，不是安装费。

| 想知道什么？ | 客户端 | 在线计费 |
| --- | --- | --- |
| 今天推什么，哪些预算先不花？ | [智能推广副驾驶](skills/ecom-growth-pilot/SKILL.md) | 1 点 / 批 |
| 去掉本来就会卖出的自然单，广告还有增量吗？ | [广告增量复盘](skills/ecom-ad-reality/SKILL.md) | 1 点 / 批 |
| 货晚到几天，哪个 SKU 会先断货？ | [断货与补货推演](skills/ecom-restock-bridge/SKILL.md) | 1 点 / 批 |
| 哪些包裹要先打包，哪些要催首扫？ | [发货截单排程](skills/ecom-dispatch-queue/SKILL.md) | 1 点 / 批 |
| 哪几单要马上补凭证，交给谁跟进？ | [售后举证交接](skills/ecom-return-desk/SKILL.md) | 1 点 / 批 |
| 算上物流、包装和广告，卖多少钱才保本？ | [SKU 利润测算](skills/ecom-profit-calc/SKILL.md) | 1 点 / 批 |
| 叠券、满减和佣金一起算，会不会亏？ | [大促防亏检查](skills/ecom-promo-guard/SKILL.md) | 1 点 / 批 |
| 商品文案哪里有风险？结算账单哪一行有差额？ | [商品合规与结算对账](skills/ecom-compliance-ledger/SKILL.md) | 预检 1 点 / 次，对账 2 点 / 次 |

前五款每批最多 500 条，含联动结果的请求不超过 2 MiB。利润和大促每批最多 50 条，利润客户端可自动分批，每批单独计点。不要拆分共用预算、仓容或库存的记录。

## 第一次使用

**装进助手：** 从 [Releases](https://github.com/LeeQiren11/sea-ecom-skills/releases/latest) 选一个 `ecom-*.zip`，或下载合集后解压。每个 `ecom-*` 目录是一款完整 Skill，保留其中的脚本和样例。若使用 WorkBuddy，复制所需目录到 `~/.workbuddy/skills/`，使 `~/.workbuddy/skills/ecom-growth-pilot/SKILL.md` 这样的路径直接存在。不要把合集外层目录当成单个 Skill，也不要覆盖已修改的旧版本。

可以这样问助手：

> 用智能推广副驾驶的模拟商品，先在本地预览会提交哪些字段。不要联网、扣点或投放广告。

**直接运行：** 需要 Python 3.10+，仅用标准库。下面的命令在仓库根目录运行；使用发布页的合集 ZIP 时，解压后路径没有 `skills/` 这一层。Windows 可将 `python3` 换成 `py -3`。

```bash
git clone https://github.com/LeeQiren11/sea-ecom-skills.git
cd sea-ecom-skills
python3 skills/ecom-growth-pilot/scripts/run.py --demo --dry-run
```

看到含 `rows`、`options` 和 `demo` 的 JSON 就说明请求已组装好。**`--dry-run` 仅在本机预览请求，不联网、不扣点，也不生成计算结果。** 只写 `--demo` 则会在线计算。合规与对账脚本没有 `--dry-run`，先看 `--help` 或网页示例。

## 要计算真实结果时

1. 打开[账户控制台](https://ecom-data-skill-api.onrender.com/dashboard)，获取自己的 API Key，查看可用积分和月度上限。所有工具共用余额。
2. 只发送有权处理的脱敏业务字段。不要上传姓名、地址、联系方式、面单、店铺登录信息或真实凭证。对账会上传所选文件，请先删除无关列与工作表。
3. 将 `ECOM_DATA_API_KEY` 存入运行环境的密钥管理器，或在 Bash / zsh 中用以下方式临时输入。**每次单独执行一行**，运行第一行后粘贴密钥并回车，输入不回显。接下来的模拟计算首次成功需 1 点，广告费为 0。

```bash
read -rs ECOM_DATA_API_KEY
export ECOM_DATA_API_KEY
python3 skills/ecom-growth-pilot/scripts/run.py --demo
unset ECOM_DATA_API_KEY
```

默认服务为 `https://ecom-data-skill-api.onrender.com`，通常无需设置 `ECOM_DATA_API_URL`。仅在确认目标可信时更改服务地址。使用自己的数据前参照 [字段说明](skills/ecom-growth-pilot/references/fields.md) 和 [输入示例](skills/ecom-growth-pilot/assets/demo.json)。例如，以下命令只预览，不上传：

```bash
python3 skills/ecom-growth-pilot/scripts/run.py --input candidates.csv --as-of 2026-12-31 --budget 600 --currency CNY --dry-run
```

将文件名、快照日期、预算和币种换成实际值。可选用 `--ads`、`--stock`、`--dispatch`、`--returns` 传入同日完整的广告、库存、发货、售后结果；真实数据与示例不能混用。分析是情景估计，不能替代平台规则或保证收益。

**遇到错误：** 401 检查密钥，402 检查余额与月度上限。网络中断时，同一批数据重试请沿用原始时间、选项和 `--idempotency-key`，更换输入时换新键。反馈问题请用[虚构样例和脱敏报错](https://github.com/LeeQiren11/sea-ecom-skills/issues)，不要把密钥、订单或账单发到公开讨论里。

## English

Eight open-source clients for cross-border sellers: promotion planning, incremental ad contribution, restocking, dispatch deadlines, return evidence, SKU profit, stacked promotions, and listing checks plus settlement reconciliation. The skill guides and most output are in Chinese.

- **No installation:** [View sample results](https://ecom-data-skill-api.onrender.com/skills). The promotion planner suggests budgets and creative tests; it never publishes ads or spends money.
- **From the repo:** Python 3.10+, no third-party packages. Run `python3 skills/ecom-growth-pilot/scripts/run.py --demo --dry-run` to preview a request offline without an account. This does not calculate results. The [ZIP bundle](https://github.com/LeeQiren11/sea-ecom-skills/releases/latest) unpacks directly into eight skill folders; omit `skills/` when running from there.
- **Online:** Get your own [API key](https://ecom-data-skill-api.onrender.com/dashboard) and set `ECOM_DATA_API_KEY` securely. Removing `--dry-run` makes a metered request, even with `--demo`. One credit per batch or listing check, two per ledger upload. Submit only authorized, de-identified data.

## License & downloads

[MIT](LICENSE) applies to the clients, guides and examples in this repository. The hosted computation service is separate, is not included in this repository, and requires credits. Retain the MIT notice when redistributing clients. [SHA256SUMS](SHA256SUMS) covers the nine named ZIP assets on the v1.16.0 release, not GitHub's automatically generated source archives.

客户端、示例和说明按 [MIT](LICENSE) 开源，允许在保留许可声明的前提下修改、商用和再分发。许可不包含托管服务、服务端代码或免费调用权。合集版本对应服务版本，各客户端按各自版本号发布。
