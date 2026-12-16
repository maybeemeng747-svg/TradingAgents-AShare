入库前去掉了两个整文件副本：第 1 轮候选的 tests/conftest.py.txt（指纹 c9fafb40…）
与 tests/test_c003_short_strategy_filter.py.txt（55 条，指纹 f32369ff…）。
conftest.py.txt 与 round2/ 的逐字节相同，也就是入库的版本；
第 1 轮候选的测试文件可由 HEAD 68d622f 的文件加 proto/patch_proto_r1.py.txt 复现，已被 round2/ 的版本取代。
指纹见同目录 target-sha256.txt。
worker-brief-r1.md 与 reviewer-brief-r1.md 里引用的 round1/…txt 指的就是这两个副本。
