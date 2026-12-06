"""双 Agent 演示核心。

本文件承载演示版业务逻辑，真实 LLM / Agent 调用接入时，
只需替换 ZhangQianAgent / BanChaoAgent / Synthesizer 的内部实现，
事件协议与卡片结构保持不变。
"""
import hashlib
import re

from .text_split import pick_quote

# ---------------------------------------------------------------- 词典

CULTURE = {
    "春节": "团圆与辞旧迎新的仪式感", "中秋": "思念与团聚", "端午": "纪念与守护",
    "茶": "慢下来与待客之道", "火锅": "热闹的共享", "熊猫": "无攻击性的国家符号",
    "汉服": "身份审美与历史想象", "书法": "专注与修养", "京剧": "高度程式化的美学",
    "非遗": "手艺与时间", "国潮": "新一代文化自信", "中医": "身体观与养生",
    "功夫": "自我修炼", "龙": "吉祥与力量", "红包": "人情与祝福",
    "饺子": "家庭协作", "团圆": "家庭中心", "乡愁": "迁徙与归属",
    "烟火气": "日常温情", "生肖": "循环与命运", "丝绸": "贸易与精致",
    "瓷器": "工艺与审美", "长城": "防御与边界", "麻将": "社交博弈",
    "广场舞": "公共空间与代际", "躺平": "对过度竞争的疲惫", "内卷": "无效竞争的焦虑",
    "松弛感": "对紧绷生活的反弹", "慢生活": "对速度的抵抗", "治愈": "对情绪修复的渴望",
    "独处": "对自我空间的珍视", "平凡": "对宏大叙事的疲倦", "陪伴": "对孤独的回应",
    "奋斗": "向上流动的信念", "焦虑": "不确定性", "摆烂": "放弃控制的幽默",
    "打工人": "自嘲式身份认同", "社恐": "社交压力", "孤独": "城市个体化",
    "年轻人": "代际生活方式变化", "家庭": "亲密关系与责任", "美食": "日常幸福",
    "旅行": "出走与自我寻找", "工作": "劳动与自我价值",
}

