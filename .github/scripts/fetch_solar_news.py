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
    "https://rsil.tw/images/blog/blog-post-1.jpg",
    "https://rsil.tw/images/blog/blog-post-2.jpg",
    "https://rsil.tw/images/blog/blog-post-3.jpg",
]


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
    for idx, item in enumerate(selected[:100]):
        item["image"] = FALLBACK_IMAGES[idx % len(FALLBACK_IMAGES)]
    return selected[:100]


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
            <img class="img-fluid" src="{image}" alt="{title}" loading="lazy">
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
\t\t\t\t\t<ul class="list-inline">
\t\t\t\t\t\t<li class="list-inline-item"><a href="https://www.facebook.com/rsil.tw"><i class="ti-facebook"></i></a></li>
\t\t\t\t\t\t<li class="list-inline-item"><a href="https://t.me/rsiltw_bot"><i class="ti-bolt"></i></a></li>
\t\t\t\t\t\t<li class="list-inline-item"><a href="https://line.me/ti/p/@365irmkh"><i class="ti-link"></i></a></li>
\t\t\t\t\t</ul>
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
