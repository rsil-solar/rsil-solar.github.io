#!/usr/bin/env python3
"""Publish 1 daily Chinese solar news commentary article to blog/daily-YYYY-MM-DD/, update sitemap.xml, and notify Telegram/LINE."""

from __future__ import annotations

import html
import json
import os
import pathlib
import re
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parents[2]
TW_TZ = timezone(timedelta(hours=8))
NEWS_FILE = ROOT / "data" / "solar-news.json"
PUBLISHED_FILE = ROOT / "data" / "published-posts.json"
SITEMAP_FILE = ROOT / "sitemap.xml"

DAILY_IMAGES = [
    "https://rsil.tw/images/backgrounds/tesla-solar-hero.jpg",
    "https://rsil.tw/images/blog/1.jpg",
    "https://rsil.tw/images/blog/2.jpg",
    "https://rsil.tw/images/blog/3.jpg",
    "https://rsil.tw/images/blog/4.jpg",
    "https://rsil.tw/images/blog/5.jpg",
    "https://rsil.tw/images/blog/1generate.jpg",
    "https://rsil.tw/images/blog/2generate.jpg",
    "https://rsil.tw/images/blog/3generate.jpg",
    "https://rsil.tw/images/blog/4generate.jpg",
    "https://rsil.tw/images/blog/blog-post-1.jpg",
    "https://rsil.tw/images/blog/blog-post-2.jpg",
    "https://rsil.tw/images/blog/blog-post-3.jpg",
    "https://rsil.tw/images/portfolio/12.jpg",
    "https://rsil.tw/images/portfolio/22.jpg",
    "https://rsil.tw/images/portfolio/32.jpg",
    "https://rsil.tw/images/portfolio/42.jpg",
    "https://rsil.tw/images/portfolio/52.jpg",
]


def pick_daily_image(date_str: str, published: list[dict]) -> str:
    last_img = published[0].get("image") if published else None
    day_idx = sum(ord(c) for c in date_str) + len(published)
    for offset in range(len(DAILY_IMAGES)):
        candidate = DAILY_IMAGES[(day_idx + offset) % len(DAILY_IMAGES)]
        if candidate != last_img:
            return candidate
    return DAILY_IMAGES[0]


def resolve_google_news_url(link: str) -> str:
    if "news.google.com/rss/articles/" not in link:
        return link
    try:
        req = urllib.request.Request(link, headers={"User-Agent": "Mozilla/5.0"})
        page = urllib.request.urlopen(req, timeout=8).read().decode("utf-8", errors="ignore")
        m_sig = re.search(r'data-n-a-sg="([^"]+)"', page)
        m_ts = re.search(r'data-n-a-ts="([^"]+)"', page)
        m_id = re.search(r"/articles/([^?]+)", link)
        if not (m_sig and m_ts and m_id):
            return link
        art_id, sig, ts = m_id.group(1), m_sig.group(1), m_ts.group(1)
        payload = json.dumps([[
            [
                "Fbv4je",
                json.dumps([
                    "garturlreq",
                    [["X", "X", ["X", "X"], None, None, 1, 1, "US:en", None, 1, None, None, None, None, None, 0, 1],
                     "X", "X", 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0],
                    art_id, int(ts), sig,
                ]),
                None,
                "generic",
            ]
        ]])
        body = urllib.parse.urlencode({"f.req": payload}).encode("utf-8")
        r2 = urllib.request.Request(
            "https://news.google.com/_/DotsSplashUi/data/batchexecute",
            data=body,
            headers={
                "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
                "User-Agent": "Mozilla/5.0",
            },
        )
        res = urllib.request.urlopen(r2, timeout=8).read().decode("utf-8", errors="ignore")
        m_url = re.search(r'garturlres\\",\\"(https?://[^\\"]+)\\"', res)
        if m_url:
            return m_url.group(1).replace("\\u003d", "=").replace("\\u0026", "&")
    except Exception as exc:
        print(f"Google News decode skipped: {exc}")
    return link