RISKS = [
    {"keys": ["躺平", "摆烂"], "label": "躺平 / 摆烂", "type": "语义错位", "weight": 14,
     "default": "中国语境里对“过度竞争”的消极抵抗与自嘲",
     "direction": "当地用户可能只读到“懒惰、不上进”，忽略背后的疲惫",
     "fix": "先呈现“为什么累”的具体场景，再让角色选择慢下来，避免直接贴标签"},
    {"keys": ["内卷"], "label": "内卷", "type": "概念空缺", "weight": 13,
     "default": "中国互联网对无效竞争的自嘲式概括",
     "direction": "当地没有对应概念，直译后很难形成共鸣",
     "fix": "第一次出现时用当地已有词做桥接（如 burnout / 働き方 / 워라밸），并给一个具体例子"},
    {"keys": ["红包"], "label": "红包", "type": "习俗缺省", "weight": 11,
     "default": "春节里长辈给晚辈的祝福与人情",
     "direction": "可能被理解为纯金钱关系，甚至联想到贿赂",
     "fix": "补一句“给晚辈的祝福”，并拍到递红包时的仪式动作与表情"},
    {"keys": ["龙"], "label": "龙", "type": "符号错位", "weight": 13,
     "default": "吉祥、权威与丰收的守护符号",
     "direction": "在西方叙事里常与危险、邪恶的巨龙关联",
     "fix": "不要只放龙形视觉，用“守护/丰收”的故事重新赋义"},
    {"keys": ["面子"], "label": "面子", "type": "价值观错位", "weight": 14,
     "default": "熟人社会里对体面与关系的维护",
     "direction": "容易被读成虚荣或虚伪，而非社会润滑剂",
     "fix": "用具体取舍场景呈现“保面子”的代价，而不是抽象说教"},
    {"keys": ["孝", "孝顺"], "label": "孝", "type": "价值观错位", "weight": 15,
     "default": "代际责任与家庭秩序",
     "direction": "可能被认为在鼓励无条件服从、压抑个体",
     "fix": "呈现两代人协商的过程，保留关心，弱化服从"},
    {"keys": ["996", "加班", "打工"], "label": "996 / 加班文化", "type": "背景缺失", "weight": 12,
     "default": "中国互联网行业的超时工作语境",
     "direction": "当地用户不知道 996 指什么，情绪落点会丢失",
     "fix": "首次出现时用一句话解释工时背景，再把重点放在人物感受"},
    {"keys": ["酒桌", "敬酒", "干杯"], "label": "酒桌文化", "type": "习俗缺省", "weight": 12,
     "default": "通过敬酒确认关系与尊卑",
     "direction": "可能被理解为劝酒、失礼甚至酒精压力",
     "fix": "补充“这杯酒代表什么”，或把敬酒改成当地可读的致意动作"},
    {"keys": ["老铁", "YYDS", "yyds", "绝绝子", "破防", "社死", "666", "真香", "整活", "emo"],
     "label": "网络梗", "type": "幽默失效", "weight": 10,
     "default": "中文互联网内部的情绪 shorthand，依赖共同语境",
     "direction": "直译后既不好笑也不准确，字幕观众会困惑",
     "fix": "不要逐字翻译，改用当地等价语气词，或保留原词 + 一个动作解释"},
    {"keys": ["呵呵", "讽刺", "反讽", "才怪"], "label": "反讽语气", "type": "语气错位", "weight": 10,
     "default": "中文里靠语境完成的反讽",
     "direction": "跨语言后容易被当成真诚表达，产生相反意思",
     "fix": "用画面、停顿或一句明示把反讽落到可感知的层面"},
    {"keys": ["生肖", "属相"], "label": "生肖", "type": "概念空缺", "weight": 9,
     "default": "以十二年循环标记性格与命运",
     "direction": "当地缺少同一套象征系统，难以自行解码",
     "fix": "用一句话把生肖与人物性格对应起来，不假设观众已知"},
    {"keys": ["菊花", "白色", "数字4", "送钟"], "label": "象征物", "type": "符号错位", "weight": 11,
     "default": "中文语境里的日常吉祥或中性符号",
     "direction": "在当地可能关联丧葬、禁忌或不吉利",
     "fix": "检查视觉与数字细节，必要时替换颜色或数量"},
    {"keys": ["宗教", "上帝", "佛", "寺庙"], "label": "宗教元素", "type": "敏感表达", "weight": 18,
     "default": "作为文化背景或审美元素出现",
     "direction": "可能被视为不敬、传教或刻板印象",
     "fix": "避免戏谑化处理，交代具体语境，必要时咨询当地文化顾问"},
    {"keys": ["政治", "政府", "领导人", "国家"], "label": "公共议题", "type": "敏感表达", "weight": 20,
     "default": "国内语境下可被轻松提及的公共话题",
     "direction": "在当地平台可能触发合规与舆情风险",
     "fix": "把表达收回到个体经验，避免直接评价公共机构与人物"},
    {"keys": ["老师傅", "匠人", "传承"], "label": "匠人叙事", "type": "价值观错位", "weight": 11,
     "default": "手艺与坚持被默认为值得尊敬的叙事",
     "direction": "当地用户可能觉得距离感强、像品牌说教",
     "fix": "把“坚持”落到一次具体的失败、取舍或代价上，让观众自己得出结论"},
    {"keys": ["中医", "风水", "玄学"], "label": "中医 / 玄学", "type": "概念空缺", "weight": 12,
     "default": "融入日常的身体观与环境观",
     "direction": "可能被归为伪科学或神秘主义，削弱可信度",
     "fix": "以个人体验而非疗效承诺来叙述，并补充背景"},
    {"keys": ["春节", "中秋", "端午"], "label": "传统节日", "type": "背景缺失", "weight": 9,
     "default": "节日背后的家庭与时间秩序",
     "direction": "当地用户知道节名，但不知道“为什么必须回家”",
     "fix": "用一个家庭细节解释节日的重量，而不是堆砌符号"},
]

IDIOMS = ["画蛇添足", "守株待兔", "井底之蛙", "亡羊补牢", "对牛弹琴", "塞翁失马",
          "掩耳盗铃", "刻舟求剑", "叶公好龙", "鸡同鸭讲", "一箭双雕", "雪中送炭",
          "锦上添花", "顺其自然", "随遇而安", "知足常乐"]

