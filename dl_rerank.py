import time
from fastembed.rerank.cross_encoder import TextCrossEncoder
t0=time.time()
m=TextCrossEncoder(model_name="BAAI/bge-reranker-v2-m3-int8")
print("loaded", round(time.time()-t0,1))
s=list(m.rerank("OpenAI推出Skydive语音操控电脑", ["OpenAI推出Skydive语音操控电脑功能", "英伟达发布新显卡"]))
print("scores", s)
