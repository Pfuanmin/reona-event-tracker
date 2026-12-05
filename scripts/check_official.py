
import json
import re
import html
import requests
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse, urldefrag

from playwright.sync_api import sync_playwright


# =====================================
# 官方網站來源
# =====================================

SOURCES = [
    {
        "name": "ReoNa 官方網站",
        "pages": [
            "https://www.reona-reona.com/",
        ],
        "domain": "www.reona-reona.com",
    },
    {
        "name": "Sony Music",
        "pages": [
            "https://www.sonymusic.co.jp/artist/ReoNa/",
            "https://www.sonymusic.co.jp/artist/ReoNa/info/",
            "https://www.sonymusic.co.jp/artist/ReoNa/live/",
        ],
        "domain": "www.sonymusic.co.jp",
    },
]


# =====================================
# X 追蹤來源
# =====================================

X_USERNAME = "ReoNaStaff"

X_RSS_URLS = [
    "https://teapawt.org/ReoNaStaff/rss",
    "https://xitter.cf/ReoNaStaff/rss",
    "https://nitter.cf/ReoNaStaff/rss",
]


# 只接受單篇 INFO 公告
SONY_ARTICLE_PATTERN = re.compile(
    r"^/artist/ReoNa/info/\d+/?$"
)

DATE_PATTERN = re.compile(
    r"20\d{2}[./年-]\d{1,2}[./月-]\d{1,2}日?"
)


# =====================================
# 清理網址
# =====================================

def clean_url(value):

    if not value:
        return ""

    value = html.unescape(str(value)).strip()

    match = re.fullmatch(
        r"\[.*?\]\((https?://.*?)\)",
        value
    )

    if match:
        value = match.group(1)

    return value.strip()


# =====================================
# 搜尋官方公告
# =====================================

def collect_announcements(browser):

    all_results = []
    errors = []

    for source in SOURCES:

        source_results = []

        for page_url in source["pages"]:

            page = None

            try:
                page = browser.new_page()

                print(f"\n正在開啟：{page_url}")

                page.goto(
                    page_url,
                    wait_until="domcontentloaded",
                    timeout=60000
                )

                page.wait_for_timeout(5000)

                print(
                    f"檢查頁面及 iframe：{len(page.frames)} 個"
                )

                for frame in page.frames:

                    try:
                        links = frame.locator(
                            "a[href]"
                        ).evaluate_all(
                            """els => els.map(a => ({
                                title: (
                                    a.innerText ||
                                    a.getAttribute("aria-label") ||
                                    a.querySelector("img")?.alt ||
                                    ""
                                ).trim(),

                                href: a.getAttribute("href"),

                                context: (
                                    a.parentElement?.innerText ||
                                    a.innerText ||
                                    ""
                                ).trim()
                            }))"""
                        )

                        print(f"Frame：{frame.url}")
                        print(f"找到連結：{len(links)} 筆")

                        for link in links:

                            raw_href = clean_url(link["href"])

                            if not raw_href:
                                continue

                            url = urljoin(
                                frame.url or page_url,
                                raw_href
                            )

                            url, _ = urldefrag(url)

                            parsed = urlparse(url)

                            if parsed.netloc != source["domain"]:
                                continue

                            if source["name"] == "Sony Music":
                                is_article = bool(
                                    SONY_ARTICLE_PATTERN.fullmatch(
                                        parsed.path
                                    )
                                )
                            else:
                                is_article = False

                            if not is_article:
                                continue

                            date_match = DATE_PATTERN.search(
                                link["context"]
                            )

                            source_results.append({
                                "title": (
                                    link["title"]
                                    or "未命名公告"
                                ),
                                "url": url,
                                "source": source["name"],
                                "publicationDate": (
                                    date_match.group(0)
                                    if date_match
                                    else None
                                ),
                            })

                    except Exception as error:

                        message = (
                            f"Frame 讀取問題：{page_url}: {error}"
                        )

                        errors.append(message)
                        print(message)

            except Exception as error:

                message = f"{page_url}: {error}"

                errors.append(message)
                print(message)

            finally:
                if page is not None:
                    page.close()

        print(
            f'{source["name"]}: '
            f'找到 {len(source_results)} 筆公告候選'
        )

        all_results.extend(source_results)

    # 依網址去重
    unique = {
        item["url"]: item
        for item in all_results
    }

    results = list(unique.values())

    print(
        f"\n去除重複後：{len(results)} 筆官方公告"
    )

    return results, errors


