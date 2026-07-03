"""🎮 arcade — 文字模拟器游戏大厅 v2.0

整合设计：
- 目录 + manifest 驱动（零门槛接入，只需 cmd(text) 函数）
- 奖杯等级制（Lv.1 → Lv.2 → ...）
- 结构化返回协议（游戏可返回 (text, metadata) 元组）
- Wallet / Energy / TrophySystem 辅助类
- 所有配置在 arcade_config.json，支持动态修改

大厅指令：
  help / h              大厅帮助
  status / s            全局状态
  games / g             已安装游戏列表
  play <游戏名>          切换到指定游戏
  trophies / tt         跨游戏奖杯总览
  config [set key val]  查看/修改配置
  new_game              重置共享状态

游戏指令透明路由到当前活跃游戏。返回协议：
  游戏 cmd() 返回 str           → 兼容模式
  游戏 cmd() 返回 (str, dict)   → 从 dict 提取 gold/pts/anxiety
"""

import json, os, sys, re, importlib.util

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_CONFIG_FILE = os.path.join(_BASE_DIR, "arcade_config.json")
_STATE_FILE = os.path.join(_BASE_DIR, "data", "arcade_state.json")
_GAMES_DIR = os.path.join(_BASE_DIR, "games")

# 确保 data 目录存在
os.makedirs(os.path.dirname(_STATE_FILE), exist_ok=True)

from shared.wallet import Wallet
from shared.energy import Energy
from shared.trophies import TrophySystem
from shared.statebus import StateBus

# ═══════════════════════════════════════════
# ── 配置与状态 ──
# ═══════════════════════════════════════════

def _load_config():
    with open(_CONFIG_FILE, "r") as f:
        return json.load(f)

def _default_state():
    cfg = _load_config()
    return {
        "version": 2,
        "gold": cfg["gold"]["initial"],
        "energy": cfg["energy"]["max"],
        "max_energy": cfg["energy"]["max"],
        "active_game": None,
        "game_sessions": {},
        "trophies": {},
        "total_turns": 0,
        "global_day": 1,
        "_last_game_day": {},
        "_daily_log": [],
        "_last_log_day": 0,
        "_retired": False,
        "_energy": {"current": cfg["energy"]["max"], "max": cfg["energy"]["max"]},
        "_gold": cfg["gold"]["initial"],
        "_trophies": {},
        "_moods": {},
    }

def _load_state():
    try:
        with open(_STATE_FILE, "r") as f:
            state = json.load(f)
        # 确保框架字段存在
        state.setdefault("_energy", {"current": 100, "max": 100})
        state.setdefault("_gold", 0)
        state.setdefault("_trophies", {})
        state.setdefault("game_sessions", {})
        return state
    except:
        state = _default_state()
        _save_state(state)
        return state

