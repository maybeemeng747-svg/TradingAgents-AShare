入库前去掉了两个整文件副本：第 1 轮候选的 ChatCopilotPanel.tsx.txt（指纹 bcdc0305…）
与 ChatCopilotPanel.mountRecovery.test.tsx.txt（10 条，指纹 5b3d2e39…）。
两者都可由 HEAD b3d3e12 的文件加 proto/patch_proto_r1.py.txt 复现；已被 round2/ 的版本取代。
指纹见同目录 target-sha256.txt。
worker-brief-r1.md 与 reviewer-brief-r1.md 里引用的 round1/…txt 指的就是这两个副本。
