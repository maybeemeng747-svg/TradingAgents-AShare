入库前去掉了 round1/ 里的六个整文件副本：五份样本（002138.SZ.json、002709.SZ.json、300750.SZ.json、
600584.SH.json、603256.SH.json）与 test_decision_replay.py.txt（6 条用例）。
五份样本已在 tests/fixtures/decision_replay/ 里（再留一份等于把 600584.SH 的测试文本存两遍），
测试文件已在 tests/test_decision_replay.py；入库时与这些副本逐字节相同，指纹见同目录 target-sha256.txt。
worker-brief-r1.md 与 reviewer-brief-r1.md 里引用的 round1/… 指的就是这些副本。
