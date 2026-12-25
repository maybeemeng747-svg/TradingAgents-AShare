# TRACK-011 实现工派发说明（r1）

发出：2026-12-25 11:25，主会话（GLM-5.4）。收件：flash-worker。任务卡：`docs/TASKS.md` 的 `TRACK-011`。

## 你要做的

工作树里 `frontend/src/components/TrackingBoardV2Panel.tsx` 还是入库版本（HEAD `526705d`）。主会话已经在仓库外副本上把改动做好并跑过测试：把这个文件换成档案里的成品，再新增一个测试文件，然后跑三条命令、前后取受保护文件快照、如实回报。代码已经写好，你的工作是落盘、核对指纹、跑命令、如实回报。任何一步与预期不符，就停下，把原文带回来；不要自行改设计，不要改别的文件，不要绕过。

## 范围：只许动这两处

1. `frontend/src/components/TrackingBoardV2Panel.tsx` —— 用 `cp` 整个覆盖成 `$RUN/proto/TrackingBoardV2Panel.tsx.txt`。
2. `frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx` —— 新文件，用 `cp` 从 `$RUN/proto/TrackingBoardV2Panel.holdings.test.tsx.txt` 复制。

不许动：其它任何文件（包括 `tests/`、`tradingagents/`、`api/`、`scheduler/`、`docs/TASKS.md`、`docs/DEVLOG.md`、`docs/reviews/`、`frontend/` 下的其它文件）、git 暂存区与提交（不 `git add`、不 `git commit`、不 `git stash`、不 `git checkout`、不 `git reset`、不 `git clean`）、任何数据库（`tradingagents.db*`、`tradeflow.db*`）、`.env*`、`logs/`、`eval_results/`、`tradingagents/prompts/`。**唯一许写的目录是 `docs/task_runs/TRACK-011-20261225-111245/round1/`（存三条命令的完整输出）**，外加 `mktemp -d` 的临时目录。不跑 Python 测试（这张卡没有）。不调用任何模型。不访问网络（vitest 与 tsc 都只读本地文件）。不 `npm install`、不 build、不 lint。不重启后端、调度器或前端，不碰 launchd。

## 步骤

都在 `/Users/maybee/TradingAgents-AShare` 下执行。先把档案目录记成变量，每一条命令都自己带上（Bash 工具的两次调用之间不保留环境变量）：

```bash
RUN=docs/task_runs/TRACK-011-20261225-111245
```

0. `git status --short --branch`。预期恰好十四行（分支一行、` M` 四行、`??` 九行），没有别的：

   ```
   ## local/tradingagents-custom...myfork/local/tradingagents-custom [ahead 3]
    M docs/TASKS.md
    M tests/conftest.py
    M tests/test_upstream_1208_005_em_throttle.py
    M tradingagents/dataflows/providers/cn_astock_provider.py
   ?? docs/reviews/session-archive-20261207-knowledge-tushare-hairui-status-check.md
   ?? docs/reviews/session-archive-20261207-score005a-auto009.md
   ?? docs/task_runs/TRACK-011-20261225-111245/
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/proto/mutate_r4.py.txt
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/proto/mutation-t08-detail.txt
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/proto/mutations-r4.txt
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/proto/patch_r4.py.txt
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/proto/test_upstream_1208_005_em_throttle_r4.py.txt
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round4/
   ```

   （`docs/TASKS.md`、那三个 ` M` 的代码文件、两个 `session-archive` 文件和 `UPSTREAM-1208-005-R1` 档案下的新文件都是别的卡的，与你无关，不要碰。）不是这样就停下报告。`git rev-parse HEAD` 应为 `526705dfafef8495ede234f1e55a6c1c0496117b`。再核对起点：

   ```bash
   shasum -a 256 frontend/src/components/TrackingBoardV2Panel.tsx
   ls frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx
   ```

   预期第一行是 `d5d018812295b49e6901a66efc83b5d6edf1c4e0b114c517abe31867ec051df0`；第二条应当报“没有这个文件”。

1. `T=$(mktemp -d)`。测试前快照：`.venv/bin/python scripts/subagent_guard.py protected > "$T/protected-before.txt"`（退出码 0，25 行）。

