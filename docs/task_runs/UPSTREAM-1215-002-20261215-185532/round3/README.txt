入库前去掉了测试文件的整文件副本。指纹见同目录 target-sha256.txt；入库的 tests/test_upstream_1215_002_truncated_plan_downgrade.py 就是这个指纹。
内容可由 r1 的 56 条（proto/ 里 new_test.py 对应的部分见 round1/ 的测试副本）加 proto/compose_tests.py.txt、proto/new_tests_after_r1.py.txt 复现。
worker-brief-r3.md 里引用的 round3/…py.txt 指的就是这个副本。
