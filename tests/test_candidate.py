"""Tiny simulated backend. This is not a model result."""
from contextlib import nullcontext
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from behaveval import pool
from local_infer import run

class Encoding(dict):
    input_ids=NS(shape=(1,20))
    def to(self,device):return self
class Tokenizer:
    pad_token_id=0
    def __call__(self,*a,**k):return Encoding()
    def apply_chat_template(self,messages,**k):return messages[1]['content']
    def decode(self,x,**k):return '仅作示意'
class Out:
    def __getitem__(self,key):return self
    def tolist(self):return [123,9]
class Candidate(unittest.TestCase):
    def test_eos_and_overflow(self):
        cases=pool.select(pool.load()[0],ids=['I01'])
        jobs=[packet for _,packet,_,_ in pool.jobs(cases,{})]
        torch=NS(inference_mode=nullcontext)
        model=NS(config=NS(max_position_embeddings=1024),generation_config=NS(eos_token_id=9),generate=lambda **k:Out())
        with TemporaryDirectory() as t:
            f=Path(t)/'in.jsonl'
            f.write_text('\n'.join(map(pool.dump,jobs)),encoding='utf8')
            for ctx,outcome in ((20,'over_context'),(600,'eos')):
                target=Path(t)/(outcome+'.jsonl')
                args=NS(input=f,output=target,device='cpu',id='fixture',context=ctx)
                run(args,Tokenizer(),model,torch)
                records=pool.merge_responses([target])
                self.assertEqual([v['finish'] for v in records.values()],[outcome]*4)
                with self.assertRaises(FileExistsError):run(args,Tokenizer(),model,torch)
if __name__=='__main__':unittest.main()
