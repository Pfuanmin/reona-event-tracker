
import json
import re
import hashlib
import html
import unicodedata
from datetime import datetime, timezone
from pathlib import Path


# =====================================
# 檔案位置
# =====================================

DISCOVERED_FILE = Path("site/discovered.json")
EVENTS_FILE = Path("site/events.json")
OUTPUT_FILE = Path("site/suggested_events.json")


# =====================================
# 活動分類規則
# 保留目前已確認正確的分類
# =====================================

TITLE_RULES = [
    ("粉絲俱樂部活動", [
        r"ふあんくらぶ", r"ファンクラブ", r"FC限定",
        r"会員限定", r"FCイベント",
    ]),
    ("公開活動及合作演出", [
        r"リリースイベント", r"振替日程", r"イベント出演",
        r"ゲスト出演", r"公開収録", r"イベント開催",
    ]),
    ("電視、廣播及網路節目", [
        r"テレビ出演", r"ラジオ出演", r"番組出演",
        r"放送決定", r"メディア出演",
    ]),
    ("演唱會及 Live", [
        r"CONCERT", r"コンサート", r"ワンマン",
        r"TOUR", r"ツアー", r"ライブ開催",
        r"公演情報", r"公演決定",
    ]),
    ("線上直播及配信", [
        r"リリックビデオ", r"Lyric Video",
        r"プレミア公開", r"YouTube Premiere",
        r"生配信", r"ライブ配信", r"配信番組",
    ]),
    ("音樂作品及發售", [
        r"ベストアルバム", r"アルバム", r"シングル",
        r"楽曲配信", r"先行配信", r"配信リリース",
        r"Pre-add", r"Pre-save", r"発売決定",
        r"リリース決定", r"発売",
    ]),
    ("周邊商品及特典", [
        r"オフィシャルグッズ", r"グッズ販売",
        r"グッズ", r"CD購入特典", r"購入特典",
        r"予約特典", r"会場予約特典",
        r"会場限定特典", r"特典決定",
    ]),
]

CONTENT_RULES = [
    ("粉絲俱樂部活動", [
        r"ファンクラブ限定", r"FC限定イベント",
        r"会員限定イベント",
    ]),
    ("公開活動及合作演出", [
        r"リリースイベント", r"ゲスト出演",
        r"イベント出演",
    ]),
    ("電視、廣播及網路節目", [
        r"テレビ出演", r"ラジオ出演", r"番組出演",
    ]),
    ("演唱會及 Live", [
        r"コンサートツアー", r"ワンマンライブ",
        r"全国ツアー", r"公演日程",
    ]),
    ("線上直播及配信", [
        r"プレミア公開", r"生配信", r"ライブ配信",
    ]),
    ("音樂作品及發售", [
        r"ベストアルバム", r"シングル発売",
        r"先行配信", r"配信リリース",
    ]),
    ("周邊商品及特典", [
        r"オフィシャルグッズ", r"購入特典",
        r"予約特典", r"会場販売", r"特典付き",
    ]),
]


# =====================================
# 日期格式
#
# 支援：
# 2026年10月3日
# 2026/10/3
# 2026.10.03
# 10月3日
# 10/3
#
# 無年份日期不接受「.」作為分隔符，
# 避免把項目編號 1.7/22 誤認為 1月7日。
# =====================================

DATE_PATTERN = re.compile(
    r"(?<!\d)"
    r"(?:"
    r"(?P<year>20\d{2})\s*(?:年|[./-])\s*"
    r"(?P<month>\d{1,2})\s*(?:月|[./-])\s*"
    r"(?P<day>\d{1,2})\s*日?"
    r"|"
    r"(?P<month_only>\d{1,2})\s*(?:月|/|-)\s*"
    r"(?P<day_only>\d{1,2})\s*日?"
    r")"
    r"(?!\d)"
)


# =====================================
# 日期用途規則
# =====================================

