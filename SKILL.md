---
name: agent-docs-ablation
description: Audit a repo's agent-facing text (AGENTS.md, CLAUDE.md, skills, cursor rules, architecture and spec docs), turn every rule a machine can check into a lint, test, type or CI step, delete the prose that restates code, then run a blinded ablation eval (full text vs domain-only vs minimal root) to prove which remaining text earns its context window, and prune by a rule registered before the runs. Use for "audit our agent docs", "prune AGENTS.md / CLAUDE.md", "which skills are worth keeping", "ablation eval of instructions", 審查 agent 文件, 精簡指示, 消融評估.
---

# Agent 文件消融審查

目標：給 agent 看的文字只留自動檢查抓不到的判斷，並用盲測實驗證明留下的每一段都有用。

腳本都在這個 skill 的目錄（下稱 `$K=~/.claude/skills/agent-docs-ablation`）：

| 腳本 | 做什麼 |
|---|---|
| `inventory.sh [repo]` | 列出 agent 文字：bytes、行數、種類、路徑；symlink 或內容相同的檔案標 `same as X`，總數只算一次。含 git 忽略但 agent 讀得到的 `.claude/`、`CLAUDE.local.md`、`.cursor/`；跳過二進位檔 |
| `audit_transcript.py RUN.jsonl [--docs inv.tsv]` | 一次執行載入了什麼（skills、plugins、MCP、agents，取自 stream-json 的 `init`）、呼叫了哪些 skill、讀了哪些檔案；加 `--docs` 時每份文件標 `read`／`read-shell`／`invoked`／`named`／`never` |
| `blind.py BASE OUT WT...` | 每個候選 worktree 產生一份盲化 diff：排除受測文字（預設 `CLAUDE.md AGENTS.md .claude .cursor .cursorrules`），SHA、分支名、worktree 名換掉，順序打亂；對照表寫在 `OUT/.key.json`。已有 `.key.json` 時會追加，所以每個條件各跑一次、各用自己的條件 commit 當 BASE，輸出到同一個 `OUT` |
| `run_probes.py OUT [-j N] -- CMD` | 依 `OUT/.key.json` 對每個候選平行跑自動探測（`{wt}`、`{cand}` 會代入），結果寫成 `OUT/cand-XXXX.probe.txt`，worktree 路徑遮掉；印出每個候選的秒數與總時間 |
| `score.py prereg.json scores.tsv` | 套用事先登記的刪減規則，印出評分表與 KEEP／PRUNE；任一條件重複次數不足就不給結論 |

整個流程分四個階段，每個階段結束時給使用者看結果，再進下一階段。第 3 階段會花真錢和時間（每個任務 6 次完整 agent 執行加評審），開跑前先報預估的執行次數與牆鐘時間，取得同意。

**時間預算**：第 3 階段的 agent 執行和評審平行跑，各只要幾分鐘；拖慢整個流程的是自動探測。凡是一個候選一個指令的步驟（執行、探測、評審）都平行跑，不要寫成依序的迴圈。

## 1. 盤點

1. `$K/inventory.sh . > $W/inventory.tsv`（`$W` 是 session 的 scratchpad），把表格給使用者看。
2. 逐份讀，每一條陳述歸成一類，寫進 `$W/claims.tsv`（`檔案:行號<TAB>類別<TAB>摘要<TAB>處置`）：
   - **重述**：程式碼、型別、目錄結構、`--help` 已經說明的事。處置：刪除。判斷方法是找到那段程式碼，在 `處置` 欄寫出它的位置；找不到就不算重述。
   - **可強制執行**：違反時能用程式判定的規則（命名、禁用的 API、檔案位置、格式、必須有測試、commit 格式）。處置：寫出要變成哪一種檢查。
   - **判斷**：需要權衡、程式無法判定的（修根因而不是症狀、選讓系統變簡單的做法、PR 範圍）。處置：保留候選，必須精簡。
3. 同一條規則出現在多份文件時，標記重複，只留一處。

## 2. 刪減並強制執行

順序：先建檢查，再刪文字。

1. 每條「可強制執行」的規則，依這個優先順序換成檢查：讓錯誤寫法根本寫不出來（型別、API 設計）→ 編譯器或型別檢查 → lint（錯誤訊息要寫出正確做法）→ 測試 → CI 步驟。
2. **證明檢查有效**：每個新檢查都要在一個違反規則的真實例子上跑出失敗（從 git 歷史找過去真的犯過的錯，或手寫一個違規例子），在正確的程式上通過。兩邊的輸出都要留。
3. 檢查進了 CI 或 `make` 目標之後，刪掉對應的文字。根目錄指示（AGENTS.md／CLAUDE.md）若需要提到這條規則，只寫一句指向檢查的話。
4. 刪除「重述」類的文字。
5. 每一步一個 commit，刪文字的 commit 和加檢查的 commit 分開，方便 review。

這一階段的產物就是第 3 階段的條件 A（刪減後完整的指示與 skills）。

## 3. 盲測消融評估

### 3.1 事先登記（跑任何一次之前）

寫 `$W/prereg.json` 和 `$W/prereg.md`，給使用者確認之後就不能再改：

