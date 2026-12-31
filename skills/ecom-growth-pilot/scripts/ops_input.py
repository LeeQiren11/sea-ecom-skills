import csv, io, json, os, re, unicodedata
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
MAX_BYTES = 16*1024*1024
MAX_ROWS = 500

class Invalid(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise Invalid(message)


def stamp(v, field):
    s = str(v).strip()
    require(re.fullmatch(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d)?(?:Z|[+-](?:0\d|1[0-4]):[0-5]\d)", s),
            field + " 要求日期、时间、UTC 偏移，例如 2026-12-31T15:00+07:00")
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        raise Invalid(field + " 日期或时间无效") from None
    require(2000 <= dt.year <= 2099 and abs(dt.utcoffset().total_seconds()) <= 14 * 3600, field + " 日期或时区超界")
    return dt


def day(v, name):
    s = str(v).strip()
    try:
        d = date.fromisoformat(s)
    except ValueError:
        raise Invalid(name + " 需要有效日期 YYYY-MM-DD") from None
    require(d.isoformat() == s and 2000 <= d.year <= 2099, name + " 日期超界或格式错误")
    return d


def normalize(s):
    return re.sub(r"[\s_\-]+", "", unicodedata.normalize("NFKC", s).strip().casefold())


def read_text(path):
    p = Path(path)
    require(p.is_file() and not p.is_symlink(), "请提供本机普通文件")
    with p.open("rb") as f:
        b = f.read(MAX_BYTES + 1)
    require(len(b) <= MAX_BYTES, "文件超过 16 MiB，请拆分")
    return b.decode("utf-8-sig")


def _pairs(pairs):
    obj = dict(pairs)
    require(len(pairs) == len(obj), "JSON 有重复键，无法确认取值")
    return obj


def load_rows(path, fields, mapping=None):
    text = read_text(path)
    names = {}
    for k, aliases in fields.items():
        for a in (k, *aliases):
            key = normalize(a)
            require(key not in names or names[key] == k, "字段别名冲突")
            names[key] = k
    if mapping:
        extra = json.loads(read_text(mapping), object_pairs_hook=_pairs)
        require(isinstance(extra, dict), "映射格式为 {原表头: 标准字段}")
        for old, new in extra.items():
            require(isinstance(new, str) and new in fields and normalize(old), "映射指定了未知字段")
            require(normalize(old) not in names or names[normalize(old)] == new, "不允许重定义已有字段含义")
            names[normalize(old)] = new
    suffix = Path(path).suffix.lower()
    if suffix == ".json":
        rows = json.loads(text, object_pairs_hook=_pairs, parse_float=Decimal)
        require(isinstance(rows, list) and all(isinstance(x, dict) for x in rows), "JSON 顶层需为记录数组")
    else:
        require(suffix in {".csv", ".tsv"}, "支持 UTF-8 CSV、TSV 或 JSON 数组")
        header = next((line for line in text.splitlines() if line.strip()), "")
        sep = max([",", ";", "\t"], key=header.count)
        data = csv.reader(io.StringIO(text, newline=""), delimiter=sep, strict=True)
        headers = next(data, [])
        require(0 < len(headers) <= 200 and len({normalize(k) for k in headers}) == len(headers) and all(normalize(k) for k in headers), "表头为空、重复或超过 200 列")
        rows = []
        for rec in data:
            if not rec:
                continue
            require(len(rec) == len(headers), f"输入记录 {len(rows)+1} 列数不一致")
            rows.append(dict(zip(headers, rec)))
            require(len(rows) <= MAX_ROWS, "请将输入拆到每份最多 500 行")
    require(1 <= len(rows) <= MAX_ROWS, "输入记录须为 1 至 500 条")
    out, ignored = [], set()
    for i, row in enumerate(rows, 1):
        clean, seen = {}, set()
        for k, v in row.items():
            dest = names.get(normalize(k))
            if not dest:
                ignored.add(k)
                continue
            require(dest not in seen, f"记录 {i} 多列匹配 {dest}，请保留一列")
            seen.add(dest)
            if v is not None and not (isinstance(v, str) and not v.strip()):
                clean[dest] = v.strip() if isinstance(v, str) else v
        out.append(clean)
    return out, len(ignored)


def save_once(path, content):
    require(Path(path).suffix.lower() == ".json", "--save 只接受新的 .json 文件")
    with os.fdopen(os.open(path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w", encoding="utf-8") as stream:
        stream.write(content + "\n")
