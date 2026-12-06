"""原文分段：每个段落分配稳定的 paragraph_id，保留原始顺序与全文。"""
import re


def split_paragraphs(text: str):
    text = (text or "").replace("\r\n", "\n").strip()
    if not text:
        return []
    # 先按空行切分自然段
    raw_blocks = [b.strip() for b in re.split(r"\n\s*\n+", text) if b.strip()]
    # 单段过长时按句子重组为多个段落，避免整篇只有一段
    blocks = []
    for block in raw_blocks:
        if len(block) <= 220:
            blocks.append(block)
            continue
        sentences = re.split(r"(?<=[。！？!?；;])\s*", block)
        sentences = [s for s in sentences if s]
        buf = ""
        for s in sentences:
            if len(buf) + len(s) > 150 and buf:
                blocks.append(buf)
                buf = s
            else:
                buf += s
        if buf:
            blocks.append(buf)
    if not blocks:
        blocks = [text]
    return [
        {"id": f"p{i}", "index": i, "text": b}
        for i, b in enumerate(blocks, 1)
    ]


def pick_quote(paragraph: str, keyword: str = "", limit: int = 42) -> str:
    """从段落里取一句与关键词最相关、适合做卡片引用的原句。"""
    sentences = [s for s in re.split(r"(?<=[。！？!?])", paragraph) if s.strip()]
    chosen = None
    if keyword:
        for s in sentences:
            if keyword in s:
                chosen = s
                break
    if not chosen:
        chosen = sentences[0] if sentences else paragraph
    chosen = chosen.strip()
    return chosen if len(chosen) <= limit else chosen[: limit - 1] + "…"
