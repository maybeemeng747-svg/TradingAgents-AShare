入库前去掉了两个整文件副本：第 1 轮候选的 tradingagents/llm_clients/model_catalog.py
与 tests/test_deepseek_v41_upgrade.py（46 条），都已被 round2/ 的版本取代。
指纹见同目录 target-sha256.txt。
第 1 轮候选的 model_catalog.py 可由 HEAD 8892d10 的文件加 proto/patch_proto_r1.py.txt 复现；
第 1 轮候选的测试文件是整体新写的，没有留在档案里（相对 HEAD 的差别见 task.md 第 2.1 节）。
worker-brief-r1.md 与 reviewer-brief-r1.md 里引用的 round1/…txt 指的就是这两个副本。
