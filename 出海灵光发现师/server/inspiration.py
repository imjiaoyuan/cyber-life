"""灵感库 / 灵感商店 / 积分 / 反馈 / 埋点（SQLite，零依赖）。"""
import json
import sqlite3
import threading
import uuid

from server import store

_lock = threading.Lock()
DEFAULT_USER = "U-DEMO"
CATEGORIES = ["研究洞察", "创意方案", "内容脚本", "文化分析", "其他"]
APPROVE_REWARD = 120
COMMISSION = 0.6

NOODLE_BODY = """说起来我是个有钱人，如果用我所拥有的东西衡量的话。我有很多方便面，各种口味的都有。但是对于你们来说，我做的方便面还不如康帅伯有名，不是因为我不够优秀，而是因为我的方便面生错了时代。

我的方便面没有牌子，就叫方便面，因为在另一个平行世界的三国时期，只有我能给他们提供方便面。我第一次推销方便面时找到了曹操，他不信我，也难怪，宁可我负人，莫教人负我。他宁可辜负一袋方便面，也不想亲自吃干净这种奇怪的东西。我看着他满脸大汗，通红的样子，默默退出去。他一言不发，好像眼睛湿润了。我走了许多路，才想起来曹操和我不一样，他大概不喜欢四川口味的。

我也遇到过鲁肃，他人很好，我那时销售无门，他指着家里的粮仓，“有多少放多少吧，一会给你钱。”后来听说他把方便面借给了别人，没要利息，真是个好人。再后来听说江东有人打探我的消息，但那时我已经在蜀国做生意。

诸葛亮和关羽都是我的男神，为了打动他们，我祭出了我另一秘方，金汤肥牛方便面。他们很喜欢，但诸葛亮听说这是牛肉做的，脸色大变，问道，现在农人已经如此少，以至于田地荒废，牛都不耕地了吗。看到他沉痛的样子，我不得不告诉他，其实没什么肉，只是味道像。

后来很多年，他们用我的方便面做干粮，还吃出了花。干吃，调料包到水里喝，泡软了吃。我也记不清了。听说他们还赌博，用方便面渣。看到他们如此喜欢我的产品，我很感动。仗还在打，但我知道因为我的方便面，军队供给省了不少人力物力，也不怕什么天灾人祸了。反正国库里有的是方便面。百姓安居乐业，听说成都因为方便面味道多，种类全，数量足被称为天府之国。我被封了个爵，不算什么。没听过诸葛亮写出师表，刘备岁数大了，六十好几，我想劝他少吃点方便面，但看他快乐的样子，又不太忍心。算了。他和关羽张飞是真的好。三个人一起抱着方便面，嗖嗖的嗦，最后还把汤一起喝了。

我想把这个关于平行三国、方便面与普通人生活的故事传播到日本年轻人中，让他们看到熟悉历史人物的另一种日常，也看到中国内容里的幽默和温情。"""


