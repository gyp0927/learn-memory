# learn-memory

[中文](README.md) | [English](README.en.md)

> 装到任何 agent 上的学习记忆教练 —— 通用知识卡片 + 遗忘曲线调度 + AI 现场出题判分。

**你负责学，它负责记住你什么时候该复习。**

学单词、背概念、记代码 API、啃教材 —— 卡片内容不限领域。agent 当教练：出题、判分、答错即时讲解；复习时间由 SM-2 算法确定性调度，存在你本地的 SQLite 里。

## 为什么不用现成的？

| | 百词斩类 App | Anki | learn-memory |
|---|---|---|---|
| 内容 | 只有内置单词书 | 任意，但要自己制卡、自己判分 | **任意，AI 帮你制卡、出题、判分、讲解** |
| 交互 | 选择题 | 翻卡自评 | **对话式：像真人教练考你** |
| 接入 | 封闭 App | 封闭 App | **任何 MCP agent 即插即用** |
| 数据 | 在厂商服务器 | 本地 | **本地 SQLite 单文件，永远是你的** |

## 特性

- 🧠 **SM-2 间隔重复调度** —— 经典算法，确定性执行，FSRS 升级接口已预留
- 🤖 **任何 MCP agent 即插即用** —— Claude Code / Hermes / Cursor / 任何支持 MCP 的客户端
- 💬 **AI 当教练** —— 现场出题、按 0-5 判分、答错即时讲解、抽样追问"为什么"
- 📦 **本地优先** —— 零云依赖、零账号、零遥测；备份 = 复制一个文件
- 🔁 **JSON 导入导出** —— 换 agent、换设备，数据跟着走

## 工作原理

```
┌──────────────┐    MCP (stdio)    ┌────────────────┐
│  任意 agent   │ ←──────────────→ │   server.py    │
│ (Claude Code  │                  │  ├─ due_get    │──→ SQLite
│  Hermes …)   │                  │  ├─ review     │    data/learn.db
└──────┬───────┘                  │  └─ stats      │
       │ SKILL.md（教学法）         └────────────────┘
       ▼
  出题 → 用户回答 → 判分(0-5) → 讲解 → 调度更新
```

分工：**SKILL.md 管教学法**（何时考、怎么出题、怎么判分讲解），**MCP server 管确定性的活**（存储、调度、统计）——复习日期由程序算，不由 LLM 即兴发挥。

## 快速开始

### 1. 克隆并安装

```bash
git clone https://github.com/gyp0927/learn-memory.git
cd learn-memory
pip install -r requirements.txt
```

### 2. 接入你的 agent

任何 MCP 客户端的通用配置：

```json
{
  "mcpServers": {
    "learn-memory": {
      "command": "python",
      "args": ["/absolute/path/to/learn-memory/server.py"]
    }
  }
}
```

Claude Code 一条命令：

```bash
claude mcp add -s user learn-memory -- python /absolute/path/to/learn-memory/server.py
```

然后把 `SKILL.md` 放进 agent 的 skills 目录（Claude Code 为 `~/.claude/skills/learn-memory/SKILL.md`），教学法生效。

### 3. 开始学习

```
你：考考我
AI：今天有 3 张待复习。第 1 张 —— abandon 是什么意思？
你：放弃
AI：✓ 完全正确（评分 5，明天再见）。第 2 张 —— ephemeral？
你：想不起来
AI：✓ 记下来了（评分 0）。ephemeral = 短暂的、转瞬即逝的。
    记法：ephemera 指短命的东西，-al 形容词后缀。30 秒后再考你一次。
```

首次接入会问三个问题（每天新卡量 / 目标 / 当前水平），存进学习者画像。

## CLI（管理/调试）

```bash
python cli.py init                          # 初始化数据库
python cli.py deck add 英语词汇              # 建卡片组
python cli.py card add 英语词汇 "abandon" "放弃"   # 加卡
python cli.py due                           # 看今天到期
python cli.py review 1 5                    # 提交评分（0-5）
python cli.py stats                         # 统计
python cli.py export                        # 导出 JSON 备份
python cli.py import backup.json            # 导入（去重合并）
python cli.py profile show                  # 查看画像
```

## MCP 工具集

| 工具 | 作用 |
|---|---|
| `deck_create` / `deck_list` | 建 / 列卡片组（含到期数） |
| `card_add` / `card_add_bulk` | 加卡 / 批量加卡 |
| `due_get` | 取今天到期（含从未复习的新卡） |
| `review_submit` | 提交评分 0-5，返回新调度 |
| `stats_get` | 总数 / 掌握分布 / 今日活动 / 连续天数 / 正确率 / 7 天预测 |
| `profile_get` / `profile_update` | 学习者画像（日新卡量 / 目标 / 水平） |
| `export_data` / `import_data` | JSON 导出 / 导入（按内容去重合并） |

## 调度算法

SM-2：

```
EF' = EF + (0.1 - (5-q) × (0.08 + (5-q) × 0.02))    # 易度因子，下限 1.3
间隔：第 1 次成功 1 天 → 第 2 次 6 天 → 之后 interval × EF'
评分 < 3：repetitions 归零、间隔重置 1 天（lapse）
```

状态机：

```
new ──首次评分──→ learning ──间隔 > 21 天──→ mastered
                     ↑                          │
                     └──────── 评分 < 3 ─────────┘
```

评分标准（agent 按此把用户回答映射成 0-5）：5 瞬时想起 / 4 稍作犹豫 / 3 费力但正确 / 2 提示后想起 / 1 看到答案才恍然 / 0 完全空白。

想升级 FSRS 只需替换 `srs.py::update`，调用方接口不变。

## 项目结构

```
learn-memory/
├── server.py      # MCP server 入口（stdio，11 个工具）
├── srs.py         # SM-2 调度引擎
├── db.py          # SQLite 存储层
├── cli.py         # 命令行工具
├── SKILL.md       # agent 教学法（行为指南）
├── test_smoke.py  # MCP 连接冒烟测试
└── data/          # 运行时生成：learn.db、exports/
```

## 数据与隐私

- 所有数据在本机 `data/learn.db`（SQLite 单文件）
- 无网络请求、无遥测、无账号体系
- 备份：复制 `data/learn.db`，或 `python cli.py export`

## Roadmap

- [ ] FSRS 调度器（更精准的记忆稳定性建模）
- [ ] 图片 / 音频卡片
- [ ] 多设备同步（HTTP 传输模式）
- [ ] 遗忘曲线可视化
