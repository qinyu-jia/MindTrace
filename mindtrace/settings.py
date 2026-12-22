"""Shared between the lightweight local server and isolated simulation workers."""
from datetime import datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / 'matches'
STEP = 2
KEYS = 'persistence courage vigilance spacing patience'.split()
DEFAULT = dict(map='map01', seed=42, seconds=30, players=[
    dict(name=name, traits=dict(zip(KEYS, nums))) for name, nums in [
        ('余烬', [.88, .91, .82, .14, .18]), ('回声', [.79, .36, .75, .81, .95]),
        ('游隼', [.24, .67, .57, .49, .37]), ('灯塔', [.7, .48, .21, .61, .66])]])


def new_id():
    return datetime.now().strftime('%Y%m%d-%H%M%S-') + uuid4().hex[:6]