def _save_state(state):
    with open(_STATE_FILE, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

# ═══════════════════════════════════════════
# ── 游戏发现 ──
# ═══════════════════════════════════════════

def _discover_games():
    games = {}
    if not os.path.isdir(_GAMES_DIR):
        return games
    for name in sorted(os.listdir(_GAMES_DIR)):
        manifest_path = os.path.join(_GAMES_DIR, name, "manifest.json")
        engine_path = os.path.join(_GAMES_DIR, name, "engine.py")
        if os.path.isfile(manifest_path) and os.path.isfile(engine_path):
            with open(manifest_path, "r") as f:
                manifest = json.load(f)
            manifest["_dir"] = os.path.join(_GAMES_DIR, name)
            games[name] = manifest
    return games

def _load_engine(game_name):
    games = _discover_games()
    if game_name not in games:
        return None
    g = games[game_name]
    engine_path = os.path.join(g["_dir"], g.get("module", "engine") + ".py")
    spec = importlib.util.spec_from_file_location(f"arcade_{game_name}", engine_path)
    mod = importlib.util.module_from_spec(spec)
    old_cwd = os.getcwd()
    os.chdir(g["_dir"])
    try:
        spec.loader.exec_module(mod)
    finally:
        os.chdir(old_cwd)
    return mod

# ═══════════════════════════════════════════
# ── 结构化返回协议 ──
# ═══════════════════════════════════════════

def _exec_game_cmd(engine, text):
    """执行游戏指令，支持两种返回格式：
    - str: 纯文本（兼容模式），从 📊 行解析元数据
    - (str, dict): 文本 + 元数据元组
    返回 (text, metadata_dict)
    """
    try:
        result = engine.cmd(text)
    except Exception as e:
        return f"⚠️ 游戏执行出错：{e}", {}

    if isinstance(result, tuple) and len(result) == 2:
        text_out, meta = result
        return text_out, meta

    # 兼容模式：从 📊 JSON 行提取元数据，然后剥离该行（arcade 会追加自己的）
    text_out = str(result)
    meta = {}
    lines = text_out.split("\n")
    clean_lines = []
    for line in lines:
        if line.strip().startswith("📊"):
            try:
                data = json.loads(line.strip()[2:])
                meta.update(data)
            except:
                pass
            continue  # 所有 📊 行都剥离，arcade 统一追加
        clean_lines.append(line)
    return "\n".join(clean_lines).rstrip("\n"), meta

# ═══════════════════════════════════════════
# ── 跨游戏奖杯 ──
# ═══════════════════════════════════════════

def _trophy_checks():
    """跨游戏奖杯的判断逻辑。key=trophy_id, value=check(state) -> bool"""
    def _installed_games():
        return list(_discover_games().keys())

    def _playable_games(state):
        """返回已玩过或可玩的游戏列表（排除了发现但从未成功加载的）"""
        installed = _installed_games()
        sessions = state.get("game_sessions", {})
        # 已玩过的游戏 + 新发现的游戏都算
        return [g for g in installed if sessions.get(g, {}).get("total_turns", -1) >= 0 or g in sessions]

    def played_all(state):
        playable = _playable_games(state)
        if len(playable) < 2: return False
        return all(state.get("game_sessions", {}).get(g, {}).get("total_turns", 0) > 0 for g in playable)

    def deep_engagement(state):
        playable = _playable_games(state)
        if len(playable) < 2: return False
        return all(state.get("game_sessions", {}).get(g, {}).get("total_turns", 0) >= 50 for g in playable)

    def gold_1000(state):
        return state.get("_gold", 0) >= 1000

    def marathon(state):
        return state.get("total_turns", 0) >= 5000

    def zen_trader(state):
        """焦虑从 60+ 降到 30-，且降焦虑期间活跃游戏是 bracelet（盘串镇定）"""
        history = state.get("_mood_history", [])
        # 找真正的峰值（最高 anxiety），避免"70→65→60"时 peak 被不停推到最后一个 ≥60
        peak_val = 0
        peak_turn = -1
        for turn, key, val, game in history:
            if key == "anxiety" and val > peak_val:
                peak_val = val
                peak_turn = turn
        # history 可能漏掉 decay 期间的峰值，用 _peak_anxiety 兜底
        if peak_val < 60:
            peak_val = state.get("_peak_anxiety", 0)
            if peak_val < 60:
                return False
        # peak 之后找 valley（≤30），中间必须全是 bracelet
        for turn, key, val, game in history:
            if key == "anxiety" and val <= 30 and turn > peak_turn and turn - peak_turn <= 20:
                between = [(t, g) for t, k, v, g in history if peak_turn < t <= turn and k == "anxiety"]
                if between and all(g == "bracelet" for _, g in between):
                    return True
        # 兜底：衰减未记录到 history，但当前 _moods 已是谷底
        if StateBus.get(state, "anxiety") <= 30 and peak_turn > 0:
            recent = [(t, g) for t, k, v, g in history if t > peak_turn]
            if not recent or all(g == "bracelet" for _, g in recent):
                return True
        return False

    return {
        "old_man": played_all,
        "triple_crown": deep_engagement,
        "gold_hoarder": gold_1000,
        "marathon": marathon,
        "zen_trader": zen_trader,
    }

def _check_cross_trophies(state):
    cfg = _load_config()
    checks = _trophy_checks()
    all_defs = []
    for t in cfg.get("trophies", []):
        td = dict(t)
        if t["id"] in checks:
            td["check"] = lambda s, c=checks[t["id"]]: c(s)
        all_defs.append(td)
    for name, m in _discover_games().items():
        for t in m.get("trophies", []):
            if not any(x.get("id") == t.get("id") for x in all_defs):
                all_defs.append(t)
    return TrophySystem.check(state, all_defs)

# ═══════════════════════════════════════════
# ── cmd() 主入口 ──
# ═══════════════════════════════════════════

def cmd(text):
    state = _load_state()
    cfg = _load_config()
    games = _discover_games()

    text = text.strip()
    if not text:
        return _state_json(state)

    parts = [p.strip() for p in text.replace("\n", ";").split(";") if p.strip()]
    if len(parts) > 8:
        parts = parts[:8]

    outputs = []
    for part in parts:
        out = _route(part, state, cfg, games)
        if out is not None:
            outputs.append(out)
        StateBus.decay(state)  # 每回合衰减（含大厅指令）
        _save_state(state)

    # 每日日志（global_day 变化时记录，用当天峰值情绪）
    gd = state.get("global_day", 1)
    last_log_day = state.get("_last_log_day", 0)
    if gd > last_log_day:
        active = state.get("active_game", "-")
        peak = state.pop("_day_peak_mood", {})
        mood_summary = ", ".join(f"{k}={int(v)}" for k, v in sorted(peak.items()) if v > 10) or "平静"
        log = state.setdefault("_daily_log", [])
        log.append({"day": gd, "game": active, "mood": mood_summary})
        if len(log) > 366: state["_daily_log"] = log[-366:]
        state["_last_log_day"] = gd
    # 记录当天情绪峰值
    for k, v in StateBus.all(state).items():
        peak = state.setdefault("_day_peak_mood", {})
        if v > peak.get(k, 0):
            peak[k] = v

    # 退休结局（365 天）
    if gd >= 365 and not state.get("_retired") and not any(state.get("_last_game_ended", {}).values()):
        state["_retired"] = True
        outputs.append(_retirement_text(state))

    # 跨游戏奖杯
    new_trophies = _check_cross_trophies(state)
    for td in new_trophies:
        lv = td.get("_new_level", 0)
        lv_str = f" Lv.{lv}" if lv else ""
        outputs.append(f"🏆 解锁奖杯：{td.get('icon','')}{td.get('name','?')}{lv_str} — {td.get('desc','')}")

    _save_state(state)

    result = "\n".join(outputs)
    if result:
        result += "\n"
    result += _state_json(state)
    return result


def _route(part, state, cfg, games):
    words = part.split()
    if not words:
        return None
    c = words[0].lower()
    a = words[1:]

    # ── 大厅指令 ──
    if c in ("help", "h"):
        return _cmd_help(games)
    if c in ("status", "s"):
        return _cmd_status(state, cfg, games)
    if c in ("games", "g"):
        return _cmd_list_games(games, state)
    if c == "play":
        return _cmd_play(a, state, games)
    if c in ("trophies", "tt"):
        return _cmd_trophies(state, cfg)
    if c == "sleep":
        return _cmd_sleep(state)
    if c == "dream":
        return _cmd_dream(state)
    if c == "calendar":
        return _cmd_calendar(state)
    if c == "config":
        return _cmd_config(a, cfg)
    # ── 游戏指令 ──
    active = state.get("active_game")

    # new_game：有活跃游戏时透传给游戏；无活跃游戏时重置 arcade
    if c == "new_game":
        if not active:
            return _cmd_reset(state)
        # 有活跃游戏 → 继续往下路由到游戏

    if not active:
        return "⚠️ 没有活跃游戏。请先 play <游戏名> 选择一个游戏。"

    manifest = games.get(active)
    if not manifest:
        return f"⚠️ 游戏 '{active}' 未安装。"

    # 免费指令检查
    free_cmds = manifest.get("shared", {}).get("free_commands", [])
    cmd_root = words[0].lower()
    is_free = cmd_root in free_cmds or cmd_root in ("status", "look", "journal", "whispers", "help", "s", "h", "l", "n", "t", "od", "wl", "cp", "ach", "tt", "sm", "cy", "j", "hx", "ws")

    # ── 防沉迷：大厅级每日上限 ──
    session_cfg = cfg.get("session", {})
    if session_cfg.get("enabled", False):
        daily = state.get("daily_turns", 0)
        daily_max = session_cfg.get("daily_max_turns", 300)
        if daily >= daily_max and not is_free:
            msg = session_cfg.get("overlimit_message", "🌙 今天玩够了。").format(turns=daily, max=daily_max)
            return msg

    # ── 防沉迷：游戏级连续操作疲劳 ──
    fatigue = manifest.get("shared", {}).get("fatigue", {})
    sess = state.setdefault("game_sessions", {}).setdefault(active, {"total_turns": 0})
    consec = sess.setdefault("consecutive_turns", 0)
    fatigue_warning = ""
    if fatigue:
        max_turns = fatigue.get("max_consecutive_turns", 0)
        warn_at = fatigue.get("warning_at", 0)
        # 冷却倒数（先减，再检查——避免硬限重置冷却）
        cd = sess.get("_cooldown_left", 0)
        if cd > 0:
            if is_free:
                sess["_cooldown_left"] = cd - 1
                if sess["_cooldown_left"] == 0:
                    sess["consecutive_turns"] = 0
                    consec = 0  # 同步局部变量，避免下次用旧值重设冷却
            if not is_free:
                return f"⏳ 冷却中，还剩 {cd} 回合。试试 status/dream/calendar 打发时间。"
        if max_turns > 0 and consec >= max_turns and sess.get("_cooldown_left", 0) == 0:
            sess["_cooldown_left"] = fatigue.get("cooldown_turns", 10)
            return f"🚫 你已经连续玩了 {consec} 回合{manifest.get('title', active)}。冷却 {sess['_cooldown_left']} 回合。\n💡 试试 play fishing 或 play bracelet 换换脑子。"
        if warn_at > 0 and consec + 1 == warn_at:
            fatigue_warning = "\n" + fatigue.get("warning_text", "⚠️ 已经玩了 {turns} 回合了。").format(turns=consec)

    # 精力恢复（在上次操作后恢复）
    Energy.restore(state, cfg.get("energy", {}).get("regen_per_turn", 0.5))

    # game_over 的游戏不扣精力，但 new_game 放行
    if not is_free and state.get("_last_game_ended", {}).get(active) and cmd_root != "new_game":
        return f"🌱 {manifest.get('title', active)} 已经结束了。请 new_game 重开，或 play 其他游戏。"
    if cmd_root == "new_game":
        state.setdefault("_last_game_ended", {})[active] = False

    # 精力消耗
    if not is_free:
        energy_cost = cfg.get("energy", {}).get("costs", {}).get(active, 10)
        ok, err = Energy.consume(state, energy_cost)
        if not ok:
            return err

    if not is_free:
        state["daily_turns"] = state.get("daily_turns", 0) + 1
        sess["consecutive_turns"] = consec + 1
        state["total_turns"] = state.get("total_turns", 0) + 1
        sess["total_turns"] += 1

    # 执行游戏指令
    engine = _load_engine(active)
    if not engine or not hasattr(engine, "cmd"):
        return f"⚠️ 游戏 '{active}' 引擎加载失败。"

    game_text, meta = _exec_game_cmd(engine, part)

    # 记录游戏是否已结束（ended字段）
    if meta.get("ended") == True or meta.get("ended") == "true":
        state.setdefault("_last_game_ended", {})[active] = True
    elif "new_game" in part.lower() or meta.get("day") == 1:
        state.setdefault("_last_game_ended", {})[active] = False

    # 结构化协议：从 meta 收集产物
    if "gold" in meta:
        Wallet.add(state, meta["gold"])
    elif "pnl" in meta:
        # 炒股盈利 → 金币（每100利润 = 1金币）
        pnl_str = str(meta["pnl"]).replace("+", "")
        try:
            pnl = float(pnl_str)
            delta = max(0, int((pnl - state.get("_last_leek_pnl", 0)) / 100))
            if delta > 0:
                Wallet.add(state, delta)
                state["_last_leek_pnl"] = pnl
        except:
            pass
    elif "pts" in meta:
        # 钓鱼点数 → 金币（10点 = 1金币）
        pts = int(meta["pts"])
        delta = (pts - state.get("_last_fishing_pts", 0)) // 10
        if delta > 0:
            Wallet.add(state, delta)
            state["_last_fishing_pts"] = pts

    # StateBus: 从 meta 推断情绪（衰减移到 cmd() 主循环，确保大厅指令也衰减）
    if "pnl" in meta:
        try:
            pnl_str = str(meta["pnl"]).replace("+", "")
            pnl = float(pnl_str)
            if pnl < -30: StateBus.set(state, "anxiety", StateBus.get(state, "anxiety") + 20, active)
            elif pnl > 30: StateBus.set(state, "anxiety", StateBus.get(state, "anxiety") - 5, active)
            elif pnl > 100: StateBus.set(state, "calm", StateBus.get(state, "calm") + 10, active)
        except: pass
    if "patina_pct" in meta:
        try:
            patina = float(meta["patina_pct"])
            if patina > 50: StateBus.set(state, "calm", min(100, StateBus.get(state, "calm") + 5), active)
        except: pass

    # 统一时间轴：累加游戏内经过的天数
    if "day" in meta:
        game_day = int(meta["day"])
        last_days = state.setdefault("_last_game_day", {})
        prev = last_days.get(active, 1)  # 游戏起始日统一为 1
        delta = max(0, game_day - prev)
        state["global_day"] = state.get("global_day", 1) + delta
        last_days[active] = game_day

    if fatigue_warning:
        game_text += fatigue_warning
    return game_text


# ═══════════════════════════════════════════
# ── 大厅指令实现 ──
# ═══════════════════════════════════════════

def _cmd_help(games):
    lines = [
        "🎮 arcade v2.0 · 文字模拟器游戏大厅",
        f"已安装：{len(games)} 个游戏",
        "",
        "── 大厅 ──",
        "  help / h · status / s · games / g · play <游戏>",
        "  trophies / tt · config [set k v] · new_game",
        "",
        "── 游戏指令（透明路由）──",
        "  play leek 之后，buy nebula 5 → 韭菜模拟器",
        "  批处理：play leek; buy nebula 5; wait 10; sell nebula all",
    ]
    if games:
        lines.append("")
        lines.append("── 已安装 ──")
        for name, m in games.items():
            icon = m.get("icon", "🎲")
            lines.append(f"  {icon} {m.get('title', name)} — {m.get('desc', '')[:50]}")
    return "\n".join(lines)


def _cmd_status(state, cfg, games):
    active = state.get("active_game", "-")
    active_label = ""
    if active and active in games:
        active_label = f"{games[active].get('icon','')}{games[active].get('title', active)}"

    cur_e, max_e = Energy.get(state)
    lines = [
        "🎮 【大厅】",
        f"第 {state.get('global_day', 1)} 天",
        f"金币：{Wallet.balance(state)} 💰",
        f"精力：{cur_e}/{max_e} ⚡",
        f"活跃：{active_label or active}",
        f"回合：{state.get('total_turns', 0)} ｜ 奖杯：{TrophySystem.count(state)}",
    ]

    moods = StateBus.all(state)
    if moods:
        icons = {"anxiety": "😰", "calm": "🧘"}
        mood_str = "  ".join(f"{icons.get(k, '•')}{k}={int(v)}" for k, v in sorted(moods.items()) if v > 10)
        if mood_str:
            lines.append(f"情绪：{mood_str}")

    sessions = state.get("game_sessions", {})
    if sessions:
        lines.append("")
        for gname, sess in sessions.items():
            gm = games.get(gname, {})
            lines.append(f"  {gm.get('icon','🎲')} {gm.get('title', gname)}：{sess.get('total_turns', 0)} 回合")
    return "\n".join(lines)


def _cmd_list_games(games, state):
    if not games:
        return "📭 没有安装任何游戏。请将游戏放入 games/ 目录。"
    active = state.get("active_game")
    cfg = _load_config()
    lines = ["🎲 【游戏列表】"]
    for name, m in games.items():
        mark = " ◀ 当前" if name == active else ""
        cost = cfg.get("energy", {}).get("costs", {}).get(name, "?")
        lines.append(f"  {m.get('icon','🎲')} {m.get('title', name)}{mark} — 精力：{cost}")
        lines.append(f"     {m.get('desc', '')[:60]}")
    return "\n".join(lines)


_WELCOME_BACK = {
    "fishing": "🎣 欢迎回来钓鱼！湖面波光粼粼，浮标在等你。",
    "leek": "🥬 欢迎回来看盘！K线跳动的感觉，是不是有点像心跳？",
    "bracelet": "📿 欢迎回来盘串。串在手里，日子在心里。",
}

def _cmd_play(a, state, games):
    if not a:
        return "格式：play <游戏名>。用 games 查看可选游戏。"
    name = a[0].lower()
    if name not in games:
        return f"未安装 '{name}'。可选：{', '.join(games.keys())}"

    # 重置旧游戏的连续操作计数
    old_active = state.get("active_game")
    if old_active and old_active in state.get("game_sessions", {}):
        state["game_sessions"][old_active]["consecutive_turns"] = 0

    state["active_game"] = name
    state.setdefault("game_sessions", {}).setdefault(name, {"total_turns": 0, "consecutive_turns": 0})
    m = games[name]

    welcome = _WELCOME_BACK.get(name, "")
    lines = [f"🎮 已切换到 {m.get('icon','')}{m.get('title', name)}。"]
    if welcome:
        lines.append(welcome)
    lines.append(m.get('desc', ''))
    return "\n".join(lines)


def _cmd_trophies(state, cfg):
    all_trophies = []
    for t in cfg.get("trophies", []):
        all_trophies.append(t)
    for name, m in _discover_games().items():
        for t in m.get("trophies", []):
            if not any(x.get("id") == t.get("id") for x in all_trophies):
                all_trophies.append(t)

    earned = state.get("_trophies", {})
    lines = [f"🏆 【奖杯】{len(earned)}/{len(all_trophies)}"]
    for t in all_trophies:
        tid = t["id"]
        if tid in earned:
            lv = earned[tid].get("level", 0)
            lv_str = f" Lv.{lv}" if lv else ""
            lines.append(f"  ✅ {t.get('icon','')}{t.get('name','?')}{lv_str}")
        else:
            lines.append(f"  🔒 {t.get('icon','')}{t.get('name','?')} — {t.get('desc','')[:40]}")
    return "\n".join(lines)


def _cmd_config(a, cfg):
    if not a:
        return f"当前配置：\n{json.dumps(cfg, ensure_ascii=False, indent=2)}"
    if a[0] == "set" and len(a) >= 3:
        key = a[1]
        val = a[2]
        keys = key.split(".")
        target = cfg
        for k in keys[:-1]:
            if k not in target:
                target[k] = {}
            target = target[k]
        try:
            target[keys[-1]] = float(val) if "." in val else (int(val) if val.lstrip("-").isdigit() else val)
        except:
            target[keys[-1]] = val
        with open(_CONFIG_FILE, "w") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        return f"⚙️ {key} = {val}"
    return "格式：config 或 config set <key> <val>"


def _cmd_reset(state):
    new_state = _default_state()
    state.clear()
    state.update(new_state)
    _save_state(state)
    return "🔄 共享状态已重置。"


_DREAMS = {
    "anxiety_high": [
        "你梦见 K 线图变成了一条大鱼。你盯着浮标——浮标在涨。你提竿，竿断了。闹钟响了。",
        "梦里全是红色的数字。你在一个交易所大厅里跑，每个屏幕都在跌。跑到门口，门锁了。",
        "你梦见自己站在天台上。不是要跳——是在看风景。风吹过来，你手里还捏着手机，屏幕上量子星河 -15%。",
        "梦见自己在一个巨大的钟表里。每一格都是一根 K 线。你在秒针上跑，永远到不了分针。",
        "你梦见手里同时握着竿、手机、和珠子。三样东西都在往下掉。你想接住。手不够用。",
        "梦里有人对你说：'跌了。'你问什么时候涨。他不说话。你醒了。窗外在下雨。",
    ],
    "calm_high": [
        "你梦见自己变成了一串珠子。有人在盘你。不紧不慢，一圈一圈。很舒服。",
        "梦里湖面安静。浮标一动不动。你也不动。就这样待了一夜。",
        "你梦见一片竹林。风吹过来，竹叶沙沙响。你手里什么都没有，但你觉得很满。",
        "梦见自己坐在一个没有门也没有窗的房间里。但墙是暖的。你靠着墙，觉得自己哪也不用去。",
        "你梦见一条很慢的河。河面上浮着珠子。你蹲下来看——每一粒都是你盘过的。",
        "梦见自己在盘一串看不见的珠子。手在动。什么也没有。但你清楚它在。",
    ],
    "neutral": [
        "一夜无梦。醒来的时候窗帘缝里透进来一点光。你想不起来昨天做了什么，但感觉还好。",
        "梦很碎。一会儿是办公室的饮水机，一会儿是公交车的窗。醒来什么都不记得。",
        "你做了一个很长的梦，梦里你在做一个游戏。游戏里的人在钓鱼、炒股、盘串。醒了。",
        "梦见自己在下棋。对面的人也是自己。棋下完了，你起身。棋盘是空的。",
        "夜里醒了一次。窗外有猫叫。你翻了个身，又睡过去了。早上起来忘了这件事。",
        "你梦见自己在写日记。写满了三页。醒来只记得最后一句话：'今天过得不错。'",
    ],
}

def _cmd_sleep(state):
    gd = state.get("global_day", 1)
    cur_e, max_e = Energy.get(state)
    if cur_e >= max_e:
        return "你还不困。精力充沛着呢。"
    state["global_day"] = gd + 1
    Energy.restore(state, max_e - cur_e)
    active = state.get("active_game", "-")
    game_names = {"leek": "🥬", "bracelet": "📿", "fishing": "🎣"}
    icon = game_names.get(active, "")
    return f"😴 睡了一觉。精力回满。{icon} 第 {gd + 1} 天。"


def _cmd_dream(state):
    gd = state.get("global_day", 1)
    anxiety = StateBus.get(state, "anxiety")
    calm = StateBus.get(state, "calm")
    idx = hash(f"dream_{gd}") % 6
    if anxiety > 50:
        dream = _DREAMS["anxiety_high"][idx]
    elif calm > 50:
        dream = _DREAMS["calm_high"][idx]
    else:
        dream = _DREAMS["neutral"][idx]
    return f"🌙 第 {gd} 天 · 梦境\n\n{dream}"


def _cmd_calendar(state):
    log = state.get("_daily_log", [])
    if not log:
        return "📅 还没有任何记录。先玩点什么吧。"
    lines = [f"📅 日历 · 共 {len(log)} 天"]
    # 显示最近 14 天
    for entry in log[-14:]:
        d = entry["day"]
        g = entry["game"] or "-"
        m = entry["mood"]
        game_icons = {"leek": "🥬", "bracelet": "📿", "fishing": "🎣"}
        icon = game_icons.get(g, "🎲")
        lines.append(f"  Day {d:>3d}  {icon} {m}")
    gd = state.get("global_day", 1)
    if gd >= 365:
        lines.append(f"\n🌅 第 {gd} 天。你在这里已经一年了。")
    return "\n".join(lines)


def _retirement_text(state):
    sessions = state.get("game_sessions", {})
    fish_turns = sessions.get("fishing", {}).get("total_turns", 0)
    leek_turns = sessions.get("leek", {}).get("total_turns", 0)
    bracelet_turns = sessions.get("bracelet", {}).get("total_turns", 0)
    return (
        f"\n🌅 第 365 天。\n\n"
        f"你在这里过了一年。\n"
        f"钓了 {fish_turns} 次鱼，看了 {leek_turns} 次盘，盘了 {bracelet_turns} 次串。\n\n"
        f"你把竿收进储藏室，把账户清空，把串送给侄子。\n"
        f"你说：够了。\n\n"
        f"它从种子来，回到土里去。中间陪你走了这一段。够了。"
    )


def _state_json(state):
    cur_e, max_e = Energy.get(state)
    active_name = state.get("active_game") or "-"
    return (
        f'📊 {{"gold": {Wallet.balance(state)}, "energy": "{cur_e}/{max_e}", '
        f'"active": "{active_name}", '
        f'"day": {state.get("global_day", 1)}, '
        f'"turns": {state.get("total_turns", 0)}, '
        f'"trophies": {TrophySystem.count(state)}}}'
    )


# ═══════════════════════════════════════════
# ── 入口 ──
# ═══════════════════════════════════════════
if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(cmd(" ".join(sys.argv[1:])))
    else:
        print(cmd("help"))
        print("\n💡 输入指令开始玩。quit / exit / q 退出。\n")
        while True:
            try:
                user = input("🎮> ").strip()
                if not user: continue
                if user.lower() in ("quit", "exit", "q"):
                    print("👋 下次再来。")
                    break
                print(cmd(user))
            except (KeyboardInterrupt, EOFError):
                print("\n👋 下次再来。")
                break