DATE_ROLE_RULES = [
    ("通知或聯絡期限", [
        "当選者への連絡", "当選者にメール",
        "メールでご連絡", "メールが届",
        "ご連絡期限", "連絡期限",
        "通知期限", "返信期限",
        "確認期限", "までにご返信",
    ]),
    ("報名或預約期間", [
        "キャンペーン期間",
        "キャンペーン実施期間",
        "対象期間",
        "応募期間", "受付期間",
        "予約期間", "申込期間",
        "エントリー期間", "実施期間",
        "応募締切", "受付開始",
        "受付終了", "申込締切",
        "締切", "応募", "予約受付",
        "Pre-add", "Pre-save",
    ]),
    ("特典或販售日期", [
        "先行販売時間", "先行販売",
        "販売期間", "販売開始",
        "販売時間", "販売日",
        "購入特典", "予約特典",
        "会場販売", "特典",
        "グッズ販売", "CD販売",
        "販売",
    ]),
    ("影片或節目公開日", [
        "リリックビデオ", "Lyric Video",
        "プレミア公開", "YouTube Premiere",
        "公開日時", "公開日",
        "動画公開", "映像公開",
        "放送日", "放送",
    ]),
    ("音樂作品發售日", [
        "発売日", "発売",
        "リリース日", "リリース",
        "配信スタート", "配信開始",
        "先行配信", "楽曲配信",
    ]),
    ("活動日期", [
        "振替対象イベント",
        "振替イベント", "振替日程",
        "振替公演", "リリースイベント",
        "開催日", "開催日時",
        "開催予定", "公演日",
        "公演日時", "出演日",
        "イベント開催", "イベント実施",
        "開催",
    ]),
]


# =====================================
# 文字處理
# =====================================

def normalize_text(value):
    if not value:
        return ""

    return unicodedata.normalize("NFKC", str(value))


def clean_html(value):
    if not value:
        return ""

    text = str(value)

    text = re.sub(
        r"<\s*(?:br|/p|/div|/li|/tr|/h[1-6]|/section|/article)"
        r"\b[^>]*>",
        "\n",
        text,
        flags=re.IGNORECASE,
    )

    text = re.sub(
        r"<\s*(?:p|div|li|tr|h[1-6]|section|article)"
        r"\b[^>]*>",
        "\n",
        text,
        flags=re.IGNORECASE,
    )

    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = normalize_text(text)

    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # 移除獨立的項目編號前綴：
    # 1.7/22 -> 7/22
    # 2.8/26 -> 8/26
    text = re.sub(
        r"(?m)^(\s*)\d+\.(?=\d{1,2}/\d{1,2})",
        r"\1",
        text,
    )

    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def normalize_url(value):
    if not value:
        return ""

    value = str(value).strip()

    match = re.fullmatch(
        r"\[(.*?)\]\((https?://.*?)\)",
        value,
    )

    if match:
        value = match.group(2)

    return value.strip()


# =====================================
# JSON 讀取
# =====================================

def read_json(path, default):
    if not path.exists():
        print(f"找不到檔案：{path}")
        return default

    try:
        return json.loads(
            path.read_text(encoding="utf-8")
        )

    except Exception as error:
        raise RuntimeError(
            f"JSON 讀取失敗：{path}：{error}"
        )


# =====================================
# 公告參考年份
# =====================================

def get_reference_year(item):
    values = [
        item.get("articleMeta"),
        item.get("publicationDate"),
        item.get("articleTitle"),
        item.get("title"),
    ]

    for value in values:
        match = re.search(
            r"20\d{2}",
            normalize_text(value),
        )

        if match:
            return int(match.group())

    return None


# =====================================
# 日期所在行
# =====================================

def split_blocks(text):
    return [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]


# =====================================
# 判斷日期用途
# =====================================

def identify_date_role(context):
    text = normalize_text(context).lower()

    for role, keywords in DATE_ROLE_RULES:
        for keyword in keywords:
            if keyword.lower() in text:
                return role

    return "用途待確認"


# =====================================
# 判斷是否為標題或段落標籤
#
# 遇到新標題時，會重新設定用途，
# 不再只繼承前面三行。
# =====================================

