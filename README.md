# agent-docs-ablation

一個 Claude Code skill，用來審查 repo 裡給 agent 看的文字（AGENTS.md、CLAUDE.md、skills、cursor rules、設計文件），只留下真正有用的部分：

1. **盤點**：列出所有 agent 讀得到的文字，把每條陳述分成「重述程式碼」、「可強制執行」、「判斷」三類。
2. **刪減並強制執行**：能用程式檢查的規則改成 lint、測試或型別檢查，再刪掉對應文字。
3. **盲測消融評估**：用完整文字、只有領域文字、最精簡根目錄指示三種條件各跑數次真實任務，盲評打分。
4. **依事先登記的規則刪減**：多出來的文字沒有明顯提高分數，就刪掉。

完整流程見 [SKILL.md](SKILL.md)。

## 腳本

| 檔案 | 用途 |
|---|---|
| `inventory.sh` | 列出 repo 裡 agent 會讀到的文字檔與大小 |
| `audit_transcript.py` | 從 `claude -p` 的 stream-json log 查出一次執行載入了什麼、讀了哪些檔案 |
| `blind.py` | 把各候選 worktree 的 diff 盲化，交給評審 |
| `run_probes.py` | 對每個候選平行跑自動探測（隱藏測試等） |
| `score.py` | 套用事先登記的刪減規則，輸出 KEEP／PRUNE |

## 安裝

```bash
git clone https://github.com/paulboul1013/agent-docs-ablation.git ~/agent-docs-ablation
ln -s ~/agent-docs-ablation ~/.claude/skills/agent-docs-ablation
```

之後在 Claude Code 裡說「審查 agent 文件」或「prune CLAUDE.md」就會觸發這個 skill。
