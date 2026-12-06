"""演示编排层：把检索、双 Agent、综合与角色剧场编排成 SSE 事件。

事件协议（供前端使用）：
  meta / stage / search / egg / card / argument / synthesis / report / done
stage.state 取值对应角色状态机（IDLE/DISCUSSING/THINKING/...）。
"""
import time

from . import agents
from .search import SearchService

DELAY_SCALE = float(__import__("os").environ.get("DEMO_SPEED", "1"))


class EventStream:
    def __init__(self, mission):
        self.mission = mission
        self.market = mission["market"]
        self.cards = []
        self.arguments = []
        self.search = None
        self.report = None

    def prepare(self):
        topics = agents.extract_terms(self.mission["paragraphs"])
        self.search = SearchService().research(topics, self.market, self.mission.get("depth", "standard"))
        self.cards, self.arguments = agents.build_cards(
            self.mission["id"], self.mission["paragraphs"], self.market, self.search, self.mission["mode"]
        )
        self.report = agents.synthesize(self.mission, self.cards, self.arguments, self.search)
        return self

    def events(self):
        m, market = self.mission, self.market
        yield "meta", {
            "missionId": m["id"], "market": market, "mode": m["mode"],
            "paragraphs": m["paragraphs"], "goal": m.get("goal", ""),
            "counts": {"chars": len(m["text"]), "paragraphs": len(m["paragraphs"])},
        }, 0.2
        yield "stage", {"state": "DISCUSSING", "line": {
            "who": "zq", "text": "让我看看，这里面有没有值得带去海外的东西。"}, "status": "正在研究原文"}, 0.5
        yield "stage", {"state": "DISCUSSING", "line": {
            "who": "bc", "text": "先别急，我得看看有没有什么文化上的坑。"}, "status": "正在建立风险清单"}, 1.3
        yield "stage", {"state": "THINKING", "line": {
            "who": "both", "text": f"正在检索 {market} 的当地话题与公开讨论…"}, "status": "海外话题检索中"}, 1.0
        yield "search", self.search, 0.9

        if m["mode"] == "idea" and len(m["text"]) < 42:
            yield "egg", {"kind": "MAGNIFIER", "line": {
                "who": "zq", "text": "信息有点少，我拿放大镜找找线索。"},
                "note": "想法较模糊：系统先做话题联想，再给出可验证的小假设。"}, 1.2
        elif len(m["text"]) >= 600 or len(m["paragraphs"]) >= 5:
            yield "egg", {"kind": "LONG_SCROLL", "line": {
                "who": "bc", "text": "这么长的卷轴，先分段，别漏了哪一段的坑。"},
                "note": "长文模式：每个段落都有独立 paragraph_id，判断可回链原文。"}, 1.2
        if self.search and len(self.search["results"]) < 4:
            yield "egg", {"kind": "BORED", "line": {
                "who": "both", "text": "公开资料有点少，我们趴一会儿再查。"},
                "note": "检索样本不足，相关判断已降级为待验证。"}, 1.0

        for card in self.cards:
            if card["type"] == "insight":
                yield "stage", {"state": "ZHANGQIAN_EXCITED", "line": {
                    "who": "zq", "text": "等一下！我好像发现了一个有意思的东西！"},
                    "status": f"发现灵光 · {card['title']}"}, 0.3
            elif card["type"] == "mine":
                yield "stage", {"state": "BAN_CHOU_ALERT", "line": {
                    "who": "bc", "text": "慢着！这里可能有个坑！"},
                    "status": f"发现地雷 · {card['title']}"}, 0.3
            else:
                yield "stage", {"state": "DISCUSSING", "line": {
                    "who": "both", "text": "这个元素别删，给它加一层文化扶手。"},
                    "status": "整理保留项"}, 0.3
            yield "card", card, 0.55

        for arg in self.arguments:
            for line in arg["lines"]:
                yield "stage", {"state": "ARGUING", "line": line, "status": "张骞与班超正在争论"}, 0.15
                yield "line", line, 1.0
            yield "stage", {"state": "BATTLE", "line": {
                "who": "both", "text": "（卷轴和盾牌齐飞，桌上一阵烟尘）"},
                "status": "友好切磋中"}, 0.1
            yield "argument", arg, 1.5
            winner = arg["winner"]
            if winner == "zq":
                yield "stage", {"state": "ZHANGQIAN_WIN", "line": {
                    "who": "zq", "text": "哈哈！这次让我发现了吧！"}, "status": "本轮张骞论据占优"}, 0.2
                yield "stage", {"state": "SULKING", "line": {
                    "who": "bc", "text": "哼，这次算你找到依据了。风险我还是记着。"}, "status": "班超不服气，但意见保留"}, 1.3
            elif winner == "bc":
                yield "stage", {"state": "BAN_CHOU_WIN", "line": {
                    "who": "bc", "text": "我就说这里有问题吧！"}, "status": "本轮班超论据占优"}, 0.2
                yield "stage", {"state": "SULKING", "line": {
                    "who": "zq", "text": "好吧，这次你说得有道理。我再研究下地图。"}, "status": "张骞重新研究，但灵光保留"}, 1.3
            else:
                yield "stage", {"state": "DRAW", "line": {
                    "who": "both", "text": "这事还得再查查。"}, "status": "势均力敌 · 标记双面性"}, 1.4
            if winner != "draw":
                yield "stage", {"state": "DISCUSSING", "line": {
                    "who": "both", "text": "但刚才那句结论都算数，谁也别删。"},
                    "status": "双方意见均已保留"}, 0.7

        if not self.arguments and self.cards:
            kinds = {c["type"] for c in self.cards}
            if {"insight", "mine"} <= kinds:
                yield "stage", {"state": "AGREE", "line": {
                    "who": "both", "text": "这次我们想到一块去了：内容有价值，语境必须补。"},
                    "status": "双方意见一致"}, 1.4
            else:
                yield "stage", {"state": "DISCUSSING", "line": {
                    "who": "zq", "text": "方向基本清楚，我来做最后的综合。"},
                    "status": "准备综合"}, 1.0

        yield "stage", {"state": "SYNTHESIS", "line": {
            "who": "zq", "text": "让我把两边的意见放在一起，先补语境，再谈机会。"},
            "status": "张骞综合双方意见中"}, 1.3
        yield "synthesis", {
            "headline": self.report["headline"],
            "summary": self.report["summary"],
            "dualNote": self.report["dualNote"],
            "conflict": self.report["conflict"],
        }, 1.1
        yield "report", self.report, 0.8
        yield "stage", {"state": "CELEBRATE", "line": {
            "who": "both", "text": "出使报告已完成，机会和风险都写清楚了！"},
            "status": "任务完成 · 已盖章"}, 1.2
        yield "done", {"missionId": m["id"], "reportUrl": f"/api/missions/{m['id']}/report"}, 0.2

    def run_sleep(self, delay):
        if DELAY_SCALE > 0:
            time.sleep(delay * DELAY_SCALE)