def fetch_article_image(article_url: str, slug: str) -> str | None:
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        }
        req = urllib.request.Request(article_url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            art_html = resp.read(200000).decode("utf-8", errors="ignore")
        og = (
            re.search(r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]+content=["\']([^"\']+)["\']', art_html, re.I)
            or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\']', art_html, re.I)
        )
        if not og:
            return None
        img_url = urllib.parse.urljoin(article_url, html.unescape(og.group(1).strip()))
        img_req = urllib.request.Request(img_url, headers={**headers, "Referer": article_url})
        with urllib.request.urlopen(img_req, timeout=10) as img_resp:
            ctype = (img_resp.headers.get("Content-Type") or "").lower()
            data = img_resp.read(3 * 1024 * 1024)
        if len(data) < 5000 or ("image" not in ctype and not img_url.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))):
            return None
        ext = ".png" if "png" in ctype else (".webp" if "webp" in ctype else ".jpg")
        img_dir = ROOT / "images" / "blog"
        img_dir.mkdir(parents=True, exist_ok=True)
        out_path = img_dir / f"{slug}{ext}"
        out_path.write_bytes(data)
        return f"https://rsil.tw/images/blog/{slug}{ext}"
    except Exception as exc:
        print(f"Article image fetch skipped: {exc}")
        return None


def generate_commentary(item: dict, api_key: str) -> list[str]:
    if api_key:
        prompt = (
            "你是紅盾國際有限公司的太陽能產業分析師。請根據以下新聞標題與來源，"
            "用台灣繁體中文撰寫 3 段簡潔專業的產業觀察短評（每段 80-120 字，總計約 350 字）：\n"
            f"新聞標題：{item['title']}\n"
            f"新聞來源：{item.get('source', '業界報導')}\n"
            f"地區：{item.get('region', '台灣')}\n\n"
            "要求：\n"
            "1. 第一段：客觀整理這則趨勢的背景與核心重點（不可捏造新聞中沒有的數字）。\n"
            "2. 第二段：分析對台灣廠房或屋主的實質影響（可結合屋頂隔熱降溫 3-5°C、台電 20 年保證收購、或經濟部 115 年度 GL001913 屋頂型躉購費率背景）。\n"
            "3. 第三段：給台灣屋主的務實評估建議（提醒實際建置容量與收益須以現場勘查為準）。\n"
            "請直接輸出 3 段文字，段落之間用空行分隔，不要加標題或 Markdown 符號。"
        )
        for model in ("gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-flash-latest"):
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
                payload = json.dumps({
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.4, "maxOutputTokens": 700},
                }).encode("utf-8")
                req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                text = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "").strip()
                paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
                if len(paras) >= 2:
                    return paras[:4]
            except Exception as exc:
                print(f"Gemini {model} skipped: {exc}")

    region = item.get("region", "台灣")
    source = item.get("source") or "產業媒體"
    return [
        f"根據{source}最新報導，{region}太陽能與再生能源市場持續推進（主題：「{item['title']}」）。隨著企業減碳需求與綠電政策逐步落實，太陽光電已成為工商業廠房與建築物提升能源韌性的重要選項。",
        "對台灣屋主與廠房企業主而言，屋頂太陽能除了能配合台電 20 年保證收購機制或降低白天尖峰用電成本外，模組遮陽也能讓頂樓室內降溫約 3 至 5 度，兼顧隔熱與長期資產活化。",
        "若您正評估自家廠房或住家屋頂是否適合建置，建議可先使用紅盾官網「30 秒屋頂收益試算器」（依約 2.5 坪/kWp、550W 模組與經濟部 115 年度 GL001913 費率級距估算），再預約免費現場勘查，以實際結構、遮蔭與台電併網條件為準。"
    ]