def is_heading(line):
    line = normalize_text(line).strip()

    if not line:
        return False

    # 含日期的行不當成標題
    if DATE_PATTERN.search(line):
        return False

    if len(line) > 100:
        return False

    # 日文常見標題格式
    if (
        line.startswith(("【", "＜", "<", "「", "『"))
        or line.endswith(("】", "＞", ">", "」", "』"))
    ):
        return True

    # 簡短的段落標籤
    if len(line) <= 70:
        role = identify_date_role(line)

        if role != "用途待確認":
            return True

        if re.search(
            r"概要|詳細|対象|日程|時間|内容|注意事項",
            line,
        ):
            return True

    return False


# =====================================
# 同公告明確年份對照表
# =====================================

def build_explicit_year_map(text):
    year_map = {}

    for match in DATE_PATTERN.finditer(text):
        year_text = match.group("year")

        if not year_text:
            continue

        month = int(
            match.group("month")
        )

        day = int(
            match.group("day")
        )

        year = int(year_text)

        try:
            datetime(year, month, day)
        except ValueError:
            continue

        key = (month, day)

        year_map.setdefault(
            key,
            set(),
        ).add(year)

    return year_map


# =====================================
# 日期狀態
# =====================================

def identify_date_status(date_value):
    event_date = datetime.strptime(
        date_value,
        "%Y-%m-%d",
    ).date()

    today = datetime.now(timezone.utc).date()

    if event_date < today:
        return "已過期"

    if event_date == today:
        return "今天"

    return "未來"


# =====================================
# 建立日期上下文
#
# active_heading / active_role：
# 持續繼承最近一個標題的用途。
#
# previous_role：
# 只用最近一行的明確用途補充，
# 避免整篇公告關鍵字污染所有日期。
# =====================================

def get_date_context(
    blocks,
    date_index,
    active_heading,
    active_role,
):
    current = blocks[date_index]

    context_parts = []

    if active_heading:
        context_parts.append(active_heading)

    # 只補充緊鄰前一行的明確用途
    if date_index > 0:
        previous = blocks[date_index - 1]

        previous_role = identify_date_role(previous)

        if (
            previous_role != "用途待確認"
            and previous not in context_parts
        ):
            context_parts.append(previous)

    if current not in context_parts:
        context_parts.append(current)

    context = "\n".join(context_parts)

    current_role = identify_date_role(current)

    if current_role != "用途待確認":
        role = current_role
    elif active_role != "用途待確認":
        role = active_role
    else:
        role = identify_date_role(context)

    return context, role


# =====================================
# 日期辨識
# =====================================

def extract_dates(
    text,
    reference_year=None,
    article_title="",
):
    results = []

    if not text:
        return results

    normalized = clean_html(text)
    blocks = split_blocks(normalized)

    explicit_year_map = build_explicit_year_map(
        normalized
    )

    seen = set()

    active_heading = ""
    active_role = "用途待確認"

    for block_index, block in enumerate(blocks):

        # 遇到新標題，重新設定段落用途
        if is_heading(block):
            active_heading = block
            active_role = identify_date_role(block)

        # 標題本身沒有日期時，繼續尋找下一行
        for match in DATE_PATTERN.finditer(block):

            year_text = match.group("year")

            if year_text:
                year = int(year_text)
                year_inferred = False
                year_corrected = False

                month = int(match.group("month"))
                day = int(match.group("day"))

            else:
                month = int(match.group("month_only"))
                day = int(match.group("day_only"))

                key = (month, day)

                possible_years = explicit_year_map.get(
                    key,
                    set(),
                )

                if len(possible_years) == 1:
                    year = next(iter(possible_years))
                    year_inferred = True
                    year_corrected = True

                else:
                    year = reference_year
                    year_inferred = True
                    year_corrected = False

            if year is None:
                continue

            try:
                date_value = datetime(
                    year,
                    month,
                    day,
                ).date().isoformat()

            except ValueError:
                continue

            context, role = get_date_context(
                blocks,
                block_index,
                active_heading,
                active_role,
            )

            status = identify_date_status(
                date_value
            )

            # 同一天不同用途必須保留
            key = (
                date_value,
                role,
                block,
            )

            if key in seen:
                continue

            seen.add(key)

            results.append({
                "date": date_value,
                "originalText": match.group(0),
                "yearInferred": year_inferred,
                "yearCorrectedByExplicitDate": year_corrected,
                "role": role,
                "dateStatus": status,
                "context": context,
                "sourceLine": block,
                "sectionHeading": active_heading,
            })

    results.sort(
        key=lambda item: (
            item["date"],
            item["role"],
            item["sourceLine"],
        )
    )

    return results


