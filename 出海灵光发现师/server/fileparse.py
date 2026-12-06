"""从上传文件中提取纯文本（零依赖，仅用标准库）。

支持：
  - .txt / .md / .csv / .json / 其它文本：按 UTF-8（失败回退 GBK）解码
  - .docx：解压 word/document.xml，剥离标签
  - .pdf：尽力抽取可读文本流（无外部依赖，效果有限，失败返回空串）
"""
import io
import re
import zipfile
import html as _html


def _decode_bytes(raw: bytes) -> str:
    for enc in ("utf-8", "gb18030", "big5", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _docx_text(raw: bytes) -> str:
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        return ""
    parts = []
    for name in zf.namelist():
        if name.startswith("word/") and name.endswith(".xml") and "document" in name:
            xml = zf.read(name).decode("utf-8", "replace")
            # 段落与换行
            xml = xml.replace("</w:p>", "\n")
            xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
            text = re.sub(r"<[^>]+>", "", xml)
            text = _html.unescape(text)
            parts.append(text)
    return "\n".join(p for p in parts if p.strip())


def _pdf_text(raw: bytes) -> str:
    """尽力而为：解压可见文本流，抽取括号内字符串。无依赖，不保证完整。"""
    out = []
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
        for name in zf.namelist():
            if name.endswith(".txt"):
                out.append(_decode_bytes(zf.read(name)))
    except zipfile.BadZipFile:
        pass
    if out:
        return "\n".join(out)
    # 退化为正则抽取 BT...ET 文本片段
    try:
        s = raw.decode("latin-1", "ignore")
    except Exception:
        return ""
    chunks = re.findall(r"\(([^()]{2,})\)\s*Tj", s)
    return " ".join(chunks)


_HANDLERS = {
    ".txt": _decode_bytes, ".md": _decode_bytes, ".markdown": _decode_bytes,
    ".csv": _decode_bytes, ".json": _decode_bytes, ".log": _decode_bytes,
    ".docx": _docx_text, ".pdf": _pdf_text,
}


def extract_text(filename: str, raw: bytes) -> str:
    """返回提取出的纯文本；无法解析时返回空串。"""
    if not raw:
        return ""
    name = (filename or "").lower()
    for ext, fn in _HANDLERS.items():
        if name.endswith(ext):
            try:
                return (fn(raw) if fn is not _decode_bytes else _decode_bytes(raw)).strip()
            except Exception:
                return ""
    # 未知扩展名：尝试当文本解码
    return _decode_bytes(raw).strip()
