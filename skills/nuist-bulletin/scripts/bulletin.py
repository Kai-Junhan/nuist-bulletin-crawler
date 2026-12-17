"""Read public NUIST bulletin pages and emit UTF-8 JSON."""
import argparse
import io
import json
import sys
import time
from datetime import date, datetime, timezone, timedelta
from urllib.parse import urljoin, urlsplit, parse_qs

import requests
from bs4 import BeautifulSoup

HOME = "https://bulletin.nuist.edu.cn/"


def local(url):
    return url.startswith(HOME) and "\\" not in url


def fetch(url, pdf=False):
    if not local(url):
        raise ValueError("仅支持学校公告站 HTTPS 地址")
    with requests.get(url, timeout=(6, 18), stream=True, allow_redirects=False) as r:
        r.raise_for_status()
        if r.status_code != 200:
            raise ValueError(f"页面不可直接读取 HTTP {r.status_code}")
        data = bytearray()
        for block in r.iter_content(65536):
            data.extend(block)
            if len(data) > 12_000_000:
                raise ValueError("文件超过 12 MB")
    if pdf:
        return bytes(data)
    return BeautifulSoup(data.decode("utf-8-sig"), "html.parser")


def field(row, selector):
    node = row.select_one(selector)
    return node.get_text(strip=True) if node else ""


def listing(soup, url):
    rows = []
    for a in soup.select("li .btt a[href]"):
        row = a.find_parent("li")
        link = urljoin(url, a["href"])
        if urlsplit(link).scheme not in ("http", "https"):
            continue
        rows.append(dict(title=a.get("title") or a.get_text(strip=True),
                         date=field(row, ".arti_bs"), org=field(row, ".arti_bm"),
                         category=field(row, ".wjj").strip("[]"), url=link))
    if not rows:
        raise ValueError("未识别到公告列表，请检查网页结构或网络")
    nxt = next((urljoin(url, a["href"]) for a in soup.select("a[href]")
                if a.get_text(strip=True) in ("下页", "下一页")), None)
    return rows, nxt


def matches(row, args):
    text = " ".join(row[k] for k in ("title", "org", "category")).casefold()
    if args.start or args.end:
        published = date.fromisoformat(row["date"])
        if (args.start and published < args.start) or (args.end and published > args.end):
            return False
    return (args.org in row["org"] and args.category in row["category"]
            and (not args.any or any(k.casefold() in text for k in args.any))
            and all(k.casefold() in text for k in args.must)
            and not any(k.casefold() in text for k in args.exclude))


def search(args):
    url = args.page
    seen, visited, results = set(), set(), []
    while url and len(visited) < args.pages:
        if url in visited:
            raise ValueError("分页地址循环")
        if visited:
            time.sleep(1)
        visited.add(url)
        rows, url = listing(fetch(url), url)
        for row in rows:
            key = parse_qs(urlsplit(row["url"]).query).get("wbnewsid", [row["url"]])[0]
            if key not in seen and matches(row, args):
                results.append(row)
            seen.add(key)
    results.sort(key=lambda x: x["date"], reverse=True)
    return dict(pages=len(visited), scanned=len(seen), matched=len(results),
                next_page=url, items=results)


def pdf_text(url):
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(fetch(url, pdf=True)))
    if len(reader.pages) > 60:
        raise ValueError("PDF 超过 60 页，请打开原件")
    return "\n".join(page.extract_text() or "" for page in reader.pages).strip()


def detail(url):
    soup = fetch(url)
    body = soup.select_one("#vsb_content, .wp_articlecontent")
    if body is None:
        raise ValueError("未找到正文区域，可能需要校内访问")
    links, notes, parts = [], [], []
    for tag in body.select("script,style"):
        tag.decompose()
    for br in body.select("br"):
        br.replace_with("\n")
    for block in body.select("p,tr,div,li"):
        block.insert_after("\n")
    for cell in body.select("td,th"):
        cell.insert_after(" ")
    text = body.get_text()
    parts.extend(line.strip() for line in text.splitlines() if line.strip())
    for node in soup.select("#vsb_content a[href], .wp_articlecontent a[href], "
                            ".article iframe[src], .article .attach a[href], "
                            "#vsb_content img[src], .wp_articlecontent img[src]"):
        target = urljoin(url, node.get("src") or node.get("href"))
        parsed = urlsplit(target)
        if parsed.path.endswith("/viewer.html"):
            target = urljoin(target, parse_qs(parsed.query).get("file", [target])[0])
        if urlsplit(target).scheme not in ("http", "https"):
            continue
        links.append(dict(kind=node.name, label=node.get_text(strip=True), url=target))
        if node.name == "iframe" and local(target) and urlsplit(target).path.lower().endswith(".pdf"):
            try:
                content = pdf_text(target)
                if not content:
                    raise ValueError("PDF 无可提取文字")
                parts.append(content)
            except Exception as exc:
                notes.append(f"PDF 未读：{exc}")
        elif node.name in ("iframe", "img"):
            notes.append("嵌入页面或图片需打开核实")
    return dict(title=field(soup, "h1"), url=url,
                date=field(soup, ".arti_update").split("：")[-1],
                org=field(soup, ".arti_publisher").split("：")[-1],
                text="\n".join(parts), links=links, warnings=notes,
                status="partial" if notes and parts else "read" if parts else "unread")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    s = sub.add_parser("search")
    for flag in ("any", "must", "exclude"):
        s.add_argument("--" + flag, action="append", default=[])
    s.add_argument("--org", default="")
    s.add_argument("--category", default="")
    s.add_argument("--start", type=date.fromisoformat)
    s.add_argument("--end", type=date.fromisoformat)
    s.add_argument("--pages", type=int, default=1)
    s.add_argument("--page", default=HOME)
    sub.add_parser("detail").add_argument("url")
    args = p.parse_args()
    try:
        if args.action == "search":
            if not 1 <= args.pages <= 20 or (args.start and args.end and args.start > args.end):
                raise ValueError("每批 1–20 页，起始日期不能晚于结束日期")
            result = search(args)
        else:
            result = detail(args.url)
        result["china_time"] = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="minutes")
        print(json.dumps(result, ensure_ascii=False))
    except (ValueError, requests.RequestException) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
