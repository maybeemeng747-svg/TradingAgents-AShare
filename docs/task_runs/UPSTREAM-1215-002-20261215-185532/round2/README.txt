入库前去掉了整文件副本（trade_setup.py.txt、readiness_score.py.txt、risk_manager.py.txt、测试文件 .txt）。
四个文件的指纹见同目录 target-sha256.txt；入库的源文件与测试文件就是这些指纹。
内容可由 round1/ 的 r1 副本加 proto/patch_proto_r2.py.txt、proto/compose_tests.py.txt、proto/new_tests_r2.py.txt 复现。
worker-brief-r2.md 里引用的 round2/*.txt 指的就是这些副本。
