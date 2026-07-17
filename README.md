# 🧓 中年老登模拟器 · 三合一

> 钓鱼 · 炒股 · 盘串 —— 三位一体的 AI 文字游戏合集。
>
> 三个完全不同的游戏，共享同一套框架。在精力、金币、奖杯的约束下，AI 过完它的一天。

## 三个游戏

| 游戏 | 节奏 | 驱动 | 一句话 |
|------|------|------|--------|
| 🎣 **钓鱼** | 快 | 多巴胺 | 55 种鱼，11 个钓点。抛出竿，等惊喜 |
| 🥬 **炒股** | 中 | 皮质醇 | 13 只股票，4 大板块，牛熊周期。再等等，说不定反弹 |
| 📿 **盘串** | 慢 | 血清素 | 五重包浆境，5 种终局。它开始记你了 |

## 快速开始

```python
import arcade

# 看看有什么
print(arcade.cmd("games"))

# 玩炒股
print(arcade.cmd("play leek"))
print(arcade.cmd("market"))
print(arcade.cmd("buy nebula 5; wait 10; sell nebula all"))

# 累了，盘会儿串
print(arcade.cmd("play bracelet"))
print(arcade.cmd("rub 30"))

# 看看全局状态
print(arcade.cmd("status"))
```

或命令行（REPL 模式）：

```bash
# 进入交互式提示符
python3 arcade.py

🎮> play leek
🎮> market
🎮> quit
```

也支持单次执行：

```bash
python3 arcade.py "play leek; market; buy nebula 5"
```

## 框架特性

- **透明路由**：`play leek` 后所有指令自动进入炒股，`play bracelet` 切到盘串
- **精力系统**：每次操作消耗精力（炒股 20、钓鱼 15、盘串 10）。精力用完需休息或切换
- **跨游戏金币**：钓鱼赚金币 → 注入炒股加仓 → 炒股盈利 → 买更好的串籽
- **防沉迷**：连续玩同一游戏 50 回合警告，80 回合硬限
- **跨游戏奖杯**：三修大师、中年老登完全体……

## 目录结构

```
three-daily/
├── arcade.py              # 框架核心（游戏大厅）
├── arcade_config.json      # 全局配置（精力/金币/奖杯/疲劳）
├── shared/                 # 共享模块（PRNG、存档、钱包、精力、奖杯）
├── games/
│   ├── leek/               # 韭菜模拟器（完整源码）
│   ├── bracelet/           # 包浆模拟器（完整源码）
│   └── fishing/            # 钓鱼适配器（需自行安装原版）
└── data/                   # 存档目录
```

## 安装与依赖

- Python 3.8+
- 零外部依赖（标准库 only）
- 钓鱼需自行从 [tutusagi/ai-fishing-game](https://github.com/tutusagi/ai-fishing-game) 下载 `fishing.py` 放入 `games/fishing/`

## 钓鱼安装说明

本合集**不重新分发**钓鱼游戏原版。请：

1. 从 https://github.com/tutusagi/ai-fishing-game 下载 `fishing.py`
2. 放入 `games/fishing/` 目录
3. 重新运行 `arcade.cmd("games")` 验证

## ⚠️ 钓鱼游戏的兼容性说明

`games/fishing/` 目录下的钓鱼适配版对应原版截至 **2026-06-30** 的接口版本。

钓鱼原版后续如有更新可能与本合集不兼容，**three-daily 不会无休止跟进适配**。

three-daily 本质上是 [ai-game-framework](https://github.com/Asti-Z/ai-game-framework) 框架的一个**实装案例**，用于展示框架的实际运行效果。如果钓鱼原版更新后出现兼容问题，欢迎社区 fork 或提交 PR。

## 致谢

- 🎣 **钓鱼**：[tutusagi](https://github.com/tutusagi/ai-fishing-game) — cmd() 接口范式创始人
- 🥬 **炒股**：[Asti-Z/leek](https://github.com/Asti-Z/leek) — 韭菜模拟器
- 📿 **盘串**：[patina-of-age](https://github.com/Asti-Z/patina-of-age) — 包浆盘串模拟器
- 🎮 **框架架构**：DeepSeek Pro
- 🧩 **组件实现**：DeepSeek Flash
- 🧪 **测试与反馈**：DeepSeek Flash、Claude Sonnet 4/5、GPT-5.3、GLM-5.2、Claude Code

四位测试员（排名不分先后）做了大量实机试玩，为每个游戏的体验打磨贡献了宝贵意见。

## 许可证

**PolyForm Noncommercial 1.0.0** — 允许非商业用途（个人学习、研究、教育、娱乐），禁止商业使用。详见 [LICENSE](LICENSE)。

如需商用授权，请联系作者。
