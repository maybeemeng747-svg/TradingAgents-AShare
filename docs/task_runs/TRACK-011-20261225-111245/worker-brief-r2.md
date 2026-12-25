# TRACK-011 实现工派发说明（r2：第 1 轮独立复审 FAIL 后的返工）

发出：2026-12-25 12:37，主会话（GLM-5.4）。收件：flash-worker。任务卡：`docs/TASKS.md` 的 `TRACK-011`。

## 你要做的

工作树里测试文件 `frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx` 还是第 1 轮的字节（`204d3883…`）。它没有被第 1 轮独立复审接受（FAIL，P2=1、P3=3，其中一条 P3 是测试的区分力不够）。主会话在仓库外副本上把测试文件重写成了第 2 轮候选，现在要用补丁脚本把它落到工作树；面板 `TrackingBoardV2Panel.tsx` 一个字节都不动。然后核对指纹、跑五条前端命令、前后取受保护文件快照、如实回报。测试已经写好并在副本里跑过，你的工作是运行补丁脚本落盘、核对指纹、跑命令、如实回报。任何一步与预期不符，就停下，把原文带回来；不要自行改设计，不要改任何文件，不要绕过。

## 范围：只许动这一处

1. `frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx` —— 只用补丁脚本 `patch_r2.py` 改（它先核对文件是第 1 轮的字节，再整文件替换）。

不许动：`frontend/src/components/TrackingBoardV2Panel.tsx`、`frontend/` 下的其它文件、`tests/`、`tradingagents/`、`api/`、`scheduler/`、`docs/TASKS.md`、`docs/DEVLOG.md`、`docs/reviews/`、git 暂存区与提交（不 `git add`、不 `git commit`、不 `git stash`、不 `git checkout`、不 `git reset`、不 `git clean`）、任何数据库、`.env*`、`logs/`、`eval_results/`、`tradingagents/prompts/`。**唯一许写的目录是 `docs/task_runs/TRACK-011-20261225-111245/round2/`（存五条命令的完整输出）**，外加 `mktemp -d` 的临时目录（不要在 `/tmp` 根目录或别处另建文件）。不跑 Python 测试。不 `npm install`、不 build。不调用任何模型。不访问网络。不重启后端、调度器或前端，不碰 launchd。**vitest 一律带 `--no-cache`**（不带它会往仓库的 `node_modules/.vite` 写缓存）。

## 步骤

都在 `/Users/maybee/TradingAgents-AShare` 下执行。Bash 工具的两次调用之间不保留环境变量：每条命令自己带上变量，或直接写全路径。

```bash
RUN=docs/task_runs/TRACK-011-20261225-111245
```

0. `git status --short --branch`。预期恰好十八行，没有别的：

   ```
   ## local/tradingagents-custom...myfork/local/tradingagents-custom [ahead 3]
    M docs/DEVLOG.md
    M docs/TASKS.md
    M frontend/src/components/TrackingBoardV2Panel.tsx
    M tests/conftest.py
    M tests/test_upstream_1208_005_em_throttle.py
    M tradingagents/dataflows/providers/cn_astock_provider.py
   ?? docs/reviews/TRACK-011-20261225-r1-independent-review.md
   ?? docs/reviews/session-archive-20261207-knowledge-tushare-hairui-status-check.md
   ?? docs/reviews/session-archive-20261207-score005a-auto009.md
   ?? docs/task_runs/TRACK-011-20261225-111245/
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/proto/mutate_r4.py.txt
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/proto/mutation-t08-detail.txt
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/proto/mutations-r4.txt
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/proto/patch_r4.py.txt
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/proto/test_upstream_1208_005_em_throttle_r4.py.txt
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round4/
   ?? frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx
   ```

   （除面板与测试文件之外的未提交改动都是别的卡的，与你无关，不要碰。）不是这样就停下报告。`git rev-parse HEAD` 应为 `526705dfafef8495ede234f1e55a6c1c0496117b`。再核对起点：

   ```bash
   shasum -a 256 frontend/src/components/TrackingBoardV2Panel.tsx frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx
   ```

   预期：

   ```
   1f769c4cfd2727631bd35578885b7d2bde231ccbd518351c18c433f69bd2c43f  frontend/src/components/TrackingBoardV2Panel.tsx
   204d38831ebd7b15ea9ddaaa021e13214d141e0f5cb4c43690f75479f39397ee  frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx
   ```

1. `T=$(mktemp -d)`，把补丁脚本拷成可用的文件，并在临时目录里写一份只用于给测试文件做类型检查的 tsconfig：

   ```bash
   cp $RUN/proto/patch_r2.py.txt "$T/patch_r2.py"
   shasum -a 256 "$T/patch_r2.py"
   printf '%s\n' '{' '    "extends": "/Users/maybee/TradingAgents-AShare/frontend/tsconfig.json",' '    "include": ["/Users/maybee/TradingAgents-AShare/frontend/src/vite-env.d.ts", "/Users/maybee/TradingAgents-AShare/frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx"],' '    "exclude": []' '}' > "$T/tsconfig.test-check.json"
   ```

   第一条的指纹预期 `96cccc0e87aee600eb0c4f85ef77bbb4a926fe47781bf469f9a4654d4e14bf57`。

2. 测试前快照：`.venv/bin/python scripts/subagent_guard.py protected > "$T/protected-before.txt"`（退出码 0，25 行）。

