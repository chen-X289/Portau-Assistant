"""波陶规则 v1.0. All indices are zero based. None means empty, '?' unreadable."""
from dataclasses import dataclass, replace
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RANKS = tuple("A 2 3 4 5 6 7 8 9 10 J Q K".split())
CARDS = RANKS + ("X",)


@dataclass(frozen=True)
class Rules:
    recover_points: int = 0
    recover_ends: bool = True
    recover_draw: bool = False
    allow_debt: bool = False
    all_cost: int = -1  # -1 = unresolved
    trade_limit: int = 4


DEFAULT = Rules()


@dataclass(frozen=True)
class State:
    board: tuple = (None,) * 13
    hands: tuple = (("?",) * 4,) * 2
    scores: tuple = (0, 0)
    turn: int = 0
    used: tuple = (0, 0)
    fresh: tuple = ()

    def __post_init__(self):
        if len(self.board) != 13 or any(v not in (None, "?", "X", r) for r, v in zip(RANKS, self.board)):
            raise ValueError("槽位不匹配")
        if len(self.hands) != 2 or any(c not in CARDS + ("?",) for h in self.hands for c in h):
            raise ValueError("手牌无效")
        if len(self.scores) != 2 or self.turn not in (-1, 0, 1):
            raise ValueError("分数或回合无效")

    @property
    def ready(self):
        return (self.turn >= 0 and "?" not in self.board and None not in self.scores
                and all("?" not in h for h in self.hands))


def frames(path=ROOT / "frames.json"):
    rows = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return {d["id"]: State(tuple(d["board"]), (tuple(d["my_hand"]), tuple(d["opp_hand"])),
                           (d["my_score"], d["opp_score"]), {"me": 0, "opp": 1}.get(d["turn"], -1),
                           tuple(d.get("used_min",(0,0))), tuple(d.get("fresh",())))
            for d in rows}


def examples():
    return {**frames(), **frames(ROOT/"assets/after_trade.json")}


@dataclass(frozen=True)
class Action:
    kind: str
    index: int = -1
    slot: int = -1


def points(board, i):
    if not 0 <= i < 13 or board[i] is not None or "?" in board:
        raise ValueError("需要已核对的空槽")
    left = next((i-j for j in range(i-1, -1, -1) if board[j]), None)
    right = next((j-i for j in range(i+1, 13) if board[j]), None)
    if left is None or right is None:
        return 2
    return 7 if left == right else 4


def actions(s, rules=DEFAULT, trades=True):
    if not s.ready or None not in s.board:
        return []
    t = s.turn
    out = []
    for k, c in enumerate(s.hands[t]):
        for i in (range(13) if c == "X" else (RANKS.index(c),)):
            if s.board[i] is None:
                out.append(Action("play", k, i))
            elif c != "X" and s.board[i] == "X":
                out.append(Action("recover", k, i))
    if trades:
        if not out and (rules.all_cost <= s.scores[t] or rules.allow_debt):
            out.append(Action("all"))
        if s.used[t] < rules.trade_limit and (s.scores[t] >= 1 or rules.allow_debt):
            out.extend(Action("trade", k) for k in range(len(s.hands[t])) if k not in s.fresh)
    return out


def reward(s, a, rules=DEFAULT):
    if a.kind == "play":
        return points(s.board, a.slot)
    if a.kind == "recover":
        return rules.recover_points
    if a.kind == "trade":
        return -1
    if rules.all_cost < 0:
        raise ValueError("全换费用未知，请先指定模拟费用")
    return -rules.all_cost


def apply(s, a, draw=(), rules=DEFAULT):
    """Pass explicit draws, including '?' if pending. Empty draw means no refill."""
    if a not in actions(s, rules):
        raise ValueError("不合法的操作")
    t = s.turn
    board, hands, scores, used = map(list, (s.board, s.hands, s.scores, s.used))
    hand = list(hands[t])
    scores[t] += reward(s, a, rules)
    end, fresh = True, []
    if a.kind == "all":
        if len(draw) != 4:
            raise ValueError("全换需四张新牌")
        hand.clear()
    else:
        card = hand.pop(a.index)
        fresh = [i - int(i > a.index) for i in s.fresh if i != a.index]
        if a.kind == "trade":
            if len(draw) != 1:
                raise ValueError("请选择换入牌")
            used[t] += 1
            end = False
            fresh.append(len(hand))
        else:
            board[a.slot] = card
            if len(draw) > 1:
                raise ValueError("最多补一张")
            if a.kind == "recover":
                if draw and not rules.recover_draw:
                    raise ValueError("回收默认不补牌")
                hand.append("X")
                end = rules.recover_ends
                if draw:
                    fresh.append(len(hand))
    hands[t] = tuple(hand) + tuple(draw)
    return State(tuple(board), tuple(hands), tuple(scores), 1-t if end else t,
                 tuple(used), () if end else tuple(fresh))


def label(c):
    return "小丑" if c == "X" else c


def title(s, a):
    card = label(s.hands[s.turn][a.index])
    target = RANKS[a.slot]
    return f"左起第 {a.index+1} 张 {card}  →  {target} 位" + (" · 回收小丑" if a.kind == "recover" else "")


def choices(s, rules=DEFAULT):
    rows = []
    for a in actions(s, rules, False):
        after = apply(s, a, rules=rules)
        replies = actions(after, rules, False) if after.turn != s.turn else []
        risk = max((reward(after, b, rules) for b in replies), default=0)
        takes = tuple(dict.fromkeys(RANKS[b.slot] for b in replies if b.kind == "recover"))
        rows.append((a, reward(s, a, rules), risk, takes, after))
    return sorted(rows, key=lambda r: (-r[1], r[2], len(r[3]), s.hands[s.turn][r[0].index] == "X"))


def hint(s, row, rules=DEFAULT):
    a, gain, risk, takes, after = row
    if None not in after.board:
        diff = after.scores[0]-after.scores[1]
        return f"牌桌已满，预计我方分差 {diff:+d}。" + ("平分处理待核对。" if diff == 0 else "")
    if after.turn == s.turn:
        return "按当前回收设置，行动方继续出牌。"
    who = "对手" if s.turn == 0 else "我方"
    text = f"{who}可见最高 +{risk}" if risk else f"{who}当前没有直接得分牌"
    if takes:
        text += "，可回收 " + "、".join(takes) + " 位小丑"
    if not risk and not takes:
        follow = replace(after, turn=s.turn)
        high = [RANKS[b.slot] for b in actions(follow, rules, False) if reward(follow,b,rules) == 7]
        if high:
            text += f"。若{who}未换到并占用 {high[0]}，下次可在该位得 7 分"
    return text + "。"

