"""海外话题搜索层。

设计为多 Provider 架构：
- MockTrendsProvider / MockNewsProvider / MockForumProvider 用于本地可演示的检索结果；
- 预留真实 Provider 接口（SerperProvider），配置环境变量 SERPER_API_KEY 后可接入真实搜索。
所有演示结果都会标记 demo=True，避免被误认为真实外链。
"""
from dataclasses import dataclass, asdict, field
from typing import List
import hashlib
import json
import os
import urllib.request

LANG = {"日本": "ja", "美国": "en", "英国": "en", "德国": "de", "法国": "fr", "韩国": "ko", "东南亚": "en"}


@dataclass
class SearchResult:
    provider: str
    platform: str
    language: str
    title: str
    snippet: str
    topic: str
    relevance: int
    kind: str
    demo: bool = True
    url: str = ""


class SearchProvider:
    name = "base"
    kind = "web"

    def search(self, topic: str, market: str, lang: str) -> List[SearchResult]:
        raise NotImplementedError


def _seed(*parts):
    return int(hashlib.md5("|".join(parts).encode()).hexdigest()[:6], 16)


class MockTrendsProvider(SearchProvider):
    name = "MockTrends"
    kind = "social"

    def search(self, topic, market, lang):
        s = _seed(self.name, topic, market)
        concepts = MARKET_CONCEPTS.get(market, MARKET_CONCEPTS["美国"])
        c1 = concepts[s % len(concepts)]
        c2 = concepts[(s // 7) % len(concepts)]
        if lang == "ja":
            title = f"「{c1}」がいま静かなブームに　{market}の若者はどう語る？"
            snippet = f"{market}のSNSで「{topic}」に近い感情が増加中。共感の中心は「{c1}」と「{c2}」で、投稿の多くは個人の日常経験を語る形。"
            platform = "X / Instagram 趋势"
        elif lang == "ko":
            title = f"{c1} 키워드가 떠오르는 이유 — {market} 20대의 이야기"
            snippet = f"{market} 온라인에서 '{topic}'와 유사한 정서가 확산. 중심 키워드는 '{c1}', '{c2}'이며 개인 경험담 형식이 반응을 얻음."
            platform = "X / 네이버 블로그"
        elif lang == "de":
            title = f"{c1}: Warum {market} jetzt über ein leiseres Leben spricht"
            snippet = f"Auf Social Media wächst die Debatte um '{c1}'. Viele Beiträge erzählen persönliche Alltagserfahrungen statt großer Thesen."
            platform = "Instagram / TikTok Trends"
        elif lang == "fr":
            title = f"{c1} : le sujet qui monte chez les jeunes en {market}"
            snippet = f"Sur les réseaux, les discussions autour de « {c1} » se multiplient. Les récits personnels et le quotidien dominent."
            platform = "TikTok / X Tendances"
        else:
            title = f"Why {c1} is quietly trending with {market} Gen Z"
            snippet = f"Posts around '{topic}' are rising, but the conversation is framed through '{c1}' and '{c2}'. Personal routines outperform big claims."
            platform = "TikTok / Reddit Trends"
        return [SearchResult(self.name, platform, lang, title, snippet, topic, 82 + s % 12, self.kind)]


class MockNewsProvider(SearchProvider):
    name = "MockNews"
    kind = "news"

    def search(self, topic, market, lang):
        s = _seed(self.name, topic, market)
        concepts = MARKET_CONCEPTS.get(market, MARKET_CONCEPTS["美国"])
        c = concepts[(s // 3) % len(concepts)]
        if lang == "ja":
            title = f"{c}をめぐる新しい生活観——{market}のメディアが注目する理由"
            snippet = f"記事は「{topic}」に近いテーマを、{c}という現地の文脈で読み解く。専門家は『若者の疲労感と選択の自由』を強調。"
            platform = "Yahoo! JAPAN ニュース"
        elif lang == "ko":
            title = f"'{c}' 논쟁, {market} 사회가 주목하는 이유"
            snippet = f"현지 미디어는 '{topic}' 현상을 '{c}' 맥락에서 분석. 전문가는 세대의 피로감과 선택권을 핵심으로 지목."
            platform = "네이버 뉴스"
        elif lang == "de":
            title = f"Debatte um {c}: Was {market} aus dem Trend lernt"
            snippet = f"Der Beitrag ordnet '{topic}' im lokalen Kontext von '{c}' ein und betont Erschöpfung sowie neue Lebensentwürfe."
            platform = "ZEIT / Spiegel Online"
        elif lang == "fr":
            title = f"Débat autour de {c} : ce que {market} retient du phénomène"
            snippet = f"L'article replace « {topic} » dans le contexte local de « {c} » et souligne la fatigue générationnelle."
            platform = "Le Monde / Brut"
        else:
            title = f"The {c} debate: how {market} media frames the trend"
            snippet = f"Coverage maps '{topic}' onto the local idea of '{c}', focusing on burnout, autonomy and quieter ambitions."
            platform = "BBC / The Guardian"
        return [SearchResult(self.name, platform, lang, title, snippet, topic, 78 + s % 14, self.kind)]


class MockForumProvider(SearchProvider):
    name = "MockForum"
    kind = "forum"

    def search(self, topic, market, lang):
        s = _seed(self.name, topic, market)
        concepts = MARKET_CONCEPTS.get(market, MARKET_CONCEPTS["美国"])
        c = concepts[(s // 5) % len(concepts)]
        if lang == "ja":
            title = f"「{c}」って理解できる？{market}のユーザーが本音で議論"
            snippet = f"スレッドでは『{topic}』に近い体験を持つ人が参加。『理解はできるが、背景の説明が欲しい』という声が上位コメントに。"
            platform = "5ch / note コメント"
        elif lang == "ko":
            title = f"'{c}' 이해되나요? {market} 커뮤니티의 솔직한 토론"
            snippet = f"댓글에서는 '{topic}'와 유사한 경험을 공유. '공감은 되지만 배경 설명이 필요하다'는 반응이 상위."
            platform = "디시인사이드 / 더쿠"
        elif lang == "de":
            title = f"Versteht ihr {c}? Eine ehrliche Diskussion aus {market}"
            snippet = f"Im Thread teilen Nutzer ähnliche Erfahrungen. Häufigster Einwand: 'Nachvollziehbar, aber der Kontext fehlt.'"
            platform = "Reddit r/de"
        elif lang == "fr":
            title = f"Vous comprenez {c} ? Le débat franc de {market}"
            snippet = f"Les internautes partagent des expériences proches. Le commentaire le plus voté : « Compréhensible, mais il manque le contexte. »"
            platform = "Reddit r/france"
        else:
            title = f"Do you get {c}? A candid thread from {market}"
            snippet = f"Users share similar experiences and push back: 'I get the feeling, but I need the cultural context first.'"
            platform = "Reddit / Quora"
        return [SearchResult(self.name, platform, lang, title, snippet, topic, 74 + s % 16, self.kind)]


MARKET_CONCEPTS = {
    "日本": ["低欲望社会", "働き方改革", "生きづらさ", "断捨離", "ゆるい生活", "共生", "静かな暮らし"],
    "美国": ["burnout culture", "quiet quitting", "self-care", "hustle culture", "slow living", "boundaries"],
    "英国": ["work-life balance", "quiet ambition", "stiff upper lip", "slowing down", "understatement"],
    "德国": ["Feierabend", "Gemütlichkeit", "Work-Life-Balance", "Achtsamkeit", "Vereinsleben"],
    "法国": ["art de vivre", "déconnexion", "sobriété heureuse", "joie de vivre"],
    "韩国": ["워라밸", "N포세대", "소확행", "힐링", "조용한 퇴사"],
    "东南亚": ["healing culture", "slow living", "work-life balance", "community care", "urban solitude"],
}

MARKET_STYLE = {
    "日本": "更含蓄、更强调日常细节与共同感受",
    "美国": "更直接、更强调个体选择与心理边界",
    "英国": "更克制、常用自嘲与轻描淡写",
    "德国": "更重结构和可持续性，喜欢具体方案",
    "法国": "更重视生活美学与观念表达",
    "韩国": "更强调群体共鸣、速度与身份表达",
    "东南亚": "更重视社区、家庭与轻松的疗愈感",
}


class SerperProvider(SearchProvider):
    """真实搜索 Provider 接口（需 SERPER_API_KEY）。未配置时自动跳过。"""
    name = "Serper"
    kind = "web"

    def search(self, topic, market, lang):
        key = os.environ.get("SERPER_API_KEY")
        if not key:
            return []
        payload = json.dumps({"q": f"{topic} {market} culture trend", "num": 3, "hl": lang}).encode()
        req = urllib.request.Request(
            "https://google.serper.dev/search",
            data=payload,
            headers={"X-API-KEY": key, "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode())
        except Exception:
            return []
        out = []
        for item in data.get("organic", [])[:3]:
            out.append(
                SearchResult(
                    self.name, "Google", lang, item.get("title", ""), item.get("snippet", ""),
                    topic, 85, "web", False, item.get("link", ""),
                )
            )
        return out


class SearchService:
    """聚合多个 Provider：并行思想下顺序调用（无额外依赖），去重 + 排序。"""

    def __init__(self, providers=None):
        self.providers = providers or [SerperProvider(), MockTrendsProvider(), MockNewsProvider(), MockForumProvider()]

    def research(self, topics, market, depth="standard"):
        lang = LANG.get(market, "en")
        topic_limit = {"quick": 2, "standard": 3, "deep": 4}.get(depth, 3)
        results, queries = [], []
        for topic in topics[:topic_limit]:
            for p in self.providers:
                queries.append(f"[{lang}] {topic} · {p.name}")
                results.extend(p.search(topic, market, lang))
        # 去重（同标题），按相关度倒序
        seen, unique = set(), []
        for r in sorted(results, key=lambda x: -x.relevance):
            if r.title in seen:
                continue
            seen.add(r.title)
            unique.append(r)
        return {
            "market": market,
            "language": lang,
            "queries": queries[:topic_limit * len(self.providers)],
            "results": [asdict(r) for r in unique],
            "depth": depth,
            "providers": [
                {"name": p.name, "kind": p.kind, "live": p.name == "Serper" and bool(os.environ.get("SERPER_API_KEY"))}
                for p in self.providers
            ],
        }
