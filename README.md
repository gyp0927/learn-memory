# learn-memory

装到任何 agent 上的学习记忆教练：**通用知识卡片 + 遗忘曲线调度 + AI 现场出题判分**。

- 数据：本地 SQLite 单文件（`data/learn.db`），零云依赖
- 调度：SM-2 算法（间隔重复），预留 FSRS 升级
- 形态：MCP server（干活）+ SKILL.md（教学法）

## 结构

```
E:\mem\
├── server.py      MCP server 入口（stdio）
├── srs.py         SM-2 调度引擎
├── db.py          SQLite 存储层
├── cli.py         命令行工具（调试/管理）
├── SKILL.md       agent 行为指南（教学法）
├── requirements.txt
└── data/          运行时生成（learn.db / exports/）
```

## 接入（任意 MCP 客户端）

```json
{
  "mcpServers": {
    "learn-memory": {
      "command": "E:\\python\\python.exe",
      "args": ["E:\\mem\\server.py"]
    }
  }
}
```

Claude Code 也可用命令：

```bash
claude mcp add learn-memory -- E:\python\python.exe E:\mem\server.py
```

再把 `E:\mem\SKILL.md` 放进 agent 能加载 skills 的目录（如 `~/.claude/skills/learn-memory/SKILL.md`），教学法才会生效。

## CLI 快速验证

```bash
cd E:\mem
python cli.py init
python cli.py deck add 英语词汇
python cli.py card add 英语词汇 "abandon" "放弃"
python cli.py due
python cli.py review 1 5
python cli.py stats
python cli.py export
```

## MCP 工具集

| 工具 | 作用 |
|---|---|
| `deck_create` / `deck_list` | 建/列卡片组 |
| `card_add` / `card_add_bulk` | 加卡 |
| `due_get` | 取今天到期（含新卡） |
| `review_submit` | 提交评分 0-5，返回新调度 |
| `stats_get` | 总数/掌握分布/今日活动/连续天数/正确率/7 天预测 |
| `profile_get` / `profile_update` | 学习者画像（日新卡量/目标/水平） |
| `export_data` / `import_data` | JSON 导出/导入（去重合并） |

## 算法

SM-2：
- `EF' = EF + (0.1 - (5-q)(0.08 + (5-q)·0.02))`，下限 1.3
- 间隔：第 1 次成功 1 天 → 第 2 次 6 天 → 之后 `interval × EF`
- 评分 < 3：repetitions 归零、间隔重置 1 天（lapse）
- 状态：new → learning → mastered（间隔 > 21 天）

想升级 FSRS 时只改 `srs.py::update`，接口不变。