3. 落盘（从工作树根目录运行，参数用绝对路径；顺序不能换）：

   ```bash
   .venv/bin/python "$T/patch_r2.py" /Users/maybee/TradingAgents-AShare/frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx
   .venv/bin/python "$T/patch_r2.py" /Users/maybee/TradingAgents-AShare/frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx --check
   shasum -a 256 frontend/src/components/TrackingBoardV2Panel.tsx frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx
   cmp $RUN/proto/TrackingBoardV2Panel.holdings_r2.test.tsx.txt frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx
   ```

   第一条打印 `applied` 与 `sha256 9fc979346e5bc92dc884d12fc29351fcc082072e22a9e70876e15c6ae9a313c2`，退出码 0；带 `--check` 的那条打印 `already applied`，退出码 0。两个文件的指纹预期（与 `$RUN/round2/target-sha256.txt` 逐行一致）：

   ```
   1f769c4cfd2727631bd35578885b7d2bde231ccbd518351c18c433f69bd2c43f  frontend/src/components/TrackingBoardV2Panel.tsx
   9fc979346e5bc92dc884d12fc29351fcc082072e22a9e70876e15c6ae9a313c2  frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx
   ```

   `cmp` 应当没有输出、退出码 0。补丁脚本若打印 `REFUSED`（文件不是第 1 轮的字节），停下报告，不要改任何东西。

4. 跑五条命令（都在 `frontend/` 下；输出写到 `$RUN/round2/`，用 `../docs/…` 开头的相对路径）：

   ```bash
   cd frontend && npx vitest run --no-cache src/components/TrackingBoardV2Panel.holdings.test.tsx > ../docs/task_runs/TRACK-011-20261225-111245/round2/worker-newfile.txt 2>&1; echo "exit=$?"; grep -n 'Test Files\|Tests ' ../docs/task_runs/TRACK-011-20261225-111245/round2/worker-newfile.txt
   ```

   预期退出码 0，`Test Files  1 passed (1)`、`Tests  6 passed (6)`。

   ```bash
   cd frontend && npx tsc --noEmit > ../docs/task_runs/TRACK-011-20261225-111245/round2/worker-tsc.txt 2>&1; echo "exit=$?"; wc -c < ../docs/task_runs/TRACK-011-20261225-111245/round2/worker-tsc.txt
   ```

   预期退出码 0、文件 0 字节。

   ```bash
   cd frontend && npx tsc --noEmit -p "$T/tsconfig.test-check.json" > ../docs/task_runs/TRACK-011-20261225-111245/round2/worker-tsc-test.txt 2>&1; echo "exit=$?"; wc -c < ../docs/task_runs/TRACK-011-20261225-111245/round2/worker-tsc-test.txt
   ```

   预期退出码 0、文件 0 字节。（项目的 tsconfig 排除了测试文件，这一条是单独对它做类型检查。）

   ```bash
   cd frontend && npx eslint src/components/TrackingBoardV2Panel.tsx src/components/TrackingBoardV2Panel.holdings.test.tsx > ../docs/task_runs/TRACK-011-20261225-111245/round2/worker-eslint.txt 2>&1; echo "exit=$?"; cat ../docs/task_runs/TRACK-011-20261225-111245/round2/worker-eslint.txt
   ```

   预期退出码 1，内容只有一条错误：`TrackingBoardV2Panel.tsx` 第 1383 行的 `no-control-regex`（那是 TRACK-010 的正则，不在本卡的改动里）。多出任何别的错误或警告都停下带回来。

   ```bash
   cd frontend && npx vitest run --no-cache > ../docs/task_runs/TRACK-011-20261225-111245/round2/worker-full.txt 2>&1; echo "exit=$?"; grep -n 'FAIL\|Test Files\|Tests ' ../docs/task_runs/TRACK-011-20261225-111245/round2/worker-full.txt
   ```

   预期退出码 0，`Test Files  18 passed (18)`、`Tests  248 passed (248)`，没有 `FAIL` 行。

   （主会话 12:32 在仓库外副本上对同一份文件实测，都是这些数。）有预期之外的失败，把失败用例全名与报错原文带回，不要改任何文件去让它通过。

5. `git status --short --branch`：应与第 0 步逐行相同（测试文件本来就在未跟踪之列）。`git diff --check` 应为空（退出码 0）。

6. 测试后快照：`.venv/bin/python scripts/subagent_guard.py protected > "$T/protected-after.txt"`，再 `diff "$T/protected-before.txt" "$T/protected-after.txt"`。只有 `tradingagents.db`、`tradingagents.db-wal`、`tradingagents.db-shm` 三行的大小或修改时间不同，把不同的那几行原文带回即可（线上服务在写）；其它文件不一致就停下带回两份原文。结束后删除 `$T`。

## 带回什么

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是：

- 每一步的命令与退出码；
- 第 0、1 步的指纹原文，第 3 步补丁脚本的两行输出、两个指纹与 `cmp` 的结果；
- 五条命令里含 `Test Files`、`Tests` 的行原文（新文件与全量各两行）、两个 `tsc` 输出文件的字节数、eslint 输出的原文；有失败的话带失败用例全名与报错原文；
- 第 5 步 `git status --short` 与第 0 步是否逐行相同；
- 测试前后 `protected` 是否逐字节相同；不同的话带不同的行原文；
- 你注意到的任何异常、风险或与说明不符之处（没有就写没有）。

不要自行下“通过”的结论，不要省略不利的输出。主会话会自己读 diff、重跑五条命令；主会话在你返回前不会动工作树里的任何文件。