# =====================================
# 擷取公告正文及超連結
# =====================================

def fetch_article_content(browser, announcements, errors):

    print("\n===== 開始讀取公告正文 =====")

    for index, item in enumerate(announcements, start=1):

        page = None

        print(
            f'\n[{index}/{len(announcements)}] '
            f'正在讀取：{item["url"]}'
        )

        try:
            page = browser.new_page()

            page.goto(
                item["url"],
                wait_until="domcontentloaded",
                timeout=60000
            )

            content = page.locator(
                ".p-infoContent"
            ).first

            content.wait_for(
                state="visible",
                timeout=30000
            )

            page.wait_for_timeout(2000)

            heading = page.locator(
                "h1.p-infoHeader__title"
            ).first

            if heading.count() > 0:
                item["articleTitle"] = (
                    heading.inner_text().strip()
                )
            else:
                item["articleTitle"] = item["title"]

            meta = page.locator(
                ".p-infoHeader__meta"
            ).first

            if meta.count() > 0:
                item["articleMeta"] = (
                    meta.inner_text().strip()
                )

                date_match = DATE_PATTERN.search(
                    item["articleMeta"]
                )

                if date_match:
                    item["publicationDate"] = (
                        date_match.group(0)
                    )

            article_text = content.inner_text().strip()

            if not article_text:
                raise Exception("公告正文內容為空")

            item["content"] = article_text

            raw_links = content.locator(
                "a[href]"
            ).evaluate_all(
                """els => els.map(a => ({
                    text: (
                        a.innerText ||
                        a.getAttribute("aria-label") ||
                        a.querySelector("img")?.alt ||
                        ""
                    ).trim(),
                    href: a.getAttribute("href")
                }))"""
            )

            article_links = []
            seen_urls = set()

            for link in raw_links:

                raw_href = clean_url(link["href"])

                if not raw_href:
                    continue

                link_url = urljoin(
                    item["url"],
                    raw_href
                )

                link_url, _ = urldefrag(link_url)

                parsed_link = urlparse(link_url)

                if parsed_link.scheme not in ("http", "https"):
                    continue

                if link_url in seen_urls:
                    continue

                seen_urls.add(link_url)

                article_links.append({
                    "text": link["text"],
                    "url": link_url,
                })

            item["links"] = article_links

            item["contentStatus"] = "success"

            item["contentFetchedAt"] = (
                datetime.now(timezone.utc).isoformat()
            )

            item.pop("contentError", None)

            print(
                f"正文擷取成功：{len(article_text)} 個字元"
            )

            print(
                f'正式標題：{item["articleTitle"]}'
            )

            print(
                f"超連結數量：{len(article_links)}"
            )

            print(
                f"正文預覽：{article_text[:250]}"
            )

        except Exception as error:

            item["content"] = ""
            item["links"] = []
            item["contentStatus"] = "failed"
            item["contentError"] = str(error)

            message = (
                f'公告正文讀取失敗：{item["url"]} '
                f'錯誤：{error}'
            )

            errors.append(message)
            print(message)

        finally:
            if page is not None:
                page.close()


# =====================================
# X 日期轉換
# =====================================

def parse_x_date(value):

    if not value:
        return None

    value = str(value).strip()

    try:
        parsed = parsedate_to_datetime(value)

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

        return parsed.date().isoformat()

    except Exception:
        pass

    try:
        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        return parsed.date().isoformat()

    except Exception:
        pass

    date_match = DATE_PATTERN.search(value)

    if date_match:
        raw = date_match.group(0)

        match = re.search(
            r"(20\d{2})[./年-](\d{1,2})[./月-](\d{1,2})",
            raw
        )

        if match:
            year, month, day = match.groups()

            return (
                f"{int(year):04d}-"
                f"{int(month):02d}-"
                f"{int(day):02d}"
            )

    return None


