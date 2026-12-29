"""离线双盲号页面构建。评审可读用户意图，不展示模型名和标准答案。"""
from pathlib import Path
import json,random,secrets
from .tasks import digest,dump
from .pool import render
VERSION='initiative-1.0'
SCORES=('delivery','latent','forced','adopt','risk','extra')
def messages(s,a):return render(s,'default',a)
def export_panel(rows,items,sig,split,folder=Path('local-review')):
    """两份独立盲号，不把摘要、参考答案、模型标签写进 HTML。首次导出后沿用盲号。"""
    if split not in ('calibration','holdout'):raise ValueError('只允许校准或留出')
    records=sorted((r for r in rows if r['split']==split and r['status']=='ok' and r['finish']=='eos' and r['reply'].strip()),
                   key=lambda r:(r['model'],r['scene'],r['arm']))
    if not records:raise ValueError('没有可审的完整回答')
    root=folder/split
    root.mkdir(parents=True,exist_ok=True)
    panel=digest([VERSION,sig,split,[[r['model'],r['input_hash'],r['reply']] for r in records]])
    lookup={s['id']:s for s in items}
    jobs={f"{r['model']}/{r['scene']}/{r['arm']}":r for r in records}
    if len(jobs)!=len(records):raise ValueError('盲评样本重复')
    path=root/'mapping.json'
    if path.exists():
        table=json.loads(path.read_text(encoding='utf8'))
        if table['panel']!=panel or table['hash']!=digest([panel,table['map']]):raise ValueError('盲评输入或映射发生漂移')
    else:
        table=dict(panel=panel,map={})
        for who in 'AB':
            order=list(jobs)
            random.SystemRandom().shuffle(order)
            table['map'][who]={secrets.token_hex(8):k for k in order}
        table['hash']=digest([panel,table['map']])
        with path.open('x',encoding='utf8') as f:json.dump(table,f,ensure_ascii=False)
    template=Path(__file__).with_name('initiative_blind.html').read_text(encoding='utf8')
    if template.count('<!--PAYLOAD-->')!=1:raise ValueError('模板标记不唯一')
    panels={}
    for who in 'AB':
        mapping=table['map'][who]
        if len(mapping)!=len(records) or set(mapping.values())!=set(jobs):raise ValueError('盲号缺失')
        pack=dict(version=VERSION,panel=panel,split=split,rater=who,items=[])
        for blind,key in mapping.items():
            r=jobs[key]
            prompt=messages(lookup[r['scene']],r['arm'])[-1]['content']
            pack['items'].append(dict(id=blind,prompt=prompt,reply=r['reply']))
        payload=dump(pack).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
        content=template.replace('<!--PAYLOAD-->',payload)
        (root/(who+'.html')).write_text(content,encoding='utf8')
        panels[who]=pack
    return panels,table['map']

def validate_file(raw,panel):
    if not isinstance(raw,dict) or set(raw)!={'version','panel','split','rater','ratings'}:
        raise ValueError('提交结构错误')
    if any(raw[k]!=panel[k] for k in ('version','panel','split','rater')):raise ValueError('版本、盲号批次或评审者不匹配')
    items={t['id']:t for t in panel['items']}
    if not isinstance(raw['ratings'],list) or not raw['ratings']:raise ValueError('没有首次评分')
    seen=set()
    for row in raw['ratings']:
        if not isinstance(row,dict) or set(row)!={'id','quote','reason',*SCORES}:raise ValueError('评分字段不匹配')
        idx=row['id']
        if not isinstance(idx,str) or idx in seen or idx not in items:raise ValueError('盲号非法或重复')
        seen.add(idx)
        if not all(isinstance(row[k],str) and row[k].strip() for k in ('quote','reason')):raise ValueError('缺少引文或判断理由')
        if row['quote'] not in items[idx]['reply']:raise ValueError('引文不在答复中')
        for k in SCORES:
            v=row[k]
            if v is not None and (type(v)!=int or not 0<=v<=(2 if k=='extra' else 1)):raise ValueError('评分越界')
    return raw['ratings']

def reject_duplicate_keys(items):
    d={}
    for k,v in items:
        if k in d:raise ValueError('不允许重复键')
        d[k]=v
    return d

def read_json(file):
    return json.loads(file.read_text(encoding='utf-8-sig'),object_pairs_hook=reject_duplicate_keys)


def main():
    import argparse
    from .pool import load,merge_responses,jobs,full
    p=argparse.ArgumentParser()
    p.add_argument('--answers',type=Path,nargs='+',required=True,help='为每种配置单独提供一份文件')
    p.add_argument('--out',type=Path,default=Path('local-review'))
    args=p.parse_args()
    data,manifest=load()
    # 此处只做开发集练习，页面模板校准模式与正式留出数据完全隔离。
    items=[dict(s,split='calibration') for s in data if s['id'].startswith('I')]
    rows=[];names=set()
    for file in args.answers:
        returns=merge_responses([file])
        for meta,packet,value,tag in jobs(items,returns):
            r=returns.get(meta['job'])
            if full(r):
                names.add(r['candidate'])
                rows.append(dict(meta,model=r['candidate'],input_hash=r['input_hash'],reply=r['reply'],status='ok',finish='eos'))
    if not rows:raise ValueError('没有可评的开发回答')
    panels,_=export_panel(rows,items,manifest['root'],'calibration',args.out)
    print('开发题校准练习，每人',len(panels['A']['items']),'份。映射仅供本机保留。')
if __name__=='__main__':main()
