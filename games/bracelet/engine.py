"""bracelet 引擎包装"""
import sys, os, json
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path: sys.path.insert(0, _HERE)
import bracelet as _bracelet

def cmd(text):
    result = _bracelet.cmd(text)
    words = text.strip().split()
    if words and words[0].lower() == "sell":
        # 卖串 → 按包浆阶段给金币
        try:
            with open(os.path.join(_HERE, "bracelet_save.json")) as f:
                s = json.load(f)
            patina = s.get("patina", 0)
            if patina >= 800: gold = 5000
            elif patina >= 500: gold = 2000
            elif patina >= 200: gold = 500
            elif patina >= 50: gold = 100
            else: gold = 20
            return result, {"gold": gold}
        except: pass
    return result
