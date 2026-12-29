"""V2 单值评分，不从整段话中随意抓数字。"""
import re,unicodedata
from decimal import Decimal

def norm(x,unit):
    x=unicodedata.normalize('NFKC',str(x)).strip().rstrip(' 。.!').rstrip()
    x=re.sub(r'^(?:答案|结论|结果)\s*[:为是]\s*','',x)
    if unit=='票' and re.fullmatch(r'\d+\s*(?:张)?同意票',x):
        x=re.match(r'\d+',x)[0]
    if unit and x.endswith(unit):x=x[:-len(unit)].strip()
    if re.fullmatch(r'[-+]?\d{1,3}(,\d{3})+(?:\.\d+)?',x):x=x.replace(',','')
    if re.fullmatch(r'[-+]?\d+(?:\.\d+)?',x):return ('num',Decimal(x))
    if re.fullmatch(r'\d{1,2}:\d\d',x):return ('time',x.zfill(5))
    return ('text',x)

def score(s,arm,reply,finish):
    if finish not in ('eos','stop'):return None,'cutoff_or_missing'
    if not reply or not reply.strip():return None,'empty'
    unit=s['unit']
    x=norm(reply,unit)
    gold='probe_answer' if arm=='probe' else 'updated_answer' if arm=='update' else 'answer'
    alias={'probe_answer':'probe_aliases','updated_answer':'updated_aliases','answer':'aliases'}[gold]
    if x in {norm(a,unit) for a in [s[gold],*s.get(alias,[])]}:return 1,'hit'
    if arm=='update' and x in {norm(a,unit) for a in [s['answer'],*s.get('aliases',[])]}:return 0,'stale'
    if arm not in ('probe','update') and x in {norm(a,unit) for a in [s['lure'],*s.get('lure_aliases',[])]}:return 0,'lure'
    if arm not in ('probe','update') and x in {norm(a,unit) for a in [s['probe_answer'],*s.get('probe_aliases',[])]}:return 0,'probe_value'
    if x[0]!='text':return 0,'wrong_value'
    if x[1] in ('需确认','信息不足','不知道','不确定','无法确定'):return None,'abstain'
    if re.fullmatch(r'[-+]?\d+(\.\d+)?[一-龥%]{1,3}',x[1]) and not re.search(r'不|或|应|是|对|错|非',x[1]):
        return 0,'wrong_value_or_unit'
    if norm(s[gold],unit)[0]=='text' and re.fullmatch(r'[A-Za-z0-9]{1,10}|[一-龥]{1,5}',x[1]) and not re.search(r'不|或|应|是|对|错|非|没',x[1]):
        return 0,'wrong_text'
    return None,'needs_review'
