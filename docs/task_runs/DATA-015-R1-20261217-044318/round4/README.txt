入库前去掉了 round4/ 里的五个整文件副本：它们就是入库的五个文件，逐字节相同，
指纹见同目录 target-sha256.txt；可由第 3 轮候选加 proto/patch_proto_r4.py.txt 复现。
worker-brief-r4.md、reviewer-brief-r4.md 里引用的 round4/…txt 指的就是这些副本。