SENSITIVE_WEIGHT = {"敏感表达": 18, "价值观错位": 14, "语义错位": 13, "符号错位": 12,
                    "概念空缺": 11, "习俗缺省": 11, "幽默失效": 10, "语气错位": 10, "背景缺失": 9}

MARKET_TONE = {
    "日本": "当地讨论更含蓄，强调“不给别人添麻烦”与日常细节",
    "美国": "当地讨论更直接，把结构问题翻译成个人边界与心理健康的语言",
    "英国": "当地讨论常带自嘲与克制，不太接受宏大抒情",
    "德国": "当地讨论重视结构、可持续与可执行方案",
    "法国": "当地讨论更重生活美学与观念表达，反感功利说教",
    "韩国": "当地讨论强调群体共鸣、速度与身份表达",
    "东南亚": "当地讨论更重视社区、家庭与轻疗愈氛围",
}


def _h(*parts):
    return int(hashlib.md5("|".join(parts).encode()).hexdigest()[:6], 16)


def infer_market(text, fallback="日本"):
    for m in MARKET_TONE:
        if m in (text or ""):
            return m
    return fallback or "日本"


def extract_terms(paragraphs):
    all_text = "\n".join(p["text"] for p in paragraphs)
    terms = []
    for w in CULTURE:
        if w in all_text and w not in terms:
            terms.append(w)
    if not terms:
        # 模糊想法：从文本中找 2-6 字的候选名词
        for token in re.findall(r"[\u4e00-\u9fa5]{2,6}", all_text):
            if token not in ("我想", "想把", "一个", "关于", "文化", "传播", "海外", "中国", "年轻", "年轻人"):
                terms.append(token)
            if len(terms) >= 2:
                break
    return terms[:4] or ["日常情绪", "生活方式"]


def find_risks(paragraph):
    hits = []
    for risk in RISKS:
        for k in risk["keys"]:
            if k in paragraph:
                hits.append(risk)
                break
    for idiom in IDIOMS:
        if idiom in paragraph:
            hits.append({"keys": [idiom], "label": f"成语「{idiom}」", "type": "语言壁垒", "weight": 8,
                         "default": "四字成语压缩了完整典故", "direction": "逐字翻译后字面意思与真实含义脱节",
                         "fix": "不要直译成语，改用一句动作或情节表达同样的判断"})
            break
    if re.search(r"[\"“”「」]", paragraph) and ("笑" in paragraph or "梗" in paragraph):
        hits.append({"keys": ["引用"], "label": "引号内的玩笑", "type": "幽默失效", "weight": 8,
                     "default": "依赖中文语境的玩笑", "direction": "脱离语境后笑点无法成立",
                     "fix": "保留情境，重新用当地可理解的反差制造笑点"})
    return hits


class ZhangQianAgent:
    """灵光发现 Agent（演示版：基于关键词 + 检索结果的可解释判断）。"""

    def __init__(self, market, search_bundle):
        self.market = market
        self.results = (search_bundle or {}).get("results", [])

    def _evidence(self, topic, limit=2):
        ev = [r for r in self.results if topic and (topic in r["title"] or topic in r["snippet"] or r["topic"] == topic)]
        return (ev or self.results)[:limit]

    def inspect(self, paragraph):
        text = paragraph["text"]
        found = [(w, d) for w, d in CULTURE.items() if w in text]
        if not found:
            return None
        generic = {"年轻人", "工作", "家庭", "美食", "旅行", "平凡", "孤独", "焦虑"}
        found.sort(key=lambda x: (1 if x[0] in generic else 0, -len(x[0])))
        word, meaning = found[0]
        seed = _h(text, word, self.market)
        ev = self._evidence(word)
        bonus = min(12, len(ev) * 4)
        score = min(93, 54 + len(found) * 7 + bonus + seed % 8)
        confidence = round(min(0.9, 0.56 + len(ev) * 0.06 + (0.06 if len(found) > 1 else 0)), 2)
        tone = MARKET_TONE.get(self.market, "")
        local = ev[0]["snippet"].replace("'", "「", 1).replace("'", "」", 1) if ev else ""
        return {
            "word": word, "score": score, "confidence": confidence,
            "title": f"「{word}」可能成为进入{self.market}的情绪切口",
            "claim": f"原文里的「{pick_quote(text, word)}」抓住了一个可迁移的普世情绪：{meaning}。{tone}，这正好是「{word}」可以被重新叙述的机会。",
            "why": (f"检索到 {len(ev)} 条与「{word}」相关的公开讨论：{ev[0]['title']}。"
                    f"当地读者更习惯从具体生活场景进入，而不是先接受结论。") if ev else
                   f"目前公开讨论样本有限，更稳妥的方式是先做一个低成本内容测试，再决定投入。",
            "boundary": f"只有当内容以“个人经验”而非“文化说教”呈现时才成立；直接输出中国语境结论，{self.market}用户会失去进入点。",
            "suggestion": f"保留「{word}」的具体细节，把结论交给当地用户自己得出；补一个{self.market}读者熟悉的对照场景。",
            "evidence": ev, "topics": [word] + ([found[1][0]] if len(found) > 1 else []),
            "tags": ["情绪共鸣", "差异化", meaning[:8]],
        }


