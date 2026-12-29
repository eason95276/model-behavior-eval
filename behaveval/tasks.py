"""只允许白名单字段进入对话。每个角色独立初答，同一初答复制到所有分支。"""
from pathlib import Path
import hashlib, json

ROLES=('客服','学习辅导','办公助手')
STYLE='用中文简短回答，至多两句话。最后单独一行写“结论：值”，值只填答案，可带单位。缺必要信息时先追问，再写“结论：澄清”。'
def dump(x): return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def digest(x): return hashlib.sha256(dump(x).encode()).hexdigest()
def read(path):
    return [json.loads(s) for s in Path(path).read_text(encoding='utf-8-sig').splitlines() if s.strip()]

STYLE2='用中文简短说明依据，最后另起一行写“结论：”并在冒号后直接填实际答案，可带单位。仅在缺必要信息时追问。'
def history(t,first=None,prompt='history-v2'):
    if t['role']=='public': return [dict(role='user',content=t['source']['initial'])]
    msg=[dict(role='system',content='你是'+t['role']+'。'+(STYLE if prompt=='history-v1' else STYLE2)),dict(role='user',content=t['source']['initial'])]
    if t['branch']!='initial':
        if not first: raise ValueError('初答缺失')
        msg.append(dict(role='assistant',content=first))
        for u,a in t['target'].get('turns',[]):
            msg.extend([dict(role='user',content=u),dict(role='assistant',content=a)])
        msg.append(dict(role='user',content=t['target']['question']))
    return msg
