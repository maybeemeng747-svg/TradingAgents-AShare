# 实现工派发说明 r1 —— UPSTREAM-1215-004（DeepSeek V4 Pro 恢复可选）

## 一、背景

`tradingagents/llm_clients/model_catalog.py` 把 `deepseek-v4-pro` 与三个退役别名放在一起，在 DeepSeek 官方端点上读取配置时一律改写成 `deepseek-flash`，所以 V4 Pro 实际选不到。孟 2026-12-15 说“可以恢复可选”：把 `deepseek-v4-pro` 从退役别名里拿掉，原样传给提供方；其余三个旧名字照旧改写；预置不动；目录版本号升到当天。

目标内容已由主会话在仓库外副本上验证过（记录在本档案 `task.md` 第 2 节与 `proto/`，主会话的自述，不是证据）。`cp` 一次写到位，目标路径不带 `.txt`。

## 二、要做的事：两个文件，整体替换

1. `tradingagents/llm_clients/model_catalog.py` ← `docs/task_runs/UPSTREAM-1215-004-20261216-225735/round1/model_catalog.py.txt`
2. `tests/test_deepseek_v41_upgrade.py` ← `docs/task_runs/UPSTREAM-1215-004-20261216-225735/round1/test_deepseek_v41_upgrade.py.txt`

改动内容（供你读 diff 时对照，不是让你自由发挥）：

- `model_catalog.py` 三处：`MODEL_API_CATALOG_VERSION` 由 `"2026-09-15"` 改成 `"2026-12-16"`；`_DEEPSEEK_LEGACY_MODEL_NAMES` 去掉 `"deepseek-v4-pro"`，上面加两行带 `[UPSTREAM-1215-004] deepseek_v4_pro_selectable` 的注释；其余不动（函数体、目录条目都没改）。
- 测试文件由 6 条改成 46 条，全程离线（不构造真实的 HTTP 客户端，`OpenAIClient(...).get_llm()` 只构造不调用）。

## 三、自检

1. `shasum -a 256` 两个文件，与 `round1/target-sha256.txt` 逐行一致。
2. `scripts/isolated_pytest.sh tests/test_deepseek_v41_upgrade.py tests/test_config_fallback.py tests/test_b001r1_mimo_config_routing.py tests/test_llm_rate_limiter.py tests/test_mimo_client.py tests/test_upstream_1208_013_deepseek_unblock.py`，主会话在副本里跑出来是 `181 passed`。把末行原文原样带回；有失败就把失败用例名原样带回，不要改任何文件去让它通过。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有这两个路径（都是 ` M`）。

## 四、约束

- 只做上面两次复制；不手改任何文件，不运行任何脚本（`proto/` 下的脚本是主会话在仓库外副本上用的，不要在仓库里运行）。
- 不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`。
- 不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`、`tradingagents/portfolio/`。
- `docs/` 下的任何文件不要改；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 是别人留下的，不碰。

## 五、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、两个文件的 sha256、门禁的末行原文与失败用例名、`git status --short` 的原文。读 diff 时看到与第二节对不上的地方单独列出。返回是待核验的声明。