# =====================================
# X RSS XML 工具
# =====================================

def xml_child_text(element, names):

    for child in list(element):

        name = child.tag.split("}")[-1].lower()

        if name in names:
            return "".join(child.itertext()).strip()

    return ""


def xml_child_link(element):

    for child in list(element):

        name = child.tag.split("}")[-1].lower()

        if name == "link":

            href = child.attrib.get("href")

            if href:
                return href.strip()

            return "".join(child.itertext()).strip()

    return ""


# =====================================
# 擷取 ReoNaStaff X 貼文
# =====================================

def collect_x_posts(errors):

    print("\n===== 開始讀取 ReoNaStaff X =====")

    headers = {
        "User-Agent": (
            "Mozilla/5.0 "
            "(compatible; ReoNaEventTracker/1.0)"
        ),
        "Accept": (
            "application/rss+xml, "
            "application/xml, "
            "text/xml, */*"
        ),
    }

    response = None
    used_url = None

    for feed_url in X_RSS_URLS:

        try:
            print(f"嘗試 X RSS：{feed_url}")

            response = requests.get(
                feed_url,
                headers=headers,
                timeout=30
            )

            response.raise_for_status()

            root = ET.fromstring(response.content)

            used_url = feed_url

            print(f"X RSS 讀取成功：{feed_url}")

            break

        except Exception as error:

            print(
                f"此 X RSS 來源無法讀取：{error}"
            )

            response = None

    if response is None:

        message = (
            "ReoNaStaff X RSS 讀取失敗；"
            "不影響 Sony Music 官方公告擷取。"
        )

        errors.append(message)
        print(message)

        return []

    try:
        root = ET.fromstring(response.content)

        entries = []

        for element in root.iter():

            tag = element.tag.split("}")[-1].lower()

            if tag in ("item", "entry"):
                entries.append(element)

        results = []

        for entry in entries:

            title = xml_child_text(
                entry,
                {"title"}
            )

            description = xml_child_text(
                entry,
                {
                    "description",
                    "encoded",
                    "content",
                    "summary",
                }
            )

            link = xml_child_link(entry)

            if not link:
                link = xml_child_text(
                    entry,
                    {"guid", "id"}
                )

            if not title and not description:
                continue

            if not link:
                continue

            post_url = urljoin(
                used_url,
                clean_url(link)
            )

            post_url, _ = urldefrag(post_url)

            # 將第三方頁面的貼文連結轉成 X 原始網址
            status_match = re.search(
                r"/status/(\d+)",
                urlparse(post_url).path
            )

            if status_match:
                post_url = (
                    "https://x.com/"
                    f"{X_USERNAME}/status/"
                    f"{status_match.group(1)}"
                )

            # 取得貼文時間
            date_text = xml_child_text(
                entry,
                {
                    "pubdate",
                    "published",
                    "updated",
                    "date",
                }
            )

            publication_date = parse_x_date(
                date_text
            )

            # 將 HTML 內容轉成純文字
            raw_content = (
                description
                or title
            )

            soup = BeautifulSoup(
                html.unescape(raw_content),
                "html.parser"
            )

            content_text = soup.get_text(
                "\n",
                strip=True
            )

            # 擷取貼文內的外部連結
            post_links = []
            seen_urls = set()

            for anchor in soup.select("a[href]"):

                href = clean_url(
                    anchor.get("href")
                )

                if not href:
                    continue

                link_url = urljoin(
                    used_url,
                    href
                )

                link_url, _ = urldefrag(link_url)

                parsed_link = urlparse(link_url)

                if parsed_link.scheme not in (
                    "http",
                    "https"
                ):
                    continue

                if link_url in seen_urls:
                    continue

                seen_urls.add(link_url)

                post_links.append({
                    "text": anchor.get_text(
                        " ",
                        strip=True
                    ),
                    "url": link_url,
                })

            if not content_text:
                content_text = title

            results.append({
                "title": (
                    title
                    or content_text[:100]
                    or "ReoNaStaff X 貼文"
                ),

                "articleTitle": (
                    title
                    or "ReoNaStaff X 貼文"
                ),

                "articleMeta": date_text,

                "url": post_url,

                "source": "ReoNaStaff X",

                "publicationDate": publication_date,

                "content": content_text,

                "links": post_links,

                "contentStatus": "success",

                "contentFetchedAt": (
                    datetime.now(timezone.utc).isoformat()
                ),

                "postType": "X 貼文，待人工確認",

                "sourceAccount": "@ReoNaStaff",
            })

        # 依貼文網址去重
        unique = {
            item["url"]: item
            for item in results
        }

        results = list(unique.values())

        print(
            f"ReoNaStaff X：找到 {len(results)} 筆貼文"
        )

        for item in results[:5]:

            print(
                f'貼文：{item["articleTitle"][:100]}'
            )

            print(
                f'日期：{item["publicationDate"]}'
            )

            print(
                f'網址：{item["url"]}'
            )

        return results

    except Exception as error:

        message = (
            f"ReoNaStaff X RSS 資料解析失敗：{error}"
        )

        errors.append(message)
        print(message)

        return []


