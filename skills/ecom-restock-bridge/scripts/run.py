#!/usr/bin/env python3
"""Submit a single anonymized seller snapshot. No advertising or store credentials."""
import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path
import csv

from ecom_client import ApiError, post_json
from ops_input import Invalid, require, load_rows, read_text, _pairs, save_once, stamp, day

ROOT = Path(__file__).resolve().parents[1]
META = json.loads((ROOT / 'skill.manifest.json').read_text(encoding='utf-8'))
SLUG = META['slug']
URL = 'https://ecom-data-skill-api.onrender.com'
LINKS = ('ads','stock','returns','dispatch')


def linked(path, column):
    obj = json.loads(read_text(path), object_pairs_hook=_pairs)
    require(isinstance(obj, dict) and obj.get('complete') is True, '只接受完整的联动结果')
    # Send the relevant measures, never the account, invoice, order/case identifiers or free text.
    out = {k: obj[k] for k in ('skill','version','demo','as_of','complete')}
    for group, fields in META['report_fields'][column].items():
        records = obj[group]
        require(isinstance(records, list) and all(isinstance(row,dict) for row in records), '联动结果不完整')
        out[group] = [{k: row[k] for k in fields if k in row} for row in records]
    return out


def main():
    p = argparse.ArgumentParser(description=META['name']+' | 线上每批 1 点；--dry-run 仅预览。')
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--input',help='脱敏 CSV、TSV 或 JSON 记录数组')
    src.add_argument('--demo',action='store_true',help='随包模拟输入；线上执行也计 1 点')
    p.add_argument('--as-of',help='快照日期，发货与售后须带时区及时间')
    p.add_argument('--map',help='仅在本地使用的表头映射 JSON')
    p.add_argument('--save',help='另存完整结果到新的 JSON 文件')
    p.add_argument('--limit',type=int,default=10)
    p.add_argument('--format',choices=('brief','json'),default='brief')
    p.add_argument('--idempotency-key',help='同一份数据重试保持不变')
    p.add_argument('--dry-run', action='store_true',help='本地检查将发送的数据，不联网')
    for name, default in META['options'].items():
        flag = '--'+name.replace('_','-')
        if isinstance(default, bool):
            p.add_argument(flag,action='store_true')
        else:
            p.add_argument(flag,type=int if isinstance(default,int) else str,default=default)
    if SLUG == 'ecom-growth-pilot':
        for link in LINKS:
            p.add_argument('--'+link,help='同日期完整 '+link+' 结果文件')
    args = p.parse_args()
    try:
        require(1 <= args.limit <= 500, '--limit 为 1–500')
        require(not (args.demo and args.map), '示例不接受映射')
        if args.save:
            dest=Path(args.save)
            require(not args.dry_run and not dest.exists() and not dest.is_symlink() and dest.suffix.lower()=='.json' and dest.parent.is_dir(), '请指定尚不存在的结果 .json 文件，不与 --dry-run 合用')
        rows, ignored = load_rows(ROOT/'assets/demo.json' if args.demo else args.input, META['fields'],args.map)
        require(len(rows)<=500, '每批限 500 行，请按独立预算、仓库或库存池整理，不要拆开共享约束')
        if ignored:
            print(f'本地已忽略 {ignored} 个未匹配列，核对字段后再使用结论。', file=sys.stderr)
        opts = {k:getattr(args,k) for k in META['options'] if getattr(args,k) is not None}
        when = args.as_of or ('2026-12-31T15:00:00+07:00' if args.demo else None)
        if META['timestamp']:
            require(when, '发货与售后须固定 --as-of（含时间与时区），以便重试')
            daystr=stamp(when,'as_of').isoformat()
        else:
            when = when or (date.today().isoformat() if opts.get('organic') else None)
            require(when, '需要 --as-of 店铺快照日期')
            daystr=(day(when,'as_of') if len(when)==10 else stamp(when,'as_of').date()).isoformat()
        reports = {k:linked(getattr(args,k),k) for k in LINKS if getattr(args,k,None)}
        if SLUG=='ecom-growth-pilot' and not opts.get('organic'):
            if args.demo:
                for name,value in (('budget','600'),('currency','CNY'),('step','20')):
                    opts.setdefault(name,value)
            require('budget' in opts and 'currency' in opts, '试投模式需要 --budget 和 --currency')
        data={'rows':rows,'options':opts,'reports':reports,'as_of':daystr,'demo':args.demo}
        raw=json.dumps(data,ensure_ascii=False,allow_nan=False,default=lambda x:str(x))
        require(len(raw.encode())<=2*1024*1024, '含联动数据最多 2 MiB')
        if args.dry_run:
            print(raw);return 0
        auth=os.getenv('ECOM_DATA_API_KEY','').strip()
        if not auth:
            print('请在服务控制台获取 Key，通过环境变量 ECOM_DATA_API_KEY 配置。',file=sys.stderr);return 2
        base=(os.getenv('ECOM_DATA_API_URL') or URL).rstrip('/')
        result=post_json(base+META['endpoint'][0],auth,json.loads(raw),idempotency_key=args.idempotency_key,timeout=90)
        require(isinstance(result,dict) and result.get('skill')==SLUG and result.get('complete') is True,'服务未返回完整数据')
        payload=json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)
        if args.save:
            save_once(args.save,payload)
        if args.format=='json':
            print(payload)
        else:
            print(('模拟数据 | ' if args.demo else '')+result['headline'])
            for item in result['items'][:args.limit]:
                print(f"#{item['row']} {item['brief']}")
            print(result['note'])
            if 'billing' in result:
                b=result['billing'];print('本次扣点：',0 if b['duplicate'] else b['credits'],'余额：',b['balance'])
        return 0
    except ApiError as err:
        code=err.status_code
        msg={0:'网络异常，同一数据、时间与幂等键重试',401:'密钥无效或已吊销',402:'余额不足或达到月度上限',409:'相同幂等键对应不同输入',413:'超过请求限制'}.get(code,'请检查数据或稍后重试')
        if code==400:
            detail=err.detail();msg=detail.get('message') or '核对字段和选项'
            for item in detail.get('issues',[])[:10]:
                print('#%s %s'%(item.get('row'),item.get('error')),file=sys.stderr)
        print('HTTP',code,msg,file=sys.stderr);return {401:3,402:4}.get(code,1)
    except Invalid as exc:
        print(str(exc),file=sys.stderr);return 1
    except (OSError,KeyError,ValueError,TypeError,RecursionError,OverflowError,csv.Error):
        print('文件或数据无效；检查格式、权限及结果路径。重试保持原数据与幂等键。',file=sys.stderr);return 1


if __name__ == '__main__':
    sys.exit(main())
