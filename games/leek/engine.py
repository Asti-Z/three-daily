"""leek 引擎包装"""
import sys, os
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path: sys.path.insert(0, _HERE)
import leek as _leek
def cmd(text):
    return _leek.cmd(text)