def _conn():
    c = sqlite3.connect(store.DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def init():
    with _lock, _conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
              id TEXT PRIMARY KEY, created_at TEXT NOT NULL, points INTEGER NOT NULL DEFAULT 420
            );
            CREATE TABLE IF NOT EXISTS inspiration_topics (
              id TEXT PRIMARY KEY, channel TEXT NOT NULL, title TEXT NOT NULL, summary TEXT,
              body TEXT, keywords TEXT, source_name TEXT, source_url TEXT,
              market TEXT, lang TEXT, heat INTEGER, heat_note TEXT, badge TEXT,
              updated_at TEXT, sort_order INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS topic_favorites (
              user_id TEXT NOT NULL, topic_id TEXT NOT NULL, created_at TEXT,
              PRIMARY KEY(user_id, topic_id)
            );
            CREATE TABLE IF NOT EXISTS shop_products (
              id TEXT PRIMARY KEY, title TEXT NOT NULL, intro TEXT, category TEXT, cover TEXT,
              body TEXT, sources TEXT, license TEXT, price INTEGER NOT NULL,
              stock INTEGER NOT NULL DEFAULT 10,
              creator_id TEXT, creator_name TEXT, status TEXT NOT NULL DEFAULT 'pending',
              sales INTEGER NOT NULL DEFAULT 0, rating REAL, created_at TEXT, updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS purchases (
              id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, product_id TEXT,
              price INTEGER, created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS points_ledger (
              id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, delta INTEGER,
              reason TEXT, meta TEXT, created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS feedback (
              id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, content TEXT, contact TEXT,
              page TEXT, status TEXT NOT NULL DEFAULT 'open', created_at TEXT, resolved_at TEXT
            );
            CREATE TABLE IF NOT EXISTS analytics_events (
              id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, name TEXT,
              page TEXT, meta TEXT, created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT)
            """
        )
        cols = {r["name"] for r in c.execute("PRAGMA table_info(shop_products)").fetchall()}
        if "stock" not in cols:
            c.execute("ALTER TABLE shop_products ADD COLUMN stock INTEGER NOT NULL DEFAULT 10")
        c.execute("INSERT OR IGNORE INTO users(id,created_at,points) VALUES(?,?,?)",
                  (DEFAULT_USER, store.now_iso(), 420))
        c.execute("INSERT OR IGNORE INTO points_ledger(user_id,delta,reason,meta,created_at) VALUES(?,?,?,?,?)",
                  (DEFAULT_USER, 420, "新用户创作基金", "{}", store.now_iso()))
        for key, value in {
            "group_qr": "", "group_name": "出海灵感交流群",
            "approve_reward": str(APPROVE_REWARD), "commission": str(COMMISSION),
            "feedback_notice": "反馈会进入运营处理队列，通常 1–2 个工作日内查看。",
        }.items():
            c.execute("INSERT OR IGNORE INTO app_settings(key,value) VALUES(?,?)", (key, value))
        _seed_topics(c)
        _seed_products(c)
        # 清理历史数据里的“人工精选”等措辞，避免旧库继续展示
        c.execute("UPDATE inspiration_topics SET source_name=REPLACE(source_name,' · 人工精选',''), heat_note='', "
                  "badge=REPLACE(REPLACE(badge,'编辑精选','热门讨论'),'精选线索','趋势线索')")
        c.execute("UPDATE inspiration_topics SET source_name=REPLACE(source_name,' · 精选线索','')")
        c.execute("UPDATE shop_products SET sources=REPLACE(sources,'（人工精选）','')")
        for pid, stock in (("P-1001", 5), ("P-1002", 10), ("P-1003", 8)):
            c.execute("UPDATE shop_products SET stock=? WHERE id=? AND stock=10", (stock, pid))


def _seed_topics(c):
    rows = [
        ("T-ZH-001", "zhihu", "如果给蜀军提供不限量的方便面，诸葛亮能否击败曹魏？",
         "火锅配奶茶的高赞回答：不推演战略，用第一人称故事讲方便面进入三国后各路人马的反应。适合拆解“历史梗 + 日常消费品”的跨文化叙事。",
         NOODLE_BODY, ["三国", "方便面", "历史脑洞", "跨文化叙事"],
         "知乎", "https://www.zhihu.com/search?type=content&q=%E5%A6%82%E6%9E%9C%E7%BB%99%E8%9C%80%E5%86%9B%E6%8F%90%E4%BE%9B%E4%B8%8D%E9%99%90%E9%87%8F%E7%9A%84%E6%96%B9%E4%BE%BF%E9%9D%A2",
         "日本", "zh", None, "", "今日推荐", "2026-12-06 09:20:00", 100),
        ("T-ZH-002", "zhihu", "为什么年轻人又开始喜欢“赶集”了？",
         "从城市市集到县城大集，讨论线下社交、烟火气和“可触摸的消费”。适合做生活方式类内容出海。",
         "赶集重新流行，可能不是因为怀旧，而是年轻人需要一种不表演的社交。摊位、吆喝、现做食物，让消费重新有了身体感。",
         ["市集", "线下社交", "烟火气"], "知乎",
         "https://www.zhihu.com/search?type=content&q=%E5%B9%B4%E8%BD%BB%E4%BA%BA%20%E8%B5%B6%E9%9B%86",
         "日本", "zh", None, "", "热门讨论", "2026-12-06 08:40:00", 90),
        ("T-ZH-003", "zhihu", "中国县城的咖啡店，为什么比一线城市更有故事？",
         "县城咖啡、返乡青年和小镇主理人正在成为内容富矿。讨论空间、身份与消费下沉。",
         "县城咖啡店卖的不只是咖啡，还有“留下来”的可能性。主理人往往同时是设计师、活动组织者和本地关系节点。",
         ["县城", "咖啡", "返乡青年"], "知乎",
         "https://www.zhihu.com/search?type=content&q=%E5%8E%BF%E5%9F%8E%20%E5%92%96%E5%95%A1%E5%BA%97",
         "美国", "zh", None, "", "热门讨论", "2026-12-05 21:10:00", 80),
        ("T-ZH-004", "zhihu", "外国人第一次喝中国白酒是什么体验？",
         "高讨论度的“第一次体验”类问题，评论区自带跨文化误读素材，适合做短视频脚本与风险预演。",
         "白酒的“辣”与“烈”在跨文化语境里常被误读为不友好。真正有效的表达往往不是解释度数，而是先建立共同场景。",
         ["白酒", "第一次体验", "跨文化"], "知乎",
         "https://www.zhihu.com/search?type=content&q=%E5%A4%96%E5%9B%BD%E4%BA%BA%20%E7%99%BD%E9%85%92",
         "法国", "zh", None, "", "热门讨论", "2026-12-05 18:35:00", 70),
        ("T-OS-001", "overseas", "日本年轻人重新讨论“居場所”（属于自己的地方）",
         "在日文社区里，“居場所”被用来讨论咖啡馆、共享空间和不用消费也能停留的角落。可作为“第三空间”选题的当地切口。",
         "キーワード：居場所、サードプレイス、カフェ難民。讨论集中在城市孤独感与低成本社交空间。",
         ["居場所", "third place", "孤独感"], "Reddit r/japanlife",
         "https://www.reddit.com/r/japanlife/", "日本", "ja", None,
         "", "趋势线索", "2026-12-06 07:50:00", 95),
        ("T-OS-002", "overseas", "美国 Gen Z 重新发现“third places”",
         "年轻人在讨论除家与办公室之外的第三空间：社区球场、唱片店、24 小时餐厅。适合中国茶馆、夜市内容切入。",
         "Keywords: third place, Gen Z loneliness, community spaces. 讨论重点是“无需预约、低消费、可独自停留”。",
         ["third place", "Gen Z", "community"], "Reddit r/GenZ",
         "https://www.reddit.com/r/GenZ/", "美国", "en", None,
         "", "趋势线索", "2026-12-06 07:10:00", 92),
        ("T-OS-003", "overseas", "法国年轻人讨论“slow living”与数字断舍离",
         "法语内容社区里，slow living 与“重新学会等待”持续被讨论。中国茶、手作与慢内容具备天然接口。",
         "Mots-clés : slow life, déconnexion, rituel du thé. 讨论偏向日常仪式感，而非效率工具。",
         ["slow living", "déconnexion", "茶"], "MADAME FIGARO",
         "https://www.google.com/search?q=slow+living+jeunes+fran%C3%A7ais", "法国", "fr", None,
         "", "趋势线索", "2026-12-05 22:15:00", 88),
        ("T-OS-004", "overseas", "韩国“갓생”疲惫之后，小确幸内容回潮",
         "从“갓생（自律人生）”到“소확행（小确幸）”，韩国年轻人的内容口味正在转向低压力日常。",
         "키워드: 갓생, 소확행, 번아웃. 讨论集中在过度自律后的反弹与小型治愈消费。",
         ["갓생", "소확행", "burnout"], "Naver Trend",
         "https://search.naver.com/search.naver?query=%EA%B0%93%EC%83%9D", "韩国", "ko", None,
         "", "趋势线索", "2026-12-05 20:05:00", 85),
        ("T-OS-005", "overseas", "德国“二手文化”与修理咖啡馆",
         "Repair Café 与二手交易在德语社区持续活跃，讨论重点是可持续与“东西还能再用一次”。",
         "Keywords: Repair Café, Second Hand, Nachhaltigkeit. 适合耐用消费品与手作内容。",
         ["Repair Café", "二手", "可持续"], "Reddit r/de",
         "https://www.reddit.com/r/de/", "德国", "de", None,
         "", "趋势线索", "2026-12-05 16:40:00", 78),
        ("T-OS-006", "overseas", "英国“cosy cardio”与低门槛运动内容",
         "把运动搬进客厅、强调舒适与可持续，是英国年轻内容社区的新入口。",
         "Keywords: cosy cardio, low impact, home workout. 强调“不痛苦也能动起来”。",
         ["cosy cardio", "wellness"], "TikTok Creative Center",
         "https://www.tiktok.com/tag/cosycardio", "英国", "en", None,
         "", "趋势线索", "2026-12-05 14:20:00", 74),
        ("T-OS-007", "overseas", "东南亚夜市文化在短视频平台回潮",
         "泰国、越南、马来西亚的夜市内容持续被搬运与二次创作，食物、声音与灯光是共同语言。",
         "Keywords: night market, street food, ASMR. 适合餐饮与旅游内容出海。",
         ["night market", "street food"], "YouTube Trends",
         "https://www.youtube.com/feed/trending", "东南亚", "en", None,
         "", "趋势线索", "2026-12-05 12:00:00", 72),
    ]
    for row in rows:
        c.execute(
            """INSERT OR IGNORE INTO inspiration_topics
            (id,channel,title,summary,body,keywords,source_name,source_url,market,lang,heat,heat_note,badge,updated_at,sort_order)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (row[0], row[1], row[2], row[3], row[4], json.dumps(row[5], ensure_ascii=False),
             row[6], row[7], row[8], row[9], row[10], row[11], row[12], row[13], row[14]),
        )


def _seed_products(c):
    rows = [
        ("P-1001", "《三国方便面》跨文化叙事拆解", "把一个高赞历史脑洞拆成可复用的跨文化叙事模板：日常物、熟悉人物、反常识冲突。",
         "文化分析", "gold", NOODLE_BODY,
         "知乎问题“如果给蜀军提供不限量的方便面”高赞回答", "original", 120, 5,
         "U-SEED", "档案馆示例作者", "approved", 0, None),
        ("P-1002", "把中国县城故事讲给日本年轻人的 7 个切口", "7 个可直接用于选题会的切口，每个附一个误读风险提示。",
         "研究洞察", "red", "1. 地方小店的“主理人”身份\n2. 不表演的日常劳动\n3. 小城青年与返乡\n4. 价格透明带来的信任\n5. 空间而非景点\n6. 方言与声音\n7. 节庆之外的时间\n\n每条都建议先做小流量测试，再决定是否加码。",
         "作者独立整理，基于公开讨论与个人观察", "original", 90, 10,
         "U-SEED", "档案馆示例作者", "approved", 0, 4.8),
        ("P-1003", "春节短视频出海：30 秒脚本模板与误读清单", "含开场钩子、家庭场景、结尾行动号召，以及 5 条常见误读提醒。",
         "内容脚本", "green", "【0-3s】先给声音：锅铲、鞭炮、笑声。\n【3-12s】一个具体家庭动作，不解释背景。\n【12-24s】字幕补一句当地读者需要的语境。\n【24-30s】邀请对方分享自己的节日记忆。\n\n误读清单：红包金额、长辈权威、龙符号、集体主义、饮食禁忌。",
         "作者原创脚本模板", "original", 150, 8,
         "U-SEED", "档案馆示例作者", "approved", 0, 4.6),
    ]
    for row in rows:
        c.execute(
            """INSERT OR IGNORE INTO shop_products
            (id,title,intro,category,cover,body,sources,license,price,stock,creator_id,creator_name,status,sales,rating,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7], row[8], row[9],
             row[10], row[11], row[12], row[13], row[14], store.now_iso(), store.now_iso()),
        )


# ------------------------------------------------------------------ 用户 / 积分
def ensure_user(uid):
    with _lock, _conn() as c:
        c.execute("INSERT OR IGNORE INTO users(id,created_at,points) VALUES(?,?,?)", (uid, store.now_iso(), 420))
        row = c.execute("SELECT points FROM users WHERE id=?", (uid,)).fetchone()
    return row["points"]


def _add_points(c, uid, delta, reason, meta=None):
    c.execute("UPDATE users SET points=points+? WHERE id=?", (delta, uid))
    c.execute("INSERT INTO points_ledger(user_id,delta,reason,meta,created_at) VALUES(?,?,?,?,?)",
              (uid, delta, reason, json.dumps(meta or {}, ensure_ascii=False), store.now_iso()))


def _points(c, uid):
    row = c.execute("SELECT points FROM users WHERE id=?", (uid,)).fetchone()
    return row["points"] if row else 0


# ------------------------------------------------------------------ 灵感库
def list_topics(uid, channel="zhihu", q="", market="", lang="", sort="latest"):
    channel = channel if channel in ("zhihu", "overseas") else "zhihu"
    sql = "SELECT * FROM inspiration_topics WHERE channel=?"
    args = [channel]
    if q:
        sql += " AND (title LIKE ? OR summary LIKE ? OR keywords LIKE ?)"
        like = f"%{q}%"
        args += [like, like, like]
    if market and market != "全部":
        sql += " AND market=?"
        args.append(market)
    if lang:
        sql += " AND lang=?"
        args.append(lang)
    sql += " ORDER BY sort_order DESC" if sort == "recommended" else " ORDER BY updated_at DESC, sort_order DESC"
    with _conn() as c:
        rows = [dict(r) for r in c.execute(sql, args).fetchall()]
        favs = {r["topic_id"] for r in c.execute("SELECT topic_id FROM topic_favorites WHERE user_id=?", (uid,)).fetchall()}
    for row in rows:
        row["keywords"] = json.loads(row.get("keywords") or "[]")
        row["favorite"] = row["id"] in favs
    return rows


def toggle_favorite(uid, topic_id):
    with _lock, _conn() as c:
        exists = c.execute("SELECT 1 FROM topic_favorites WHERE user_id=? AND topic_id=?", (uid, topic_id)).fetchone()
        if exists:
            c.execute("DELETE FROM topic_favorites WHERE user_id=? AND topic_id=?", (uid, topic_id))
            favorite = False
        else:
            c.execute("INSERT INTO topic_favorites(user_id,topic_id,created_at) VALUES(?,?,?)", (uid, topic_id, store.now_iso()))
            favorite = True
    return favorite


# ------------------------------------------------------------------ 灵感商店
def list_products(uid, q="", category="", sort="recommended", max_price=0):
    sql = "SELECT * FROM shop_products WHERE 1=1"
    args = []
    if q:
        sql += " AND (title LIKE ? OR intro LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    if category and category != "全部":
        sql += " AND category=?"
        args.append(category)
    if max_price:
        try:
            limit = int(max_price)
        except (TypeError, ValueError):
            limit = 0
        if limit > 0:
            sql += " AND price<=?"
            args.append(limit)
    orders = {
        "recommended": " ORDER BY sales DESC, updated_at DESC",
        "sales": " ORDER BY sales DESC, updated_at DESC",
        "newest": " ORDER BY created_at DESC",
        "rating": " ORDER BY (rating IS NULL), rating DESC, sales DESC",
        "price_asc": " ORDER BY price ASC",
        "price_desc": " ORDER BY price DESC",
    }
    sql += orders.get(sort, orders["recommended"])
    with _conn() as c:
        rows = [dict(r) for r in c.execute(sql, args).fetchall()]
        mine = {r["product_id"] for r in c.execute("SELECT product_id FROM purchases WHERE user_id=?", (uid,)).fetchall()}
        points = _points(c, uid)
    for row in rows:
        row["purchased"] = row["id"] in mine
        row["own"] = row.get("creator_id") == uid
        row["stock"] = int(row.get("stock") or 0)
        row["soldOut"] = row["stock"] <= 0
        row["body"] = row.get("body") if (row["purchased"] or row["own"]) else ""
        row["bodyPreview"] = (row.get("body") or "")[:160]
    return {"products": rows, "points": points, "categories": CATEGORIES}


def get_product(uid, pid):
    with _conn() as c:
        row = c.execute("SELECT * FROM shop_products WHERE id=?", (pid,)).fetchone()
        if not row:
            return None
        product = dict(row)
        product["stock"] = int(product.get("stock") or 0)
        product["soldOut"] = product["stock"] <= 0
        product["purchased"] = bool(c.execute("SELECT 1 FROM purchases WHERE user_id=? AND product_id=?", (uid, pid)).fetchone())
        product["own"] = product.get("creator_id") == uid
        if not (product["purchased"] or product["own"]):
            product["body"] = product.get("body", "")[:400]
        product["points"] = _points(c, uid)
        return product


def create_product(uid, data):
    title = (data.get("title") or "").strip()
    body = (data.get("body") or "").strip()
    if len(title) < 4 or len(title) > 80:
        return {"error": "标题需 4–80 字"}
    if len(body) < 50:
        return {"error": "正文至少 50 字，才能提交审核"}
    if data.get("license") not in ("original", "authorized"):
        return {"error": "请选择原创或合法授权声明"}
    if not data.get("declaration"):
        return {"error": "请勾选原创 / 授权声明"}
    try:
        price = int(data.get("price") or 0)
    except (TypeError, ValueError):
        return {"error": "积分价格必须是整数"}
    if price < 10 or price > 5000:
        return {"error": "积分价格需在 10–5000 之间"}
    try:
        stock = int(data.get("stock") or 10)
    except (TypeError, ValueError):
        return {"error": "出售数量必须是整数"}
    if stock < 1 or stock > 999:
        return {"error": "出售数量需在 1–999 之间"}
    category = data.get("category") if data.get("category") in CATEGORIES else "其他"
    pid = "P-" + uuid.uuid4().hex[:7].upper()
    with _lock, _conn() as c:
        c.execute(
            """INSERT INTO shop_products
            (id,title,intro,category,cover,body,sources,license,price,stock,creator_id,creator_name,status,sales,rating,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (pid, title, (data.get("intro") or "").strip()[:300], category,
             data.get("cover") if data.get("cover") in ("gold", "red", "green", "ink") else "gold",
             body, (data.get("sources") or "").strip()[:500], data["license"], price, stock, uid, "访客研究员",
             "pending", 0, None, store.now_iso(), store.now_iso()),
        )
    return {"ok": True, "id": pid, "status": "pending",
            "message": "已提交审核。审核通过后将发放创作积分，售出后按比例结算收益。"}


def approve_product(pid):
    with _lock, _conn() as c:
        row = c.execute("SELECT * FROM shop_products WHERE id=?", (pid,)).fetchone()
        if not row:
            return {"error": "商品不存在"}
        if row["status"] == "approved":
            return {"ok": True, "already": True, "status": "approved"}
        c.execute("UPDATE shop_products SET status='approved', updated_at=? WHERE id=?", (store.now_iso(), pid))
        reward = int(c.execute("SELECT value FROM app_settings WHERE key='approve_reward'").fetchone()["value"])
        _add_points(c, row["creator_id"], reward, f"商品审核通过奖励 · {row['title']}", {"productId": pid})
        points = _points(c, row["creator_id"])
    return {"ok": True, "status": "approved", "reward": reward, "points": points}


def purchase(uid, pid):
    with _lock, _conn() as c:
        row = c.execute("SELECT * FROM shop_products WHERE id=?", (pid,)).fetchone()
        if not row:
            return {"error": "商品不存在"}
        if row["status"] != "approved":
            return {"error": "商品还在审核中，暂不可购买"}
        if row["creator_id"] == uid:
            return {"error": "这是你自己发布的商品"}
        if int(row["stock"] or 0) <= 0:
            return {"error": "这件灵感已经售罄"}
        if c.execute("SELECT 1 FROM purchases WHERE user_id=? AND product_id=?", (uid, pid)).fetchone():
            return {"ok": True, "already": True, "points": _points(c, uid), "product": get_product(uid, pid)}
        points = _points(c, uid)
        if points < row["price"]:
            return {"error": f"积分不足，还差 {row['price'] - points} 积分"}
        rate = float(c.execute("SELECT value FROM app_settings WHERE key='commission'").fetchone()["value"])
        _add_points(c, uid, -row["price"], f"购买灵感商品 · {row['title']}", {"productId": pid})
        _add_points(c, row["creator_id"], int(row["price"] * rate), f"商品售出收益 · {row['title']}", {"productId": pid})
        c.execute("INSERT INTO purchases(user_id,product_id,price,created_at) VALUES(?,?,?,?)",
                  (uid, pid, row["price"], store.now_iso()))
        c.execute("UPDATE shop_products SET sales=sales+1, stock=MAX(stock-1,0), updated_at=? WHERE id=?", (store.now_iso(), pid))
        points = _points(c, uid)
    return {"ok": True, "points": points, "product": get_product(uid, pid),
            "message": f"购买成功，创作者获得 {int(row['price'] * rate)} 积分收益。"}


def me(uid):
    with _conn() as c:
        row = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not row:
            return {"id": uid, "points": 0, "purchases": [], "products": [], "earnings": 0}
        purchases = [dict(r) for r in c.execute(
            "SELECT p.id, p.title, p.price, p.category, pu.created_at FROM purchases pu JOIN shop_products p ON p.id=pu.product_id WHERE pu.user_id=? ORDER BY pu.id DESC",
            (uid,)).fetchall()]
        products = [dict(r) for r in c.execute(
            """SELECT p.id, p.title, p.status, p.price, p.stock, p.sales,
               COALESCE((SELECT SUM(l.delta) FROM points_ledger l
                 WHERE l.reason LIKE '商品售出收益%' AND l.meta LIKE '%'||p.id||'%'), 0) AS earned
               FROM shop_products p WHERE p.creator_id=? ORDER BY p.created_at DESC""", (uid,)).fetchall()]
    earnings = sum(p["earned"] for p in products)
    return {"id": uid, "points": row["points"], "purchases": purchases,
            "products": products, "earnings": earnings}


def config():
    with _conn() as c:
        rows = c.execute("SELECT key,value FROM app_settings").fetchall()
    data = {r["key"]: r["value"] for r in rows}
    return {
        "groupName": data.get("group_name", ""),
        "groupQr": data.get("group_qr", ""),
        "approveReward": int(data.get("approve_reward", APPROVE_REWARD)),
        "commission": float(data.get("commission", COMMISSION)),
        "feedbackNotice": data.get("feedback_notice", ""),
    }


def save_config(data):
    allowed = {"group_qr": (data.get("groupQr") or "").strip()[:500],
               "group_name": (data.get("groupName") or "").strip()[:40]}
    with _lock, _conn() as c:
        for key, value in allowed.items():
            c.execute("INSERT OR REPLACE INTO app_settings(key,value) VALUES(?,?)", (key, value))
    return config()


# ------------------------------------------------------------------ 反馈 / 埋点
def add_feedback(uid, data):
    content = (data.get("content") or "").strip()
    if len(content) < 4:
        return {"error": "请至少写 4 个字，方便我们理解问题"}
    if len(content) > 2000:
        content = content[:2000]
    with _lock, _conn() as c:
        cur = c.execute("INSERT INTO feedback(user_id,content,contact,page,status,created_at) VALUES(?,?,?,?,?,?)",
                        (uid, content, (data.get("contact") or "").strip()[:120],
                         (data.get("page") or "").strip()[:60], "open", store.now_iso()))
        fid = cur.lastrowid
    return {"ok": True, "id": fid, "message": "反馈已收到，会进入运营处理队列。"}


def list_feedback(limit=8):
    with _conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM feedback ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]
        total = c.execute("SELECT COUNT(*) AS n FROM feedback").fetchone()["n"]
        open_count = c.execute("SELECT COUNT(*) AS n FROM feedback WHERE status='open'").fetchone()["n"]
    return {"items": rows, "total": total, "open": open_count}


def resolve_feedback(fid):
    with _lock, _conn() as c:
        c.execute("UPDATE feedback SET status='resolved', resolved_at=? WHERE id=?", (store.now_iso(), fid))
    return {"ok": True}


def track(uid, data):
    name = (data.get("name") or "").strip()[:60]
    if not name:
        return {"ok": False}
    with _lock, _conn() as c:
        c.execute("INSERT INTO analytics_events(user_id,name,page,meta,created_at) VALUES(?,?,?,?,?)",
                  (uid, name, (data.get("page") or "").strip()[:40],
                   json.dumps(data.get("meta") or {}, ensure_ascii=False)[:1000], store.now_iso()))
    return {"ok": True}


def analytics():
    with _conn() as c:
        total = c.execute("SELECT COUNT(*) AS n FROM analytics_events").fetchone()["n"]
        uv = c.execute("SELECT COUNT(DISTINCT user_id) AS n FROM analytics_events").fetchone()["n"]
        pv = c.execute("SELECT COUNT(*) AS n FROM analytics_events WHERE name='page_view'").fetchone()["n"]
        by_name = [dict(r) for r in c.execute(
            "SELECT name, COUNT(*) AS n FROM analytics_events GROUP BY name ORDER BY n DESC LIMIT 10").fetchall()]
        pages = [dict(r) for r in c.execute(
            "SELECT page, COUNT(*) AS n FROM analytics_events WHERE page<>'' GROUP BY page ORDER BY n DESC LIMIT 6").fetchall()]
        fb_total = c.execute("SELECT COUNT(*) AS n FROM feedback").fetchone()["n"]
        fb_open = c.execute("SELECT COUNT(*) AS n FROM feedback WHERE status='open'").fetchone()["n"]
        purchases = c.execute("SELECT COUNT(*) AS n FROM purchases").fetchone()["n"]
        products = c.execute("SELECT COUNT(*) AS n FROM shop_products WHERE status='approved'").fetchone()["n"]
    return {"events": total, "uv": uv, "pv": pv, "byName": by_name, "pages": pages,
            "feedbackTotal": fb_total, "feedbackOpen": fb_open, "purchases": purchases, "products": products}
