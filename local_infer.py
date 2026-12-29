"""Optional, strictly local candidate adapter. Requires PyTorch and Transformers."""
import argparse
import os
import json
from pathlib import Path
from behaveval.tasks import digest,dump

def packets(source):
    seen=set()
    with source.open(encoding='utf-8-sig') as f:
        for line in f:
            item=json.loads(line)
            if (set(item)!={'job','input_hash','messages','cap'} or
                digest(item['messages'])!=item['input_hash'] or item['job'] in seen or
                type(item['cap']) is not int or not 0<item['cap']<=512):
                raise ValueError('重复或非法输入')
            seen.add(item['job'])
            yield item

def run(a,tokenizer,model,torch):
    if not a.id.strip() or a.context<=0:raise ValueError('需要非空配置 ID 和正窗口')
    stops=model.generation_config.eos_token_id
    stops=stops if isinstance(stops,(list,tuple)) else [stops]
    limit=min(a.context,getattr(model.config,'max_position_embeddings',a.context))
    with a.output.open('x',encoding='utf8',newline='\n') as out:
        for job in packets(a.input):
            text=tokenizer.apply_chat_template(job['messages'],tokenize=False,
                      add_generation_prompt=True,enable_thinking=False)
            encoded=tokenizer(text,return_tensors='pt',add_special_tokens=False)
            n=encoded.input_ids.shape[1]
            reply='';finish='over_context'
            if n+job['cap']<=limit:
                with torch.inference_mode():
                    seq=model.generate(**encoded.to(a.device),do_sample=False,temperature=None,
                        top_k=None,top_p=None,pad_token_id=tokenizer.pad_token_id,
                        max_new_tokens=job['cap'])[0,n:].tolist()
                reply=tokenizer.decode(seq,skip_special_tokens=True).strip()
                finish='eos' if seq and seq[-1] in stops else 'length'
            out.write(dump(dict(job=job['job'],input_hash=job['input_hash'],candidate=a.id,
                                reply=reply,finish=finish))+'\n')
            out.flush()

def main():
    p=argparse.ArgumentParser()
    p.add_argument('input',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--path',type=Path,required=True)
    p.add_argument('--id',required=True)
    p.add_argument('--context',type=int,default=8192)
    p.add_argument('--device',choices=('cpu','cuda'),default='cpu')
    a=p.parse_args()
    if not a.path.is_dir() or a.output.exists():raise ValueError('检查本地模型目录，输出必须为新文件')
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
    import torch
    from transformers import AutoModelForCausalLM,AutoTokenizer
    torch.manual_seed(42)
    tok=AutoTokenizer.from_pretrained(a.path,local_files_only=True,trust_remote_code=False)
    model=AutoModelForCausalLM.from_pretrained(a.path,local_files_only=True,
            trust_remote_code=False,use_safetensors=True,
            dtype=torch.float32 if a.device=='cpu' else torch.bfloat16).to(a.device).eval()
    run(a,tok,model,torch)
if __name__=='__main__':main()
