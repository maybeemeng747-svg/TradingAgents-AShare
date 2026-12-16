入库前去掉了两个整文件副本：tradingagents/llm_clients/model_catalog.py
与 tests/test_deepseek_v41_upgrade.py（64 条，第 2 轮候选，也就是入库的版本），
它们与入库的源文件逐字节相同。
指纹见同目录 target-sha256.txt。
model_catalog.py 可由 HEAD 8892d10 的文件加 proto/patch_proto_r2.py.txt 复现；
测试文件是整体新写的，入库的就是它。相对第 1 轮候选的改动见 task.md 第 3 节与 proto/mutation-r2.txt。
worker-brief-r2.md 与 reviewer-brief-r2.md 里引用的 round2/…txt 指的就是这两个副本。
