# 实现工派发说明 r2 —— UPSTREAM-1215-004（第 1 轮复审 FAIL 后的返工：两个文件整体替换）

第 1 轮独立复审 FAIL（P2=2、P3=3）。两条 P2 在文档与卡面文字，主会话已经改好；代码侧返工一处：V4 Pro 透传时归一到官方写法。只换两个文件。

## 一、要做的事：两次整体替换

1. `tradingagents/llm_clients/model_catalog.py` ← `docs/task_runs/UPSTREAM-1215-004-20261216-225735/round2/model_catalog.py.txt`
2. `tests/test_deepseek_v41_upgrade.py` ← `docs/task_runs/UPSTREAM-1215-004-20261216-225735/round2/test_deepseek_v41_upgrade.py.txt`

相对 r1 的变化（供你读 diff 时对照）：

- `model_catalog.py`：新增常量 `_DEEPSEEK_V4_PRO_MODEL = "deepseek-v4-pro"`（带 `[UPSTREAM-1215-004] deepseek_v4_pro_selectable` 的注释）；`canonicalize_deepseek_model` 的函数体由一个复合条件改成先判端点、再判退役别名、再判 V4 Pro——V4 Pro 不分大小写与首尾空白，返回官方写法；非官方端点照旧原样返回。版本号与退役别名集合与 r1 相同。
- 测试文件由 46 条改成 64 条：V4 Pro 的五种写法在两个官方地址上都返回官方写法；只有精确的名字才算 V4 Pro；带空白与大写的 V4 Pro 经 `OpenAIClient` 构造后是官方写法且不传 `temperature`；五个像退役名字的更长名字不被改写。全程离线（`OpenAIClient(...).get_llm()` 只构造不调用）。

## 二、自检

1. `shasum -a 256` 两个文件，与 `round2/target-sha256.txt` 逐行一致。
2. `scripts/isolated_pytest.sh tests/test_deepseek_v41_upgrade.py tests/test_config_fallback.py tests/test_b001r1_mimo_config_routing.py tests/test_llm_rate_limiter.py tests/test_mimo_client.py tests/test_upstream_1208_013_deepseek_unblock.py`，主会话在副本里跑出来是 `199 passed`。把末行原文原样带回；有失败就把失败用例名原样带回，不要改任何文件去让它通过。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有这两个路径（都是 ` M`）。

## 三、约束

与第 1 轮相同：只做上面两次复制；不手改任何文件，不运行任何脚本；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`、`tradingagents/portfolio/`；`docs/` 下的任何文件不要改（含 `docs/reviews/UPSTREAM-1215-004-20261216-r1-independent-review.md` 这份复审报告原文）；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰。

## 四、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、两个文件的 sha256、门禁的末行原文与失败用例名、`git status --short` 的原文。返回是待核验的声明。