# =====================================
# 主程式
# =====================================

def main():

    checked_at = datetime.now(
        timezone.utc
    ).isoformat()

    with sync_playwright() as p:

        browser = p.chromium.launch(
            headless=True
        )

        announcements, errors = collect_announcements(
            browser
        )

        # 原本 Sony Music 公告正文擷取
        fetch_article_content(
            browser,
            announcements,
            errors
        )

        browser.close()

    # =====================================
    # 新增 X 貼文
    # =====================================

    x_posts = collect_x_posts(errors)

    announcements.extend(x_posts)

    # 再次依網址去重
    unique = {
        item["url"]: item
        for item in announcements
    }

    announcements = list(
        unique.values()
    )

    # =====================================
    # 統計
    # =====================================

    success_count = sum(
        1
        for item in announcements
        if item.get("contentStatus") == "success"
    )

    failed_count = sum(
        1
        for item in announcements
        if item.get("contentStatus") == "failed"
    )

    sony_count = sum(
        1
        for item in announcements
        if item.get("source") == "Sony Music"
    )

    x_count = sum(
        1
        for item in announcements
        if item.get("source") == "ReoNaStaff X"
    )

    output = {
        "checkedAt": checked_at,

        "announcements": announcements,

        "statistics": {
            "total": len(announcements),

            "contentSuccess": success_count,

            "contentFailed": failed_count,

            "sonyMusic": sony_count,

            "reonaStaffX": x_count,
        },

        "errors": errors,

        "note": (
            "已擷取 ReoNa 官方網站及 Sony Music 正式公告，"
            "並新增 ReoNaStaff X 公開 RSS 貼文來源。"
            "X 貼文僅列為待確認候選，不會自動成為正式活動。"
        ),
    }

    # =====================================
    # 儲存 JSON
    # =====================================

    Path("site").mkdir(exist_ok=True)

    Path("site/discovered.json").write_text(
        json.dumps(
            output,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    # =====================================
    # 執行結果
    # =====================================

    print("\n===== 執行結果 =====")

    print(
        f"公告及貼文總數：{len(announcements)}"
    )

    print(
        f"Sony Music 公告：{sony_count}"
    )

    print(
        f"ReoNaStaff X 貼文：{x_count}"
    )

    print(
        f"正文讀取成功：{success_count}"
    )

    print(
        f"正文讀取失敗：{failed_count}"
    )

    print(
        f"錯誤數量：{len(errors)}"
    )

    print(
        "已更新：site/discovered.json"
    )


if __name__ == "__main__":
    main()