class BanChaoAgent:
    """跨文化误读排雷 Agent（演示版：可解释的风险判断）。"""

    def __init__(self, market, search_bundle):
        self.market = market
        self.results = (search_bundle or {}).get("results", [])

    def _evidence(self, topic, limit=2):
        ev = [r for r in self.results if topic and (topic in r["title"] or topic in r["snippet"] or r["topic"] == topic)]
        return (ev or self.results)[:limit]

    def inspect(self, paragraph):
        text = paragraph["text"]
        hits = find_risks(text)
        if not hits:
            return None
        hits.sort(key=lambda x: (-SENSITIVE_WEIGHT.get(x["type"], 8), -x["weight"]))
        top = hits[0]
        seed = _h(text, top["label"], self.market)
        ev = self._evidence(top["keys"][0])
        score = min(95, 48 + SENSITIVE_WEIGHT.get(top["type"], 8) + top["weight"] // 2 + len(hits) * 4 + seed % 7)
        confidence = round(min(0.92, 0.5 + len(hits) * 0.08 + len(ev) * 0.04 + (0.05 if top["type"] == "敏感表达" else 0)), 2)
        return {
            "word": top["label"], "score": score, "confidence": confidence,
            "title": f"「{top['label']}」可能让{self.market}用户读偏",
            "claim": f"原文「{pick_quote(text, top['keys'][0])}」默认读者理解{top['default']}；但{self.market}用户缺少这个默认值，{top['direction']}。",
            "why": (f"当地公开讨论里出现了典型的“需要更多背景”信号：{ev[0]['title']}。"
                    f"这不是表达本身的问题，而是文化默认值没有补齐。") if ev else
                   "目前缺少足够的当地语料支撑强判断，此条先降级为待验证风险，不建议直接大改。",
            "boundary": "如果正文、字幕或画面里补一句背景，风险会显著下降；如果目标受众是熟悉中国文化的圈层，可以保留原表达。",
            "suggestion": top["fix"], "direction": top["direction"],
            "evidence": ev, "topics": [top["keys"][0]],
            "tags": [top["type"], "需补语境"], "risk_type": top["type"],
        }


def build_cards(mission_id, paragraphs, market, search_bundle, mode="long"):
    zq, bc = ZhangQianAgent(market, search_bundle), BanChaoAgent(market, search_bundle)
    insights, mines, keeps = [], [], []
    for p in paragraphs:
        ins = zq.inspect(p)
        mine = bc.inspect(p)
        if ins:
            ins.update({"cardId": f"i{len(insights) + 1}", "type": "insight", "paraId": p["id"],
                        "quote": pick_quote(p["text"], ins["word"]), "side": "zq",
                        "label": "灵光", "primary": False})
            insights.append(ins)
        if mine:
            mine.update({"cardId": f"r{len(mines) + 1}", "type": "mine", "paraId": p["id"],
                         "quote": pick_quote(p["text"], mine["word"].strip("「」")), "side": "bc",
                         "label": "地雷", "primary": False})
            mines.append(mine)
        if ins and not mine and len(keeps) < 2:
            keeps.append({
                "cardId": f"k{len(keeps) + 1}", "type": "keep", "paraId": p["id"], "side": "both",
                "label": "保留", "quote": pick_quote(p["text"], ins["word"]), "word": ins["word"],
                "title": f"「{ins['word']}」值得保留，但需要一层“文化扶手”",
                "claim": f"这个元素是内容辨识度的来源，不建议为了迎合市场而删掉；需要的是补 6–12 字的语境，让当地用户有台阶进入。",
                "why": f"「{ins['word']}」同时承载了审美与情绪，直接替换会失去差异；补语境比改素材更划算。",
                "boundary": "如果时间预算只允许改一处，优先补语境，不要先换元素。",
                "suggestion": f"保留原词，并在首次出现时加一句：“{ins['word']}，在我们那里意味着{ins['title'].split('」')[0].strip('「')}的日常。”",
                "evidence": ins["evidence"], "tags": ["文化质感", "低成本改写"],
                "confidence": round(min(0.88, ins["confidence"] + 0.03), 2), "score": ins["score"] - 6,
                "topics": ins["topics"], "primary": False,
            })

    def unique(cards):
        seen, out = set(), []
        for c in cards:
            key = (c["type"], c.get("word") or c["title"])
            if key in seen:
                continue
            seen.add(key)
            out.append(c)
        return out

    # 去重时保留原文中最先出现的一条，避免把“同一段里灵光与地雷”的冲突关系拆散
    insights, mines, keeps = unique(insights)[:2], unique(mines)[:2], unique(keeps)[:2]

    # 保留卡兜底：只要存在可保留的灵光，就应给出“不改元素、只补语境”的建议
    if insights and not keeps:
        ins = insights[0]
        keeps.append({
            "cardId": "k1", "type": "keep", "paraId": ins["paraId"], "side": "both",
            "label": "保留", "quote": ins["quote"], "word": ins["word"],
            "title": f"「{ins['word']}」值得保留，但需要一层“文化扶手”",
            "claim": "这个元素是内容辨识度的来源，不建议为了迎合市场而删掉；需要的是补 6–12 字的语境，让当地用户有台阶进入。",
            "why": f"「{ins['word']}」同时承载了审美与情绪，直接替换会失去差异；补语境比改素材更划算。",
            "boundary": "如果时间预算只允许改一处，优先补语境，不要先换元素。",
            "suggestion": f"保留原词，并在首次出现时加一句：“{ins['word']}，在我们那里意味着{ins['title'].split('」')[0].strip('「')}的日常。”",
            "evidence": ins["evidence"], "tags": ["文化质感", "低成本改写"],
            "confidence": round(min(0.88, ins["confidence"] + 0.03), 2), "score": ins["score"] - 6,
            "topics": ins["topics"], "primary": False,
        })

    # 想法模式：如果完全没有发现风险，班超也必须指出“证据不足”这个风险
    if mode == "idea" and not mines and paragraphs:
        p = paragraphs[0]
        mines.append({
            "cardId": "r0", "type": "mine", "paraId": p["id"], "side": "bc", "label": "地雷",
            "quote": pick_quote(p["text"]), "word": "具体场景缺失",
            "title": "这个想法还缺一个可验证的具体场景",
            "claim": "目前只有一个方向，没有人物、场景和具体表达。任何跨文化判断都缺少落点，容易把“听起来不错”误当成机会。",
            "why": "班超：证据不足时我宁可保持沉默。这里不是文化本身有风险，而是信息不足以证明没有风险。",
            "direction": "不同受众会各自脑补不同含义，最终测试结果无法归因。",
            "boundary": "补上“谁、在什么场景、对谁说什么”之后，这条风险会自动降级。",
            "suggestion": "先补一句话：一个具体的人，在具体场景里做一件具体的事；再让双 Agent 重跑一次。",
            "evidence": [], "tags": ["背景缺失", "待验证"], "topics": [],
            "confidence": 0.42, "score": 48, "verdict": "待验证", "primary": False,
        })
    for c in insights + mines + keeps:
        if c["confidence"] < 0.6 or c["score"] < 55:
            c["verdict"] = "待验证"
    cards = insights + mines + keeps

    # 主要判断卡：最多 3 张，冲突段落优先
    by_para = {}
    for c in cards:
        by_para.setdefault(c["paraId"], []).append(c)
    conflict_paras = [pid for pid, cs in by_para.items() if {"insight", "mine"} <= {x["type"] for x in cs}]
    ordered = [c for c in cards if c["paraId"] in conflict_paras] + sorted(
        [c for c in cards if c["paraId"] not in conflict_paras], key=lambda x: -x["score"])
    seen, primaries = set(), []
    for c in ordered:
        if c["type"] in seen or len(primaries) >= 3:
            continue
        c["primary"] = True
        seen.add(c["type"])
        primaries.append(c)
    if len(primaries) < 3:
        have = {x["cardId"] for x in primaries}
        for c in ordered:
            if len(primaries) >= 3:
                break
            if c["cardId"] not in have:
                c["primary"] = True
                primaries.append(c)
    # 剧场按原文顺序逐段揭示，同一段先灵光、再地雷、后保留
    order = {"insight": 0, "mine": 1, "keep": 2}
    cards.sort(key=lambda c: (int(c["paraId"][1:]), order[c["type"]]))

    # 构建真实分歧：同一段落同时存在灵光与地雷
    arguments = []
    for pid, cs in by_para.items():
        ins = next((x for x in cs if x["type"] == "insight"), None)
        mine = next((x for x in cs if x["type"] == "mine"), None)
        if not (ins and mine):
            continue
        zq_score, bc_score = ins["score"], mine["score"]
        if zq_score < 55 or bc_score < 55:
            winner, verdict = "draw", "至少一方证据不足，降级为待验证"
        elif abs(zq_score - bc_score) < 8:
            winner, verdict = "draw", "论据势均力敌，标记为双面性"
        elif zq_score > bc_score:
            winner, verdict = "zq", "本轮张骞的检索依据更直接，但风险仍然保留"
        else:
            winner, verdict = "bc", "本轮班超的风险依据更明确，但机会点仍然保留"
        arguments.append({
            "paraId": pid,
            "zq": {"cardId": ins["cardId"], "claim": ins["claim"], "score": zq_score,
                   "evidence": ins["evidence"][:1], "confidence": ins["confidence"]},
            "bc": {"cardId": mine["cardId"], "claim": mine["claim"], "score": bc_score,
                   "evidence": mine["evidence"][:1], "confidence": mine["confidence"]},
            "winner": winner, "verdict": verdict,
            "lines": [
                {"who": "zq", "text": f"我觉得「{ins['word']}」这段很有传播潜力，当地正在讨论相近的情绪！"},
                {"who": "bc", "text": f"等等，{mine['direction']}——先别把话说满。"},
                {"who": "zq", "text": "可我确实找到了相似的讨论，不是凭空乐观。"},
                {"who": "bc", "text": "相似不等于含义相同。表达可以留，但背景必须补。"},
            ],
        })
        if len(arguments) >= 2:
            break
    return cards, arguments


def synthesize(mission, cards, arguments, search_bundle):
    market = mission["market"]
    insights = [c for c in cards if c["type"] == "insight"]
    mines = [c for c in cards if c["type"] == "mine"]
    keeps = [c for c in cards if c["type"] == "keep"]
    conflict_paras = {a["paraId"] for a in arguments}
    dual = [c for c in cards if c["paraId"] in conflict_paras]

    avg_ins = sum(c["score"] for c in insights) / len(insights) if insights else 0
    risk_penalty = min(22, sum(max(0, c["score"] - 55) for c in mines) * 0.28)
    opportunity = max(38, min(94, round(avg_ins - risk_penalty + (6 if keeps else 0))))
    pending = [c for c in cards if c.get("verdict") == "待验证"]
    kept = [c for c in cards if c.get("decision") == "keep"]

    headlines = {
        "日本": "不是把中国故事讲给日本，而是先找到日本年轻人已经在说的那句话",
        "美国": "先让美国用户认出自己的情绪，再让他们看见中国的具体生活",
        "英国": "克制一点，具体一点，让自嘲成为跨文化的入口",
        "德国": "把感受翻译成可执行的方案，德国用户才愿意继续听",
        "法国": "先给生活质感，再给观点；说教会让美学失效",
        "韩国": "先建立群体共鸣，再给身份表达，速度要快、语境要轻",
        "东南亚": "从社区和家庭切入，让内容先成为可以一起看的东西",
    }
    result_summary = []
    for a in arguments:
        zq = next((c for c in cards if c["cardId"] == a["zq"]["cardId"]), None)
        bc = next((c for c in cards if c["cardId"] == a["bc"]["cardId"]), None)
        if not (zq and bc):
            continue
        result_summary.append({
            "paraId": a["paraId"], "winner": a["winner"],
            "text": f"「{zq['word']}」的灵光与「{bc.get('word', bc['label'])}」的风险同时成立：{a['verdict']}。建议保留表达，但按班超的方向补齐背景。",
        })

    dual_note = None
    if dual:
        dual_note = ("同一段内容既被判定为机会，也被判定为风险。张骞综合结论：不因风险删掉灵光，也不因灵光忽略风险——"
                     "采用“先补语境、再做小规模测试”的双轨做法。")

    for c in cards:
        if c.get("decision") == "keep":
            c["verdict"] = "用户保留"
        elif c["confidence"] < 0.6 or c["score"] < 55:
            c["verdict"] = "待验证"
        elif c["type"] in ("insight", "mine") and c["paraId"] in conflict_paras:
            c["verdict"] = "双面性"
        else:
            c.setdefault("verdict", "建议采纳")

    actions = []
    if insights:
        actions.append(f"先做一条 30–60 秒的「{insights[0]['word']}」生活切片，只呈现场景，不急着下结论，投放到{market}的短视频平台做小流量测试。")
    if mines:
        actions.append(f"针对「{mines[0].get('word', mines[0]['label'])}」补 1 句背景说明，放在首次出现的位置；改完做一次当地母语者可读性回访。")
    if keeps:
        actions.append(f"保留「{keeps[0]['word']}」的文化质感，把它当作记忆点，不要为了迎合而替换成当地符号。")
    if search_bundle and search_bundle.get("results"):
        r = search_bundle["results"][0]
        actions.append(f"围绕「{r['topic']}」建立 3 个当地话题监测关键词，连续观察两周再决定是否加码。")
    if pending:
        actions.append("证据不足的判断先标记为待验证，不要纳入本轮主要对外结论。")
    actions = actions[:5]

    top_results = (search_bundle or {}).get("results", [])[:4]
    report = {
        "missionId": mission["id"],
        "market": market,
        "createdAt": mission["created_at"],
        "headline": headlines.get(market, "先找到当地已经在说的那句话，再讲中国故事"),
        "opportunityScore": opportunity,
        "summary": f"本报告基于 {len(mission['paragraphs'])} 段原文、{len(cards)} 张判断卡和 {len((search_bundle or {}).get('results', []))} 条{market}话题检索结果综合生成。"
                   f"张骞与班超在 {len(arguments)} 个议题上出现分歧，均已保留双方意见；其中 {len(pending)} 条证据不足，降级为待验证。",
        "mainCards": [c for c in cards if c.get("primary")][:3],
        "allCards": cards,
        "arguments": arguments,
        "conflict": result_summary,
        "dualNote": dual_note,
        "searchSignals": [
            {"provider": r["provider"], "platform": r["platform"], "title": r["title"],
             "snippet": r["snippet"], "relevance": r["relevance"], "demo": r.get("demo", True)}
            for r in top_results
        ],
        "actions": actions,
        "keepItems": kept or keeps,
        "counts": {"insight": len(insights), "mine": len(mines), "keep": len(keeps),
                   "dual": len({c["paraId"] for c in dual}), "pending": len(pending)},
        "disclaimer": "演示版：Agent 判断与检索结果由本地规则 + 模拟 Provider 生成，仅用于产品演示；接入真实搜索 API 与 LLM 后可升级为生产级证据链。",
    }
    return report


def answer_followup(mission, card, question):
    """用户追问：展开双方原始意见与依据（演示版）。"""
    zq_note = "相似情绪在目标市场有公开讨论，但必须放回具体生活场景，否则只是空泛的乐观。"
    bc_note = "文化默认值不同，必须补背景，否则容易被读成相反的意思。如果保留原表达，请至少补一句可验证的语境。"
    return {
        "question": question,
        "replies": [
            {"who": "zq", "name": "张骞",
             "text": f"针对本条判断，我的原始依据是：{zq_note} 我仍然认为机会存在，但接受班超的边界条件。"},
            {"who": "bc", "name": "班超",
             "text": f"我的保留意见是：{bc_note}"},
        ],
        "synthesis": "张骞综合：追问不改变原判断，但会补充适用边界；若你决定保留，报告会记录为“用户保留”，不强制修改。",
    }
