#!/usr/bin/env python3
"""Fetch latest 100 Traditional Chinese solar news (Taiwan, USA, Canada) and update data/solar-news.json & blog/index.html."""

from __future__ import annotations

import email.utils
import html
import json
import pathlib
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parents[2]
TW_TZ = timezone(timedelta(hours=8))

FEEDS = [
    ("台灣", "https://news.google.com/rss/search?q=" + urllib.parse.quote("台灣 太陽能 OR 綠能 OR 光電") + "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant", 40),
    ("美國", "https://news.google.com/rss/search?q=" + urllib.parse.quote("美國 太陽能 OR 美國 綠能") + "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant", 30),
    ("加拿大", "https://news.google.com/rss/search?q=" + urllib.parse.quote("加拿大 太陽能 OR 加拿大 綠能 OR 再生能源") + "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant", 30),
    ("台灣", "https://news.google.com/rss/search?q=" + urllib.parse.quote("太陽能 發電 儲能") + "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant", 40),
]

FALLBACK_IMAGES = [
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
]
CACHE_FILE = ROOT / "data" / "news-image-cache.json"


def load_image_cache() -> dict[str, str]:
    if not CACHE_FILE.exists():
        return {}
    try:
        data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_image_cache(cache: dict[str, str], active_links: set[str]) -> None:
    trimmed = {k: v for k, v in cache.items() if k in active_links or len(cache) <= 250}
    if len(trimmed) > 300:
        keys = list(trimmed.keys())[-300:]
        trimmed = {k: trimmed[k] for k in keys}
    CACHE_FILE.write_text(json.dumps(trimmed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fetch_og_image_for_news(link: str) -> tuple[str | None, bool]:
    """Return (og_image_url, hit_rate_limit)."""
    target_url = link
    if "news.google.com/rss/articles/" in link:
        try:
            req = urllib.request.Request(link, headers={"User-Agent": "Mozilla/5.0"})
            page = urllib.request.urlopen(req, timeout=8).read().decode("utf-8", errors="ignore")
            m_sig = re.search(r'data-n-a-sg="([^"]+)"', page)
            m_ts = re.search(r'data-n-a-ts="([^"]+)"', page)
            m_id = re.search(r"/articles/([^?]+)", link)
            if not (m_sig and m_ts and m_id):
                return None, False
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
            if not m_url:
                return None, False
            target_url = m_url.group(1).replace("\\u003d", "=").replace("\\u0026", "&")
        except Exception as exc:
            return None, "429" in str(exc)

    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        }
        req = urllib.request.Request(target_url, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as resp:
            art_html = resp.read(180000).decode("utf-8", errors="ignore")
        og = (
            re.search(r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]+content=["\']([^"\']+)["\']', art_html, re.I)
            or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\']', art_html, re.I)
        )
        if not og:
            return None, False
        img_url = urllib.parse.urljoin(target_url, html.unescape(og.group(1).strip()))
        if img_url.startswith("https://") and not any(bad in img_url.lower() for bad in ("favicon", "sprite", "1x1")):
            return img_url, False
    except Exception:
        pass
    return None, False


def has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def fetch_rss(region: str, url: str) -> list[dict]:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        xml_bytes = resp.read()
    root = ET.fromstring(xml_bytes)
    items = []
    for node in root.findall("./channel/item"):
        raw_title = (node.findtext("title") or "").strip()
        link = (node.findtext("link") or "").strip()
        pub_raw = (node.findtext("pubDate") or "").strip()
        source_el = node.find("source")
        source = (source_el.text or "").strip() if source_el is not None and source_el.text else ""

        if " - " in raw_title:
            title, trailing_source = raw_title.rsplit(" - ", 1)
            if not source:
                source = trailing_source.strip()
        else:
            title = raw_title

        title = title.strip()
        if not title or not link or not has_cjk(title):
            continue

        try:
            dt = email.utils.parsedate_to_datetime(pub_raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            dt_tw = dt.astimezone(TW_TZ)
        except Exception:
            dt_tw = datetime.now(TW_TZ)

        items.append({
            "region": region,
            "title": title,
            "source": source,
            "link": link,
            "date": dt_tw.strftime("%Y-%m-%d"),
            "timestamp": int(dt_tw.timestamp()),
        })
    return items


def collect_100_news() -> list[dict]:
    seen_titles: set[str] = set()
    selected: list[dict] = []
    overflow: list[dict] = []

    for region, url, quota in FEEDS:
        try:
            fetched = fetch_rss(region, url)
        except Exception as exc:
            print(f"Warning: failed to fetch {region}: {exc}")
            continue
        time.sleep(1.5)
        fetched.sort(key=lambda x: x["timestamp"], reverse=True)
        count = 0
        for item in fetched:
            key = item["title"].lower()
            if key in seen_titles:
                continue
            seen_titles.add(key)
            if count < quota and len(selected) < 100:
                selected.append(item)
                count += 1
            else:
                overflow.append(item)

    if len(selected) < 100 and overflow:
        overflow.sort(key=lambda x: x["timestamp"], reverse=True)
        selected.extend(overflow[: 100 - len(selected)])

    selected.sort(key=lambda x: x["timestamp"], reverse=True)
    top_100 = selected[:100]
    cache = load_image_cache()
    fetched_new = 0
    for idx, item in enumerate(top_100):
        link = item["link"]
        if link not in cache and fetched_new < 12:
            og_img, rate_limited = fetch_og_image_for_news(link)
            if rate_limited:
                print("Google News rate-limited during og:image fetch; using fallback for remaining.")
                fetched_new = 12
            else:
                cache[link] = og_img or ""
                fetched_new += 1
                time.sleep(1.2)
        item["image"] = cache.get(link) or FALLBACK_IMAGES[idx % len(FALLBACK_IMAGES)]

    save_image_cache(cache, {x["link"] for x in top_100})
    return top_100


def render_blog_html(items: list[dict], updated_str: str) -> str:
    tw_count = sum(1 for x in items if x["region"] == "台灣")
    us_count = sum(1 for x in items if x["region"] == "美國")
    ca_count = sum(1 for x in items if x["region"] == "加拿大")

    cards_html = []
    published_file = ROOT / "data" / "published-posts.json"
    published = json.loads(published_file.read_text(encoding="utf-8")) if published_file.exists() else []
    for p in published[:6]:
        p_region = html.escape(p.get("region", "台灣"))
        p_title = html.escape(p.get("title", ""))
        p_date = html.escape(p.get("date", ""))
        p_url = html.escape(p.get("url", ""))
        p_img = html.escape(p.get("image", "https://rsil.tw/images/blog/blog-post-1.jpg"))
        cards_html.append(f"""      <article class="col-lg-4 col-md-6 col-12 clearfix mb-4 news-card" data-region="{p_region}">
        <div class="post-block" style="border:1px solid rgba(87,203,204,.4);">
          <div class="media-wrapper">
            <img class="img-fluid" src="{p_img}" alt="{p_title}" loading="lazy">
          </div>
          <div class="content">
            <span class="news-region-badge">{p_region} ｜ 紅盾每日專欄</span>
            <h3><a href="{p_url}">{p_title}</a></h3>
            <p>紅盾產業觀察 ｜ {p_date}</p>
            <a class="btn btn-main" href="{p_url}" style="align-self:flex-start;margin-top:14px;">閱讀紅盾專欄</a>
          </div>
        </div>
      </article>""")

    for item in items:
        region = html.escape(item["region"])
        title = html.escape(item["title"])
        source = html.escape(item["source"])
        date = html.escape(item["date"])
        link = html.escape(item["link"])
        image = html.escape(item["image"])
        meta = f"資料來源：{source} ｜ {date}" if source else date
        cards_html.append(f"""      <article class="col-lg-4 col-md-6 col-12 clearfix mb-4 news-card" data-region="{region}">
        <div class="post-block">
          <div class="media-wrapper">
            <img class="img-fluid" src="{image}" alt="{title}" loading="lazy" onerror="this.onerror=null;this.src='https://rsil.tw/images/blog/1.jpg';">
          </div>
          <div class="content">
            <span class="news-region-badge">{region}</span>
            <h3><a href="{link}" target="_blank" rel="noopener noreferrer">{title}</a></h3>
            <p>{meta}</p>
            <a class="btn btn-transparent" href="{link}" target="_blank" rel="noopener noreferrer">閱讀更多</a>
          </div>
        </div>
      </article>""")

    cards_joined = "\n".join(cards_html)
    return f"""<!DOCTYPE html>
<html lang="zh-tw">
<head>
\t<meta charset="utf-8">
\t<title>最新太陽能消息 | 紅盾國際</title>
\t<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1">
\t<meta name="description" content="台灣、美國、加拿大最新太陽能與綠能新聞">
\t<meta name="author" content="紅盾國際">
\t<link rel="stylesheet" href="https://rsil.tw/plugins/bootstrap/bootstrap.min.css">
\t<link rel="stylesheet" href="https://rsil.tw/plugins/themify-icons/themify-icons.css">
\t<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700&family=Space+Grotesk:wght@400;500;600;700&display=swap">
\t<link rel="stylesheet" href="https://rsil.tw/css/style.min.css" media="screen">
\t<link rel="stylesheet" href="https://rsil.tw/css/custom.min.css?v=20261228d" media="screen">
\t<link rel="shortcut icon" href="https://rsil.tw/images/favicon.png?v=20261229" type="image/x-icon">
\t<link rel="icon" href="https://rsil.tw/images/favicon.png?v=20261229" type="image/x-icon">
\t<script async src="https://www.googletagmanager.com/gtag/js?id=G-LRXBMYQ69X"></script>
\t<script>
\t  window.dataLayer = window.dataLayer || [];
\t  function gtag(){{dataLayer.push(arguments);}}
\t  gtag('js', new Date());
\t  gtag('config', 'G-LRXBMYQ69X');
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
\t\t\t\t\t<li class="nav-item"><a class="nav-link" href="/#portfolio">紅盾實績</a></li>
\t\t\t\t\t<li class="nav-item"><a class="nav-link" href="/#pricing">合作方案</a></li>
\t\t\t\t\t<li class="nav-item"><a class="nav-link" href="/#blog">最新消息</a></li>
\t\t\t\t\t<li class="nav-item"><a class="nav-link" href="/#contact">聯繫紅盾</a></li>
\t\t\t\t</ul>
\t\t\t</div>
\t\t</nav>
\t</div>
</section>

<section id="blog" class="section">
  <div class="container">
    <div class="row">
      <div class="col-12">
        <div class="title text-center">
          <h2>最新太陽能消息 <span class="color">({len(items)})</span></h2>
          <div class="border-meghna"></div>
          <p class="mt-3" style="opacity:.75;font-size:14px;">台灣、美國、加拿大太陽能產業動態（每日台灣時間 00:00 自動更新 ｜ 最後更新：{html.escape(updated_str)}）</p>
        </div>
        <div class="news-filter-bar">
          <button class="news-filter-btn active" data-filter="all">全部 ({len(items)})</button>
          <button class="news-filter-btn" data-filter="台灣">台灣 ({tw_count})</button>
          <button class="news-filter-btn" data-filter="美國">美國 ({us_count})</button>
          <button class="news-filter-btn" data-filter="加拿大">加拿大 ({ca_count})</button>
        </div>
      </div>
{cards_joined}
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
\t\t\t\t\t<a href="https://rsil.tw/">
\t\t\t\t\t\t<img src="https://rsil.tw/images/logo.png" alt="紅盾國際" height="42" />
\t\t\t\t\t</a>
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
(function () {{
  var buttons = document.querySelectorAll('.news-filter-btn');
  var cards = document.querySelectorAll('.news-card');
  buttons.forEach(function (btn) {{
    btn.addEventListener('click', function () {{
      var region = btn.getAttribute('data-filter');
      buttons.forEach(function (b) {{ b.classList.remove('active'); }});
      btn.classList.add('active');
      cards.forEach(function (card) {{
        card.style.display = (region === 'all' || card.getAttribute('data-region') === region) ? '' : 'none';
      }});
    }});
  }});
}})();
</script>
</body>
</html>
"""


def main() -> None:
    items = collect_100_news()
    updated_str = datetime.now(TW_TZ).strftime("%Y-%m-%d %H:%M (UTC+8)")

    data_dir = ROOT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "solar-news.json").write_text(
        json.dumps({"updated_at": updated_str, "count": len(items), "items": items}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    blog_html = render_blog_html(items, updated_str)
    (ROOT / "blog" / "index.html").write_text(blog_html, encoding="utf-8")
    print(f"Generated {len(items)} Chinese news items at {updated_str}")


if __name__ == "__main__":
    main()