def render_article_html(slug: str, item: dict, paragraphs: list[str], date_str: str) -> str:
    title = html.escape(item["title"])
    source = html.escape(item.get("source") or "業界報導")
    region = html.escape(item.get("region") or "台灣")
    orig_link = html.escape(item["link"])
    image = html.escape(item.get("image") or "https://rsil.tw/images/blog/blog-post-1.jpg")
    page_url = f"https://rsil.tw/blog/{slug}/"
    desc = html.escape(paragraphs[0][:140])
    body_html = "\n          ".join(f"<p>{html.escape(p)}</p>" for p in paragraphs)

    return f"""<!DOCTYPE html>
<html lang="zh-tw">
<head>
\t<meta charset="utf-8">
\t<title>{title} | 紅盾國際太陽能觀察</title>
\t<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1">
\t<meta name="description" content="{desc}">
\t<meta name="author" content="紅盾國際">
\t<link rel="canonical" href="{page_url}">
\t<meta property="og:type" content="article">
\t<meta property="og:locale" content="zh_TW">
\t<meta property="og:title" content="{title}">
\t<meta property="og:description" content="{desc}">
\t<meta property="og:url" content="{page_url}">
\t<meta property="og:image" content="{image}">
\t<link rel="stylesheet" href="https://rsil.tw/plugins/bootstrap/bootstrap.min.css">
\t<link rel="stylesheet" href="https://rsil.tw/plugins/themify-icons/themify-icons.css">
\t<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700&family=Space+Grotesk:wght@400;500;600;700&display=swap">
\t<link rel="stylesheet" href="https://rsil.tw/css/style.min.css" media="screen">
\t<link rel="stylesheet" href="https://rsil.tw/css/custom.min.css?v=20261228g" media="screen">
\t<link rel="shortcut icon" href="https://rsil.tw/images/favicon.png?v=20261229" type="image/x-icon">
\t<link rel="icon" href="https://rsil.tw/images/favicon.png?v=20261229" type="image/x-icon">
\t<script async src="https://www.googletagmanager.com/gtag/js?id=G-LRXBMYQ69X"></script>
\t<script>
\t  window.dataLayer = window.dataLayer || [];
\t  function gtag(){{dataLayer.push(arguments);}}
\t  gtag('js', new Date());
\t  gtag('config', 'G-LRXBMYQ69X');
\t</script>
\t<script type="application/ld+json">
\t{{
\t  "@context": "https://schema.org",
\t  "@type": "Article",
\t  "headline": {json.dumps(item["title"], ensure_ascii=False)},
\t  "datePublished": "{date_str}",
\t  "author": {{"@type": "Organization", "name": "紅盾國際有限公司"}},
\t  "publisher": {{"@type": "Organization", "name": "紅盾國際有限公司", "url": "https://rsil.tw/"}}
\t}}
\t</script>
</head>
<body id="body" data-spy="scroll" data-target=".navbar" data-offset="55">
  <div id="content">

<section class="sticky-top navigation">
\t<div class="container">
\t\t<nav class="navbar navbar-expand-lg navbar-dark">
\t\t\t<a class="navbar-brand p-0" href="/">
\t\t\t\t<img src="https://rsil.tw/images/logo.png" alt="紅盾國際" height="42">
\t\t\t</a>
\t\t\t<button class="navbar-toggler rounded-0" type="button" data-toggle="collapse" data-target="#navigation">
\t\t\t\t<span class="navbar-toggler-icon"></span>
\t\t\t</button>
\t\t\t<div class="collapse navbar-collapse" id="navigation">
\t\t\t\t<ul class="navbar-nav ml-auto">
\t\t\t\t\t<li class="nav-item"><a class="nav-link" href="/#about">關於我們</a></li>
\t\t\t\t\t<li class="nav-item"><a class="nav-link" href="/#calculator">收益試算</a></li>
\t\t\t\t\t<li class="nav-item"><a class="nav-link" href="/#pricing">合作方案</a></li>
\t\t\t\t\t<li class="nav-item"><a class="nav-link" href="/blog/">最新消息</a></li>
\t\t\t\t\t<li class="nav-item"><a class="nav-link" href="/#contact">聯繫紅盾</a></li>
\t\t\t\t</ul>
\t\t\t</div>
\t\t</nav>
\t</div>
</section>

<section class="section">
  <div class="container">
    <div class="row justify-content-center">
      <div class="col-lg-9">
        <div class="mb-3">
          <span class="news-region-badge">{region} ｜ 每日產業精選</span>
          <h1 style="font-size:clamp(24px,3.2vw,34px);line-height:1.4;margin-top:10px;color:#fff;">{title}</h1>
          <p style="font-size:14px;opacity:.7;margin-top:8px;">發布日期：{date_str} ｜ 新聞來源：{source}</p>
        </div>
        <img class="img-fluid rounded mb-4" src="{image}" alt="{title}" style="width:100%;max-height:380px;object-fit:cover;">
        <div class="post-content" style="font-size:16px;line-height:1.9;color:rgba(255,255,255,.88);">
          {body_html}
        </div>
        <div class="mt-4 p-4 rounded" style="background:#292f36;border:1px solid rgba(87,203,204,.3);">
          <h3 style="font-size:18px;color:#57cbcc;margin-bottom:10px;">想了解自家屋頂適合哪種太陽能方案？</h3>
          <p style="font-size:14px;opacity:.85;margin-bottom:16px;">立即使用 30 秒屋頂太陽能收益試算器（依經濟部 115 年度 GL001913 費率），或預約紅盾免費現場勘查。</p>
          <a class="btn btn-main mr-2 mb-2" href="/#calculator">30 秒收益試算 →</a>
          <a class="btn btn-transparent mr-2 mb-2" href="/#contact">免費預約勘查</a>
          <a class="btn btn-transparent mb-2" href="{orig_link}" target="_blank" rel="noopener noreferrer">查看原始新聞來源</a>
        </div>
      </div>
    </div>
  </div>
</section>

  </div>
<footer id="footer" class="section-bg">
\t<div class="container">
\t\t<div class="row">
\t\t\t<div class="col-xl-12">
\t\t\t\t<div class="social-icon">
\t\t\t\t\t<ul class="list-inline social-official-list">
						<li class="list-inline-item"><a class="social-fb" href="https://www.facebook.com/rsil.tw" target="_blank" rel="noopener noreferrer" aria-label="Facebook"><svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor" aria-hidden="true"><path d="M22.675 0H1.325C.593 0 0 .593 0 1.325v21.351C0 23.407.593 24 1.325 24H12.82v-9.294H9.692v-3.622h3.128V8.413c0-3.1 1.893-4.788 4.659-4.788 1.325 0 2.463.099 2.795.143v3.24l-1.918.001c-1.504 0-1.795.715-1.795 1.763v2.313h3.587l-.467 3.622h-3.12V24h6.116c.73 0 1.323-.593 1.323-1.325V1.325C24 .593 23.407 0 22.675 0z"/></svg></a></li>
						<li class="list-inline-item"><a class="social-tg" href="https://t.me/rsiltw_bot" target="_blank" rel="noopener noreferrer" aria-label="Telegram"><svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor" aria-hidden="true"><path d="M12 0C5.373 0 0 5.373 0 12s5.373 12 12 12 12-5.373 12-12S18.627 0 12 0zm5.562 8.161-1.97 9.281c-.145.658-.537.818-1.084.508l-3-2.211-1.447 1.394c-.16.16-.295.295-.605.295l.213-3.053 5.56-5.023c.242-.213-.054-.333-.373-.121l-6.871 4.326-2.962-.924c-.643-.204-.657-.643.136-.953l11.57-4.461c.537-.194 1.006.131.833.942z"/></svg></a></li>
						<li class="list-inline-item"><a class="social-line" href="https://line.me/ti/p/@365irmkh" target="_blank" rel="noopener noreferrer" aria-label="LINE"><svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor" aria-hidden="true"><path d="M19.365 9.863c.349 0 .63.285.63.631 0 .345-.281.63-.63.63H17.61v1.125h1.755c.349 0 .63.283.63.63 0 .344-.281.629-.63.629h-2.386c-.345 0-.627-.285-.627-.629V8.108c0-.345.282-.63.627-.63h2.386c.349 0 .63.285.63.63 0 .349-.281.63-.63.63H17.61v1.125h1.755zm-3.855 3.016c0 .27-.174.51-.432.596-.064.021-.133.031-.199.031-.211 0-.391-.09-.51-.25l-2.443-3.317v2.94c0 .344-.279.629-.631.629-.346 0-.626-.285-.626-.629V8.108c0-.27.173-.51.43-.595.06-.023.136-.033.194-.033.195 0 .375.104.495.254l2.462 3.33V8.108c0-.345.282-.63.63-.63.345 0 .63.285.63.63v4.771zm-5.741 0c0 .344-.282.629-.631.629-.345 0-.627-.285-.627-.629V8.108c0-.345.282-.63.627-.63.349 0 .631.285.631.63v4.771zm-2.466.629H4.917c-.345 0-.63-.285-.63-.629V8.108c0-.345.285-.63.63-.63.348 0 .63.285.63.63v4.141h1.756c.348 0 .629.283.629.63 0 .344-.282.629-.629.629M24 10.314C24 4.943 18.615.572 12 .572S0 4.943 0 10.314c0 4.811 4.27 8.842 10.035 9.608.391.082.923.258 1.058.59.12.301.079.766.038 1.08l-.164 1.02c-.045.301-.24 1.186 1.049.645 1.291-.539 6.916-4.078 9.436-6.975C23.176 14.393 24 12.458 24 10.314"/></svg></a></li>
					</ul>
\t\t\t\t</div>
\t\t\t\t<div class="copyright text-center">
\t\t\t\t\t<a href="https://rsil.tw/"><img src="https://rsil.tw/images/logo.png" alt="紅盾國際" height="42" /></a>
\t\t\t\t\t<br>
\t\t\t\t\t<p>Copyright © 2020 Designed by <a href="https://themefisher.com">Themefisher</a> &amp; Developed by <a href="https://gethugothemes.com">Gethugothemes</a></p>
\t\t\t\t</div>
\t\t\t</div>
\t\t</div>
\t</div>
</footer>
<script src="https://rsil.tw/plugins/jquery/jquery.min.js"></script>
<script src="https://rsil.tw/plugins/bootstrap/bootstrap.min.js"></script>
<script>
window.RSIL_AI_CONFIG = {{ workerUrl: "https://rsil-ai.ipostock.workers.dev" }};
</script>
<script src="https://rsil.tw/js/rsil-ai-concierge.js?v=20261229e" defer></script>
</body>
</html>
"""


