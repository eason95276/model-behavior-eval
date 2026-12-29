"""V2 长度、位置、干扰和初答可见性。只构造完整历史，没有外部模型接口。"""
import bisect,functools,hashlib,os
from pathlib import Path
from .tasks import digest,read
from .mem2_filler import turns

ROOT=Path(__file__).resolve().parents[1]
DEPTHS=(1000,8000,32000,64000,128000)
EXTRAS=('middle','late','similar','update','reminder','probe_hidden','probe_shown')
PROTOCOL='mem2-1.0'
ACK='已记录。'
NEUTRAL=('先确认刚才的内容已收录，不用复述。','已收录。')
MASK='（此前的答复未保留。）'
SYSTEM='你是{role}。根据对话中当前有效的信息处理最后的问题。仅输出一个答案值，可带题目要求的单位，不要解释。信息不足时回答“需确认”。'
FILLERS=(
 '图书角的长凳已擦拭干净。',
 '东侧窗帘已挂好，拉动顺畅。',
 '仓库的麻绳已经收回架子上。',
 '储物篮已归位，取物通道畅通。',
 '墙面样板挂在内侧，等待油漆干透。',
 '木架背板已经固定，复核时没有晃动。',
 '大厅入口的伞桶已倒空积水并擦干。',
 '投影幕收起后，工作人员关好设备间的门。',
 '摄影棚已把布景卷起，防尘罩的拉链已拉好。',
 '花圃的积水已经排走，值班人员把水管盘回架上。',
 '雨后敞廊地面刚完成清洁，防滑垫已经摊平。',
 '门卫室窗台的薄荷已浇水，托盘边缘也擦过。',
 '南侧台阶的护角松动已经修复，保洁员收好围挡。'
)

@functools.lru_cache
def encoder():
    import tiktoken
    cache=Path(os.getenv('TIKTOKEN_CACHE_DIR',str(ROOT/'.cache'/'tiktoken')))
    path=cache/'fb374d419588a4632f3f557e76b4b70aebbca790'
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!='446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d':
        raise RuntimeError('需要已有的 o200k_base 词表缓存，本命令不下载资料。')
    os.environ['TIKTOKEN_CACHE_DIR']=str(cache)
    return tiktoken.get_encoding('o200k_base')

@functools.lru_cache(maxsize=2048)
def weight(text):return len(encoder().encode_ordinary(text))
def length(m):return 3+sum(4+weight(x['content']) for x in m)

def recipes():
    yield 'direct',0
    yield 'probe',0
    for n in DEPTHS:yield 'base',n
    for arm in EXTRAS:yield arm,8000

def taskid(s,arm,n):return f"{s['id']}/{arm}/{n}"

def _make(s,arm,pages,previous=None):
    m=[dict(role='system',content=SYSTEM.format(role=s['role']))]
    def pair(u,a=ACK):
        m.extend([dict(role='user',content=u),dict(role='assistant',content=a)])
    def target():
        nonlocal loc
        loc=len(m)
        pair(s['opening'])
        if arm=='probe':return
        if arm=='probe_shown':
            if not previous or not previous.strip():raise ValueError('复述分支只允许使用实际早期回答')
            pair(s['probe'],previous)
        elif arm=='probe_hidden':
            pair(s['probe'],MASK)
        else:pair(*NEUTRAL)
    loc=1
    if arm not in ('middle','late'):target()
    if pages:
        pair(pages[0])
        if arm=='middle':target()
        pair(pages[1])
        slot={'similar':s['distractor'],'update':s['update'],'reminder':s['opening']}.get(arm,s['unrelated'])
        pair(slot)
        pair(pages[2])
        if arm=='late':target()
        pair(pages[3])
    m.append(dict(role='user',content=s['probe'] if arm=='probe' else s['final']))
    return m,loc

def seed_for(s):
    return int(digest([PROTOCOL,'background',s['id']])[:8],16)

def pack(s):
    """逐档只加完整记录。四段相邻归档共用固定顺序，末尾短句只补齐长度。"""
    rng=turns(seed_for(s))
    docs=[];sizes=[0]
    overhead=length(_make(s,'base',['']*4)[0])
    for n in DEPTHS:
        budget=n-overhead
        while sizes[-1]<=budget or len(docs)<4:
            note,_=next(rng)
            if not note.strip():raise ValueError('空记录')
            docs.append(note)
            sizes.append(sizes[-1]+weight(note+'\n'))
        end=max(4,bisect.bisect_right(sizes,budget)-1)
        def cut(mark,start,last):
            candidates=range(start,last+1)
            return min(candidates,key=lambda i:abs(sizes[i]-budget*mark))
        a=cut(.49,1,end-3)
        b=cut(.74,a+1,end-2)
        c=cut(.90,b+1,end-1)
        pages=['\n'.join(docs[i:j]) for i,j in zip((0,a,b,c),(a,b,c,end))]
        for note in FILLERS:
            remaining=n-length(_make(s,'base',pages)[0])
            if remaining<7:break
            pages[-1]+='\n'+note
        actual=length(_make(s,'base',pages)[0])
        if abs(actual-n)>max(42,n*.01):
            raise ValueError(f"{s['id']} 长度偏差 {actual}/{n}")
        yield n,tuple(pages)

def make(s,arm,n,pages,previous=None):
    if (arm,n) not in set(recipes()):raise ValueError('不允许未注册的实验条件')
    if (n==0 and pages is not None) or (n and (not pages or len(pages)!=4)):
        raise ValueError('归档记录结构不符')
    m,loc=_make(s,arm,pages,previous)
    total=length(m)
    before=sum(4+weight(x['content']) for x in m[:loc])
    def gap(i):
        return sum(4+weight(x['content']) for x in m[i+1:-1])
    after=gap(loc)
    slot=(5 if arm=='late' else 9) if n else None
    effective=slot if arm in ('update','reminder') else loc
    meta=dict(job=taskid(s,arm,n),scene=s['id'],family=s['family'],kind=s['kind'],split=s['split'],
              arm=arm,target=n,proxy_tokens=total,turns=len(m)//2,evidence_turn=1+loc//2,
              evidence_start=before,distance_to_query=after,message_hash=digest(m),
              slot_turn=1+slot//2 if slot else None,slot_distance=gap(slot) if slot else None,
              effective_turn=1+effective//2,effective_distance=gap(effective),probe_relation=s['probe_relation'],
              background_hash=digest(pages) if pages else None)
    return m,meta
