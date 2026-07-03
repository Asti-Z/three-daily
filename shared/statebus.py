"""跨游戏状态总线 — 情绪/状态在游戏间传递的侧信道

游戏通过 📊 尾行上报状态（如 leek 的 pnl → 焦虑），StateBus 存储并衰减。
其他游戏在 cmd() 前查询 StateBus，获取来自其他游戏的情绪影响。

使用方式：
  StateBus.set(state, "anxiety", 75)   # 游戏上报
  v = StateBus.get(state, "anxiety")    # 游戏查询
  StateBus.decay(state)                 # 每回合衰减（框架自动调用）
"""

class StateBus:
    @staticmethod
    def get(state, key, default=0):
        return state.get("_moods", {}).get(key, default)

    @staticmethod
    def set(state, key, value, active_game=None):
        old = state.get("_moods", {}).get(key, 0)
        value = max(0, min(100, int(value)))
        moods = state.setdefault("_moods", {})
        moods[key] = value
        # 跟踪峰值（decay 不记录 history 时的兜底）
        if key == "anxiety":
            state["_peak_anxiety"] = max(state.get("_peak_anxiety", 0), value)
        # 记录显著变化（>5）到历史，用于奖杯的情绪弧线检测
        if abs(value - old) > 5 and active_game:
            history = state.setdefault("_mood_history", [])
            history.append((state.get("global_day", 1), key, value, active_game))
            if len(history) > 50:
                state["_mood_history"] = history[-50:]

    @staticmethod
    def decay(state):
        """非线性衰减：高强度快速消退，低强度缓慢消退（余悸）"""
        moods = state.get("_moods", {})
        for k in list(moods.keys()):
            v = moods[k]
            if v > 50:   rate = 3
            elif v > 20: rate = 1
            else:        rate = 0.3
            moods[k] = max(0, v - rate)

    @staticmethod
    def all(state):
        return dict(state.get("_moods", {}))
