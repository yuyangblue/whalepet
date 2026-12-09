# -*- coding: utf-8 -*-
"""网页读取插件（v129）。参考 MCP server-fetch：抓 HTML 转纯文本。

只做 GET，不跑 JS、不存 Cookie，超时 12 秒，单页最多 400KB。
搜索走 DuckDuckGo 的 html 端点，不调任何需要密钥的 API。
"""
from __future__ import annotations

import html as htmllib
import re
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0 Safari/537.36")
TAG = re.compile(r"<(script|style|noscript|svg|iframe)[^>]*>.*?</\1>", re.S | re.I)
ANY = re.compile(r"<[^>]+>")
WS = re.compile(r"[ \t\r\f\v]+")
NL = re.compile(r"\n{3,}")


def _fetch(url, timeout=12, cap=400 * 1024):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.5",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.7",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read(cap + 1)
        head = r.headers.get("Content-Type") or ""
    charset = "utf-8"
    m = re.search(r"charset=([A-Za-z0-9_-]+)", head)
    if m:
        charset = m.group(1)
    return raw[:cap].decode(charset, "replace")


def _text(s):
    s = TAG.sub(" ", s)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</(p|div|li|h[1-6]|tr)>", "\n", s, flags=re.I)
    s = ANY.sub(" ", s)
    s = htmllib.unescape(s)
    s = WS.sub(" ", s)
    s = NL.sub("\n\n", s)
    return "\n".join(line.strip() for line in s.split("\n")).strip()


def setup(ctx):
    def cap():
        try:
            return max(300, min(8000, int(ctx.get_cfg().get("maxChars") or 3000)))
        except Exception:
            return 3000

    def web_get(a):
        url = str(a.get("url") or "").strip()
        if not url:
            return {"ok": False, "summary": "没给网址"}
        if not re.match(r"^https?://", url, re.I):
            url = "https://" + url
        try:
            raw = _fetch(url)
        except Exception as e:      # noqa: BLE001
            return {"ok": False, "summary": "抓不到：%s" % str(e)[:140]}
        title = ""
        m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
        if m:
            title = htmllib.unescape(ANY.sub("", m.group(1))).strip()[:120]
        body = _text(raw)
        n = cap()
        more = "" if len(body) <= n else "\n…（正文约 %d 字，只给前 %d 字）" % (len(body), n)
        head = "《%s》" % title if title else url
        return {"ok": True, "summary": "%s %s\n%s%s" % (head, url, body[:n], more)}

    def web_search(a):
        q = str(a.get("q") or "").strip()
        if not q:
            return {"ok": False, "summary": "没给搜索词"}
        try:
            n = max(1, min(10, int(a.get("limit") or 5)))
        except Exception:
            n = 5
        url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(q) + "&kl=cn-zh"
        try:
            raw = _fetch(url)
        except Exception as e:      # noqa: BLE001
            return {"ok": False, "summary": "搜索失败（可能是网络）：%s" % str(e)[:120]}
        hits = re.findall(
            r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', raw, re.S | re.I)
        rows = []
        for href, t in hits:
            href = htmllib.unescape(href)
            m = re.search(r"uddg=([^&]+)", href)
            if m:
                href = urllib.parse.unquote(m.group(1))
            title = htmllib.unescape(ANY.sub("", t)).strip()
            if title:
                rows.append("%s\n  %s" % (title, href))
            if len(rows) >= n:
                break
        if not rows:
            return {"ok": False, "summary": "没搜到结果（也可能是 DuckDuckGo 拦了）"}
        return {"ok": True, "summary": "「%s」搜到 %d 条：\n%s" % (q, len(rows), "\n".join(rows))}

    ctx.register_tool("web_get", "抓一个网页的正文（自动去掉标签和脚本）", {
        "type": "object", "properties": {
            "url": {"type": "string", "description": "网页地址，可以不带 https://"}},
        "required": ["url"]}, web_get)
    ctx.register_tool("web_search", "用一句话搜索网页，返回标题和链接", {
        "type": "object", "properties": {
            "q": {"type": "string", "description": "搜索词"},
            "limit": {"type": "integer", "description": "要几条，默认 5"}},
        "required": ["q"]}, web_search)