# =====================================
# 分類規則比對
# =====================================

def match_rules(text, rules):
    text = normalize_text(text)

    for category, patterns in rules:
        for pattern in patterns:
            if re.search(
                pattern,
                text,
                flags=re.IGNORECASE,
            ):
                return category

    return "未分類"


# =====================================
# 活動分類
# =====================================

def suggest_category(title, content):
    normalized_title = normalize_text(title)

    explicit_merch_patterns = [
        r"オフィシャルグッズ",
        r"グッズ販売",
        r"会場予約特典",
        r"会場限定特典",
        r"CD購入特典",
        r"購入特典",
        r"予約特典",
    ]

    for pattern in explicit_merch_patterns:
        if re.search(
            pattern,
            normalized_title,
            flags=re.IGNORECASE,
        ):
            return "周邊商品及特典", "標題判斷"

    category = match_rules(
        normalized_title,
        TITLE_RULES,
    )

    if category != "未分類":
        return category, "標題判斷"

    category = match_rules(
        content,
        CONTENT_RULES,
    )

    if category != "未分類":
        return category, "正文判斷"

    return "未分類", "無法判斷"


# =====================================
# 建立穩定 ID
# =====================================

def create_id(value):
    value = str(value or "unknown")

    result = hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()[:12]

    return "suggest-" + result


# =====================================
# 比對現有活動
# =====================================

def find_existing_matches(url, events):
    matches = []

    target = normalize_url(url)

    if not target:
        return matches

    for event in events:
        existing_url = normalize_url(
            event.get("url")
        )

        if existing_url == target:
            matches.append(
                event.get("id", "")
            )

    return matches


# =====================================
# 分析單篇公告
# =====================================

def analyze_announcement(item, events):
    title = (
        item.get("articleTitle")
        or item.get("title")
        or "未命名公告"
    )

    content = clean_html(
        item.get("content") or ""
    )

    url = normalize_url(
        item.get("url")
    )

    reference_year = get_reference_year(item)

    # 日期從正文辨識，不把公告標題的關鍵字
    # 無限制套用到正文所有日期。
    dates = extract_dates(
        content,
        reference_year,
        str(title),
    )

    category, category_basis = suggest_category(
        title,
        content,
    )

    existing_matches = find_existing_matches(
        url,
        events,
    )

    return {
        "id": create_id(url or title),
        "title": title,
        "categorySuggestion": category,
        "categoryBasis": category_basis,
        "dateCandidates": dates,
        "publicationDate": item.get("publicationDate"),
        "sourceTitle": item.get("title"),
        "sourceUrl": url,
        "source": item.get("source"),
        "contentStatus": item.get("contentStatus"),
        "existingEventMatches": existing_matches,
        "reviewStatus": "待人工確認",
        "contentPreview": content[:500],
        "links": item.get("links", []),
    }


# =====================================
# 統計
# =====================================

def count_category_statistics(candidates):
    statistics = {}

    for item in candidates:
        key = item.get(
            "categorySuggestion",
            "未分類",
        )

        statistics[key] = statistics.get(key, 0) + 1

    return statistics


def count_date_statistics(candidates, field):
    statistics = {}

    for item in candidates:
        for date_item in item.get(
            "dateCandidates",
            [],
        ):
            key = date_item.get(
                field,
                "未分類",
            )

            statistics[key] = statistics.get(key, 0) + 1

    return statistics


# =====================================
# 主程式
# =====================================

