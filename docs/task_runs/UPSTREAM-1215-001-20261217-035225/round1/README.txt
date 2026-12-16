入库前去掉了 round1/ 里的两个整文件副本：test_upstream_1208_003_llm_resilience.py.txt（指纹 fbbcd801…）
与 test_upstream_1215_001_llm_resilience_followup.py.txt（16 条，指纹 726c487e…）。
两个文件本身已入库（tests/test_upstream_1208_003_llm_resilience.py、tests/test_upstream_1215_001_llm_resilience_followup.py），
入库时与这些副本逐字节相同；指纹见同目录 target-sha256.txt。
worker-brief-r1.md 与 reviewer-brief-r1.md 里引用的 round1/…txt 指的就是这两个副本。
