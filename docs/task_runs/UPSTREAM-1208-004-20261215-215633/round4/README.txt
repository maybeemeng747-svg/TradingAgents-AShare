入库前去掉了两个整文件副本：tradingagents/graph/signal_processing.py 与 tests/test_upstream_1208_004_debate_and_rating_parsing.py，它们与入库的源文件逐字节相同。
指纹见同目录 target-sha256.txt。
内容可由 round3/ 的两个副本加 proto/patch_proto_r4.py.txt、proto/edit_test_r4.py.txt 复现。
worker-brief-r4.md 与 reviewer-brief-r4.md 里引用的 round4/…txt 指的就是这两个副本。
