入库前去掉了三个整文件副本：tradingagents/llm_clients/openai_client.py、tradingagents/agents/utils/trade_setup.py
与第 1 轮候选的 tests/test_upstream_1215_003_stream_gap_flags.py（61 条）。
前两个与入库的源文件逐字节相同；测试文件已被 round2/ 的版本取代。
指纹见同目录 target-sha256.txt。
源文件可由 HEAD ff7c8f0 的两个文件加 proto/patch_proto_r1.py.txt 复现；
第 1 轮候选的测试文件是 proto/new_test_r1.py.txt。
worker-brief-r1.md、worker-brief-r1b.md、worker-brief-r1c.md 与 reviewer-brief-r1.md 里引用的 round1/…txt 指的就是这三个副本。