- **任務**：1–2 個這個 repo 的真實任務，最好是已經修好的 issue，把 repo 退回修之前的 commit，這樣有已知的正確答案。任務要用得到受測的文字（例如會碰到某個 skill 涵蓋的流程）。
- **評分標準**：客觀、可重現的分數，例如 0–10 分：隱藏測試全過 4 分、壓力測試或變體全過 2 分、沒有不相關的改動 1 分、遵守專案規則 3 分（由評審依明列的規則逐條判定）。隱藏測試和壓力測試要先寫好，放在 runner 看不到的地方。
- **自動探測**：一個指令，只跑這個任務的隱藏測試、壓力測試和專案的快速回歸測試。耗時的完整測試套件（例如整本書的測試）不放進探測，除非任務改到它涵蓋的部分，這時只跑相關的章節或子集。登記前在基準版本和參考答案上平行各跑一次，量出單次秒數，估算 `單次秒數 × ⌈候選數 ÷ 平行數⌉` 寫進登記。單次超過 3 分鐘就先縮小探測範圍。探測會平行跑，所以每個候選只能寫自己的目錄：外部測試套件若會在原地產生中間檔（例如在原始碼旁寫 `.s`、`.o`），每個探測要各用一份複本（用環境變數或參數指過去）。驗證方法：在參考答案上同時跑兩份探測，結果要和單獨跑一份相同。
- **刪減規則**，例如：`{"conditions": ["A","C"], "statistic": "median", "margin": 2, "min_replicates": 3}`。意思是較大的文字集合只有在中位數比較小的集合高至少 2 分時才保留。`conditions` 由大到小排列。
- **條件**：預設只比 A 和 C，每個任務 6 次執行。只有在使用者想知道「領域文件和流程 skill 哪個在幫忙」時才加 B。
  - A：第 2 階段之後完整的指示與 skills。
  - B（選用）：只有領域相關的指示（根目錄指示裡講這個專案的部分，加上領域文件；不含流程 skill）。
  - C：只有最精簡的根目錄指示（0 個 skill、沒有額外文件）。

### 3.2 準備條件

1. 從同一個基準 commit 為每個條件開出一個 commit，各自只改受測的文字（刪掉或縮減檔案）。用 `git diff --stat` 確認條件之間只差在這些檔案。
2. 每次執行用全新的 worktree：`git worktree add $W/runs/<cond>-<n> <cond-commit>`。
3. 使用者層級的設定（`~/.claude` 的 CLAUDE.md、skills、plugins）在三個條件之間必須相同，最好完全不載入：用 `--setting-sources project`。

### 3.3 執行（每個條件 3 次）

```bash
cd $W/runs/<cond>-<n>
claude -p "$(cat $W/task.md)" --output-format stream-json --verbose \
  --setting-sources project --model <runner-model> \
  > $W/logs/<cond>-<n>.jsonl
```

- 每次都是全新的 process 與 worktree，不接續 session。
- 所有執行的提示詞完全相同，提示詞裡不提條件。
- 全部同時在背景啟動（每次執行的 worktree 分開），等全部結束再進下一步。

### 3.4 稽核洩漏

每份 log 跑 `$K/audit_transcript.py $W/logs/<cond>-<n>.jsonl --docs $W/inventory.tsv --json`，然後確認：

- 同一條件的 `loaded` 完全相同；不同條件之間，`loaded` 只差在受測的 skills。差了別的東西，那次執行作廢重跑。
- 條件 B、C 的執行沒有讀到它不該有的文件（例如從 git 歷史、其他 worktree 或 `~/.claude` 讀到被刪的 skill）。讀到了就記為洩漏，那次執行作廢。
- 統計每份文件在 A 的 3 次執行中是 `read`、`read-shell`、`invoked`、`named` 還是 `never`。注意：根目錄的 CLAUDE.md／AGENTS.md 由系統自動放進 prompt，不會出現 `read`，它的效果只能從分數看。

### 3.5 盲評

1. 每個條件跑一次 `$K/blind.py <該條件的commit> $W/blind $W/runs/<cond>-*`，全部輸出到同一個 `$W/blind`，得到 `cand-XXXX.diff` 和合併的 `.key.json`。
2. `$K/run_probes.py $W/blind -j <核心數> -- <登記的探測指令，用 {wt} 指 worktree>`，得到每個候選的 `cand-XXXX.probe.txt`（自動探測分數）。總時間明顯超過登記時的估算就停下來查原因，不要乾等。所有候選在同一項都失敗（例如既有測試全部沒過）時，先懷疑探測本身（共用狀態、環境），查清楚再評審。
3. 評審用**和 runner 不同的模型**，每個候選開一個全新的 `claude -p` 執行，全部同時啟動，只給它：評分標準、規則清單、該候選的 diff 與自動探測結果。不給分支名、條件、log 或其他候選。
4. 分數寫進 `scores.tsv` 之後才打開 `.key.json`，換回條件名稱。

## 4. 報告與刪減

1. `$K/score.py $W/prereg.json $W/scores.tsv` 印出評分表與 KEEP／PRUNE。
2. 報告包含：
   - 評分表（每個條件的每次分數、中位數、判定）。
   - 從來沒被打開的文件與 skill（A 的 3 次全是 `never`）。
   - 多出來的文字在哪裡幫了忙、在哪裡造成傷害：找出分數差異來自哪一項評分，再對照 log 裡 agent 讀了什麼、做錯了什麼。
   - 洩漏與作廢的執行。
3. 依判定刪掉 PRUNE 的文字，一個 commit，commit message 附上評分表。規則是事先登記的，不因為結果不如預期而改。
4. 執行中反覆出現的錯誤（兩次以上的同一種錯），回到第 2 階段變成檢查，並證明它在那個錯誤上會失敗。不要寫成新的文字。

## 限制要照實寫進報告

- 每個條件 3 次，雜訊很大。分差在 margin 以內就是「沒有證據說有用」，不是「證明沒用」。
- 只測了 1–2 個任務。沒被任務碰到的文件，只能說「這次沒用到」。
- 評審模型可能從程式風格猜出條件；盲化只能降低這個風險。