2. 落盘并核对：

   ```bash
   cp $RUN/proto/TrackingBoardV2Panel.tsx.txt frontend/src/components/TrackingBoardV2Panel.tsx
   cp $RUN/proto/TrackingBoardV2Panel.holdings.test.tsx.txt frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx
   shasum -a 256 frontend/src/components/TrackingBoardV2Panel.tsx frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx
   cmp $RUN/proto/TrackingBoardV2Panel.tsx.txt frontend/src/components/TrackingBoardV2Panel.tsx
   cmp $RUN/proto/TrackingBoardV2Panel.holdings.test.tsx.txt frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx
   ```

   预期：

   ```
   1f769c4cfd2727631bd35578885b7d2bde231ccbd518351c18c433f69bd2c43f  frontend/src/components/TrackingBoardV2Panel.tsx
   204d38831ebd7b15ea9ddaaa021e13214d141e0f5cb4c43690f75479f39397ee  frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx
   ```

   两个 `cmp` 都应当没有输出、退出码 0。只做这两次复制，不手改任何文件。

3. 跑三条命令（都在 `frontend/` 下；输出用绝对路径或 `../` 开头的仓库相对路径，别写到 `frontend/` 里面去）：

   ```bash
   cd frontend && npx vitest run src/components/TrackingBoardV2Panel.holdings.test.tsx > ../docs/task_runs/TRACK-011-20261225-111245/round1/worker-newfile.txt 2>&1; echo "exit=$?"; grep -n 'Test Files\|Tests ' ../docs/task_runs/TRACK-011-20261225-111245/round1/worker-newfile.txt
   ```

   预期退出码 0，`Test Files  1 passed (1)`、`Tests  4 passed (4)`。

   ```bash
   cd frontend && npx tsc --noEmit > ../docs/task_runs/TRACK-011-20261225-111245/round1/worker-tsc.txt 2>&1; echo "exit=$?"; wc -c < ../docs/task_runs/TRACK-011-20261225-111245/round1/worker-tsc.txt
   ```

   预期退出码 0、文件 0 字节。

   ```bash
   cd frontend && npx vitest run > ../docs/task_runs/TRACK-011-20261225-111245/round1/worker-full.txt 2>&1; echo "exit=$?"; grep -n 'FAIL\|Test Files\|Tests ' ../docs/task_runs/TRACK-011-20261225-111245/round1/worker-full.txt
   ```

   预期退出码 0，`Test Files  18 passed (18)`、`Tests  246 passed (246)`，没有 `FAIL` 行。

   （主会话 2026-12-25 11:15–11:19 在仓库外副本上对同一份文件实测：改动前全量 `17 passed (17)`、`242 passed (242)`；改动后新文件 4 条全过、`tsc --noEmit` 无输出、全量 `18 passed (18)`、`246 passed (246)`。）有预期之外的失败，把失败用例全名与报错原文带回，不要改任何文件去让它通过。

4. `git status --short`。预期恰好十五行（不带分支那一行）：

   ```
    M docs/TASKS.md
    M frontend/src/components/TrackingBoardV2Panel.tsx
    M tests/conftest.py
    M tests/test_upstream_1208_005_em_throttle.py
    M tradingagents/dataflows/providers/cn_astock_provider.py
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

   多出别的行（比如 `frontend/` 下多出构建产物或缓存文件）就停下报告，不要自行删除。`git diff --check` 应为空（退出码 0）。

5. 测试后快照：`.venv/bin/python scripts/subagent_guard.py protected > "$T/protected-after.txt"`，再 `diff "$T/protected-before.txt" "$T/protected-after.txt"`。孟正在网页上用 TA（11:15 起有一份分析在跑），线上服务会写生产库的 WAL——如果只差 `tradingagents.db`、`tradingagents.db-wal`、`tradingagents.db-shm` 这几行的大小或修改时间，把不同的那几行原文带回即可，不要重跑、不要自行判断；其它文件不一致就停下带回两份原文。结束后删除 `$T`。

## 带回什么

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是：

- 每一步的命令与退出码；
- 第 0 步的指纹原文，第 2 步的两个指纹与两个 `cmp` 的结果；
- 三条命令里含 `Test Files`、`Tests` 的行原文（新文件与全量各两行）、`tsc` 输出文件的字节数；有失败的话带失败用例全名与报错原文；
- 第 4 步 `git status --short` 的原文；
- 测试前后 `protected` 是否逐字节相同；不同的话带不同的行原文；
- 你注意到的任何异常、风险或与说明不符之处（没有就写没有）。

不要自行下“通过”的结论，不要省略不利的输出。主会话会自己读 diff、重跑三条命令；主会话在你返回前不会动工作树里的任何文件。