def update_sitemap(page_url: str, date_str: str) -> None:
    if not SITEMAP_FILE.exists():
        return
    xml = SITEMAP_FILE.read_text(encoding="utf-8")
    if page_url in xml:
        return
    entry = f"""  <url>
    <loc>{page_url}</loc>
    <lastmod>{date_str}T00:00:00+08:00</lastmod>
  </url>
</urlset>"""
    SITEMAP_FILE.write_text(xml.replace("</urlset>", entry), encoding="utf-8")


def push_telegram(item: dict, page_url: str, summary: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("Telegram push skipped (TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set).")
        return
    msg = (
        f"☀️ 紅盾今日太陽能精選｜{item.get('region', '台灣')}\n\n"
        f"{item['title']}\n\n"
        f"{summary}\n\n"
        f"👉 完整觀點：{page_url}"
    )
    payload = json.dumps({"chat_id": chat_id, "text": msg}).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        print("Telegram push status:", resp.status)


def main() -> None:
    if not NEWS_FILE.exists():
        print("solar-news.json not found.")
        return

    news_data = json.loads(NEWS_FILE.read_text(encoding="utf-8"))
    items = news_data.get("items") or []
    published = json.loads(PUBLISHED_FILE.read_text(encoding="utf-8")) if PUBLISHED_FILE.exists() else []
    seen_links = {p.get("orig_link") for p in published}
    seen_titles = {p.get("title") for p in published}

    now_tw = datetime.now(TW_TZ)
    date_str = now_tw.strftime("%Y-%m-%d")
    slug = f"daily-{date_str}"
    if any(p.get("slug") == slug for p in published):
        print(f"Daily post {slug} already published today.")
        return

    chosen = next(
        (x for x in items if x.get("link") not in seen_links and x.get("title") not in seen_titles),
        items[0] if items else None,
    )
    if not chosen:
        print("No news item available.")
        return

    chosen = dict(chosen)
    real_url = resolve_google_news_url(chosen["link"])
    chosen["image"] = fetch_article_image(real_url, slug) or pick_daily_image(date_str, published)

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    paragraphs = generate_commentary(chosen, api_key)

    post_dir = ROOT / "blog" / slug
    post_dir.mkdir(parents=True, exist_ok=True)
    (post_dir / "index.html").write_text(render_article_html(slug, chosen, paragraphs, date_str), encoding="utf-8")

    page_url = f"https://rsil.tw/blog/{slug}/"
    published.insert(0, {
        "slug": slug,
        "date": date_str,
        "region": chosen.get("region", "台灣"),
        "title": chosen["title"],
        "source": chosen.get("source", ""),
        "image": chosen["image"],
        "url": page_url,
        "orig_link": chosen["link"],
        "summary": paragraphs[0][:120],
    })
    PUBLISHED_FILE.write_text(json.dumps(published[:60], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    update_sitemap(page_url, date_str)
    push_telegram(chosen, page_url, paragraphs[0][:140])
    print(f"Published daily post: {page_url}")


if __name__ == "__main__":
    main()
