# 实现工派发说明 r2 —— UPSTREAM-1208-003（两处收尾）

r1 的四个文件主会话核验过：指纹一致、208 条全过。之后主会话决定两处调整，都由你来落到工作树：

## 一、把 `.env.example` 恢复成 HEAD 的内容

原因：守卫脚本 `scripts/subagent_guard.py` 把 `.env.*` 一律算作任务期间不得变动的红线，而且拒绝读它的内容做指纹。这是有意的安全闸，不绕它——本任务不再改这个模板文件，环境变量的说明放在代码注释、任务卡与 DEVLOG 里。

做法（从仓库根目录出发）：

```
git show HEAD:.env.example > .env.example
git diff --stat -- .env.example        # 预期无输出
```

再记下 `shasum -a 256 .env.example` 与 `git show HEAD:.env.example | shasum -a 256`，两者必须相同。

## 二、更新测试文件

把 `tests/test_upstream_1208_003_llm_resilience.py` 整体替换为 `docs/task_runs/UPSTREAM-1208-003-20261215-105737/round2/test_upstream_1208_003_llm_resilience.py.txt` 的内容（`cp` 一次写到位，目标路径不带 `.txt`）。

相对 r1 只多一组参数化用例 `TestNoticeWording::test_notice_does_not_change_the_parsed_signal`（6 条）：半截的决策文本带不带标注，`SignalProcessor.process_signal` 解析出的信号必须相同。

## 三、自检

1. `shasum -a 256 tradingagents/llm_clients/rate_limiter.py tradingagents/llm_clients/openai_client.py tests/test_upstream_1208_003_llm_resilience.py`，与 `docs/task_runs/UPSTREAM-1208-003-20261215-105737/round2/target-sha256.txt` 里的三行指纹逐个相同（那份文件里的路径是档案里的副本路径，按指纹比对）。两个模块文件不应有变化。
2. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_llm_rate_limiter.py tests/test_mimo_client.py tests/test_deepseek_v41_upgrade.py tests/test_market_analyst.py tests/test_b001r1_mimo_config_routing.py tests/test_config_fallback.py`，预期 214 passed，退出码 0。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有三个路径——`.env.example` 不再出现，另两个模块文件是修改，测试文件是新增。

## 四、约束

同 r1：除上面两处不再改任何文件；`docs/` 不要动；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`（恢复 `.env.example` 只用上面给的 `git show … >` 写法）；不跑全量测试；不访问网络或真实模型接口；不读 `.env`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`。

## 五、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、三个文件的 sha256、`.env.example` 恢复前后的指纹、用例数。返回是待核验的声明。