def main():
    print("===== ReoNa 活動資料分析 =====")

    discovered = read_json(
        DISCOVERED_FILE,
        {},
    )

    events = read_json(
        EVENTS_FILE,
        [],
    )

    announcements = discovered.get(
        "announcements",
        [],
    )

    if not isinstance(announcements, list):
        raise RuntimeError(
            "discovered.json 的 announcements 格式錯誤"
        )

    if not isinstance(events, list):
        raise RuntimeError(
            "events.json 必須是 JSON 陣列"
        )

    print(f"公告數量：{len(announcements)}")
    print(f"現有活動數量：{len(events)}")

    candidates = []
    seen_urls = set()

    for item in announcements:
        if not isinstance(item, dict):
            continue

        url = normalize_url(
            item.get("url")
        )

        if url and url in seen_urls:
            continue

        if url:
            seen_urls.add(url)

        candidate = analyze_announcement(
            item,
            events,
        )

        candidates.append(candidate)

        print("\n公告：" + candidate["title"])

        print(
            "分類建議："
            + candidate["categorySuggestion"]
            + "（"
            + candidate["categoryBasis"]
            + "）"
        )

        print(
            "日期候選："
            + str(len(candidate["dateCandidates"]))
        )

        for date_item in candidate["dateCandidates"]:
            inferred_mark = (
                "（推定年份）"
                if date_item["yearInferred"]
                else ""
            )

            corrected_mark = (
                "（同公告明確年份校正）"
                if date_item["yearCorrectedByExplicitDate"]
                else ""
            )

            print(
                "  "
                + date_item["date"]
                + " | "
                + date_item["role"]
                + " | "
                + date_item["dateStatus"]
                + inferred_mark
                + corrected_mark
            )

            print(
                "    上下文："
                + date_item["context"].replace("\n", " / ")
            )

    # =================================
    # 統計
    # =================================

    category_statistics = count_category_statistics(
        candidates
    )

    date_role_statistics = count_date_statistics(
        candidates,
        "role",
    )

    date_status_statistics = count_date_statistics(
        candidates,
        "dateStatus",
    )

    inferred_count = sum(
        1
        for item in candidates
        for date_item in item["dateCandidates"]
        if date_item["yearInferred"]
    )

    explicit_count = sum(
        1
        for item in candidates
        for date_item in item["dateCandidates"]
        if not date_item["yearInferred"]
    )

    corrected_count = sum(
        1
        for item in candidates
        for date_item in item["dateCandidates"]
        if date_item["yearCorrectedByExplicitDate"]
    )

    # =================================
    # 輸出
    # =================================

    output = {
        "generatedAt": datetime.now(
            timezone.utc
        ).isoformat(),

        "sourceFile": str(DISCOVERED_FILE),

        "existingEventCount": len(events),

        "announcementCount": len(announcements),

        "candidateCount": len(candidates),

        "categoryStatistics": category_statistics,

        "dateRoleStatistics": date_role_statistics,

        "dateStatusStatistics": date_status_statistics,

        "dateYearStatistics": {
            "explicitYear": explicit_count,
            "inferredYear": inferred_count,
            "correctedByExplicitDate": corrected_count,
        },

        "candidates": candidates,

        "note": (
            "本檔案僅供活動候選資料分析及人工確認。"
            "日期用途會依日期所在行、段落標題及相鄰上下文判斷。"
            "段落標題用途會持續沿用，直到遇到下一個標題。"
            "無年份日期若同公告存在唯一相同月日的明確年份，"
            "會優先使用該年份。"
            "同一天不同用途會分別保留。"
            "日期狀態區分已過期、今天及未來。"
            "本程式不會修改 events.json。"
        ),
    }

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_FILE.write_text(
        json.dumps(
            output,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\n===== 分析完成 =====")

    print(f"公告總數：{len(announcements)}")
    print(f"候選資料：{len(candidates)}")

    print(f"分類統計：{category_statistics}")
    print(f"日期用途統計：{date_role_statistics}")
    print(f"日期狀態統計：{date_status_statistics}")

    print(
        "年份統計："
        f"明確年份 {explicit_count} 筆，"
        f"推定年份 {inferred_count} 筆，"
        f"同公告年份校正 {corrected_count} 筆"
    )

    print(f"已產生：{OUTPUT_FILE}")
    print("原有 events.json 未作任何修改。")


if __name__ == "__main__":
    main()
