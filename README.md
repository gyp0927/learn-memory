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
- 🔁 **学习步骤（learning steps）** —— 新卡答错，10 分钟后当天重考（最多连续 3 次），学得快也记得牢
- 🎯 **新卡额度程序强制** —— 每天最多 N 张新卡由 server 按今日已学量算余额，不靠 agent 自觉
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

## 什么时候会触发复习？

诚实说明：**skill 不是会话常驻的**。SKILL.md 描述的是"用户表达学习/复习意图时"的流程（"考考我""复习单词""今天学点什么"），agent 匹配到意图才加载它。

想让它**自动**在每个会话开场提醒你有多少卡到期，配一个 SessionStart hook（Claude Code 示例，写入 `~/.claude/settings.json`）：

```json
{
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python /absolute/path/to/learn-memory/cli.py due --limit 1"
          }
        ]
      }
    ]
  }
}
```

hook 的输出会注入会话上下文，agent 一开场就看到"今天 N 张到期"，自然会问你要不要开始。不配 hook 也完全可用，只是需要你主动说"考考我"。

## 快速开始

### 方式 A：uvx 一条命令（推荐，免 clone）

```bash
# 直接跑（uv 会自动装依赖）
uvx --from git+https://github.com/gyp0927/learn-memory learn-memory-mcp
```

接入 MCP 客户端：

```json
{
  "mcpServers": {
    "learn-memory": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/gyp0927/learn-memory", "learn-memory-mcp"]
    }
  }
}
```

Claude Code 一条命令：

```bash
claude mcp add -s user learn-memory -- uvx --from git+https://github.com/gyp0927/learn-memory learn-memory-mcp
```

### 方式 B：clone 到本地（方便改代码）

```bash
git clone https://github.com/gyp0927/learn-memory.git
cd learn-memory
pip install -r requirements.txt
```

MCP 配置：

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

Claude Code：

```bash
claude mcp add -s user learn-memory -- python /absolute/path/to/learn-memory/server.py
```

### 安装教学法（SKILL.md）

```bash
python cli.py install-skill                       # 默认装到 ~/.claude/skills/learn-memory/
python cli.py install-skill --target <skills目录>  # 其他 agent 的 skills 目录
```

SKILL.md 以仓库为唯一来源；升级后重跑一次 `install-skill` 即可同步，不会出现两份漂移。

### 开始学习

```
你：考考我
AI：今天有 3 张待复习。第 1 张 —— abandon 是什么意思？
你：放弃
AI：✓ 完全正确（评分 5，明天再见）。第 2 张 —— ephemeral？
你：想不起来
AI：✓ 记下来了（评分 0）。ephemeral = 短暂的、转瞬即逝的。
    记法：ephemera 指短命的东西，-al 形容词后缀。这张 10 分钟后我再考你一次。
```

首次接入会问三个问题（每天新卡量 / 目标 / 当前水平），存进学习者画像。

## CLI（管理/调试）

```bash
python cli.py init                              # 初始化数据库
python cli.py deck add 英语词汇                  # 建卡片组
python cli.py card add 英语词汇 "abandon" "放弃"  # 加卡（自动去重 + 答案泄漏自检）
python cli.py due                               # 看今天到期（含新卡额度）
python cli.py due --max-new 5 --max-review 20   # 覆盖新卡/复习上限
python cli.py review 1 5                        # 提交评分（0-5）
python cli.py review 1 2 --idem abc-123         # 带幂等键，重试安全
python cli.py history 1                         # 看一张卡的完整复习史
python cli.py stats                             # 统计
python cli.py export                            # 导出 JSON 备份
python cli.py import backup.json                # 导入（去重合并）
python cli.py profile show                      # 查看画像
python cli.py install-skill                     # 同步 SKILL.md 到 skills 目录
```

## MCP 工具集

| 工具 | 作用 |
|---|---|
| `deck_create` / `deck_list` | 建 / 列卡片组（含到期数） |
| `card_add` / `card_add_bulk` | 加卡 / 批量加卡（去重 + 拒绝空卡、正反面相同、答案泄漏） |
| `due_get` | 取到期卡；新卡额度默认 = 画像日限 − 今日已学，可用 `max_new`/`max_review` 覆盖；返回 `due_total`/`new_total`/`review_total`/`new_budget_left`/`truncated` |
| `review_submit` | 提交评分 0-5，返回新调度；低分卡返回 `learning_step_retry: true`（10 分钟后重考）；可传 `idempotency_key` 使重试不会重复计分 |
| `history_get` | 一张卡的完整复习史：每次评分、EF/间隔轨迹、lapse 数 |
| `stats_get` | 总数 / 掌握分布 / 今日活动 / 连续天数 / 正确率 / 7 天预测（区分重考）/ 最易忘卡排行 |
| `profile_get` / `profile_update` | 学习者画像（日新卡量 / 目标 / 水平） |
| `export_data` / `import_data` | JSON 导出 / 导入（按内容去重合并） |

## 调度算法

SM-2：

```
EF' = EF + (0.1 - (5-q) × (0.08 + (5-q) × 0.02))    # 易度因子，下限 1.3
间隔：第 1 次成功 1 天 → 第 2 次 6 天 → 之后 interval × EF'
评分 < 3：repetitions 归零、间隔重置 1 天（lapse）
```

学习步骤：新卡或学习期卡片评分 < 3 时，不直接按天调度，而是 **10 分钟后**重新到期（当天最多连续 3 次），通过（≥3 分）后才进入正常的按天 SM-2 排队。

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
├── server.py      # MCP server 入口（stdio，12 个工具）
├── srs.py         # SM-2 调度引擎
├── db.py          # SQLite 存储层（WAL + busy_timeout + schema 迁移）
├── cli.py         # 命令行工具（含 install-skill）
├── SKILL.md       # agent 教学法（行为指南，唯一来源）
├── test_srs.py    # SM-2 单元测试（10 用例）
├── test_db.py     # 存储层单元测试（17 用例，临时库隔离）
├── test_smoke.py  # MCP 连接冒烟测试
├── .github/workflows/ci.yml  # CI：3.10/3.12 单测 + wheel 构建
└── data/          # 运行时生成：learn.db、exports/
```

## 数据与隐私

- 所有数据在本机 `data/learn.db`（SQLite 单文件）
- 数据目录可用环境变量 `LEARN_MEMORY_DATA_DIR` 改到别处
- 无网络请求、无遥测、无账号体系
- 备份：复制 `data/learn.db`，或 `python cli.py export`
- 多 agent 并发访问已用 WAL + busy_timeout 兜底
- **时间按本机本地时区记录**：适合单机使用；换机器或改时区会导致"今天"边界错位。跨设备同步（Roadmap）会改用 UTC 存储

## Roadmap

- [ ] FSRS 调度器（更精准的记忆稳定性建模）
- [ ] 图片 / 音频卡片
- [ ] 多设备同步（HTTP 传输模式）
- [ ] 遗忘曲线可视化
