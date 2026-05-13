#!/usr/bin/env python3
import csv
import html
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import Request, urlopen


BASE_URL = "https://www.nifs.go.kr"
LIST_URL = f"{BASE_URL}/board/actionBoard0052List.do"
NOTICE_URL = (
    f"{BASE_URL}/board/actionBoard0005View.do?"
    "BBS_CL_ALL=ABC&BBS_CL_CD=ALL&BBS_ID=20231211163858762SOR&MENU_ID=M0000092&selectPage=5"
)


def get(url, *, binary=False, retries=3):
    req = Request(url, headers={"User-Agent": "Mozilla/5.0", "Referer": BASE_URL})
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            with urlopen(req, timeout=40) as resp:
                body = resp.read()
                return body if binary else body.decode("utf-8", errors="replace")
        except Exception as exc:  # pragma: no cover - operational retry path
            last_error = exc
            time.sleep(0.8 * attempt)
    raise RuntimeError(f"request failed after {retries} attempts: {url}: {last_error}")


def clean_text(value):
    value = re.sub(r"<[^>]+>", "", value)
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def safe_filename(value):
    value = clean_text(value)
    value = value.replace("/", "_").replace("\\", "_").replace(":", "_")
    value = re.sub(r"[\0\r\n\t]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value[:180] or "unnamed"


def parse_total_pages(page_html):
    total_match = re.search(r'검색 결과\s*<span class="point">([\d,]+)</span>개', page_html)
    pages = [int(v) for v in re.findall(r"selectPage=(\d+)&", page_html)]
    total = int(total_match.group(1).replace(",", "")) if total_match else 0
    inferred_pages = (total + 9) // 10 if total else 1
    return total, max([inferred_pages, *pages]) if pages else inferred_pages


def parse_standard_rows(page_html):
    rows = re.findall(r"<tr[^>]*>\s*(.*?)\s*</tr>", page_html, flags=re.S)
    parsed = []
    for row in rows:
        category = re.search(r'<td data-label="분류">(.*?)</td>', row, flags=re.S)
        title = re.search(r'<td data-label="제목"[^>]*>.*?<a[^>]*>(.*?)</a>', row, flags=re.S)
        file_link = re.search(r'<a href="([^"]*fileDownloadStat\.do\?FILE_ID=[^"]+)" title="([^"]+)"', row, flags=re.S)
        no = re.search(r'<td data-label="번호"[^>]*>(.*?)</td>', row, flags=re.S)
        if not (category and title and file_link):
            continue
        parsed.append(
            {
                "no": clean_text(no.group(1)) if no else "",
                "category": clean_text(category.group(1)),
                "title": clean_text(title.group(1)),
                "file_url": urljoin(BASE_URL, html.unescape(file_link.group(1))),
                "file_name": safe_filename(file_link.group(2)),
            }
        )
    return parsed


def parse_notice_files(page_html):
    items = []
    blocks = re.findall(r'<div class="file-name">(.*?)</div>.*?fnFileDown\(\'([^\']+)\'\)', page_html, flags=re.S)
    for block, file_id in blocks:
        name = clean_text(block)
        name = re.sub(r"^(hwp|hwpx|pdf)\s+", "", name, flags=re.I)
        name = re.sub(r"\s*\[(hwp|hwpx|pdf),\s*\d+B\]\s*$", "", name, flags=re.I)
        items.append(
            {
                "file_id": file_id,
                "file_name": safe_filename(name),
                "file_url": f"{BASE_URL}/cmmnFile/fileDownloadStat.do?FILE_ID={file_id}",
            }
        )
    return items


def main():
    root = Path(__file__).resolve().parents[1]
    out_root = root / "원문" / "국립수산과학원_해양환경공정시험기준"
    standards_dir = out_root / "공정시험기준전문_PDF"
    notice_dir = out_root / "고시_전문_HWPX"
    standards_dir.mkdir(parents=True, exist_ok=True)
    notice_dir.mkdir(parents=True, exist_ok=True)

    first_page = get(f"{LIST_URL}?selectPage=1&BBS_CL_ALL=ABCD&BBS_CL_CD=ALL")
    total, pages = parse_total_pages(first_page)
    print(f"해양환경 공정시험기준전문: {total}건, {pages}페이지", flush=True)

    rows = []
    for page_num in range(1, pages + 1):
        page = first_page if page_num == 1 else get(f"{LIST_URL}?selectPage={page_num}&BBS_CL_ALL=ABCD&BBS_CL_CD=ALL")
        rows.extend(parse_standard_rows(page))

    for row in rows:
        category_dir = standards_dir / safe_filename(row["category"])
        category_dir.mkdir(parents=True, exist_ok=True)
        target = category_dir / row["file_name"]
        if not target.exists() or target.stat().st_size == 0:
            target.write_bytes(get(row["file_url"], binary=True))
            time.sleep(0.05)
        row["download_status"] = "ok" if target.exists() and target.stat().st_size > 0 else "empty"
        row["file_size"] = target.stat().st_size if target.exists() else 0

    notice_html = get(NOTICE_URL)
    notice_files = parse_notice_files(notice_html)
    for item in notice_files:
        target = notice_dir / item["file_name"]
        if not target.exists() or target.stat().st_size == 0:
            target.write_bytes(get(item["file_url"], binary=True))
            time.sleep(0.05)
        item["download_status"] = "ok" if target.exists() and target.stat().st_size > 0 else "empty"
        item["file_size"] = target.stat().st_size if target.exists() else 0

    with (out_root / "_metadata.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["no", "category", "title", "file_name", "file_size", "download_status", "file_url"],
        )
        writer.writeheader()
        writer.writerows(rows)

    with (out_root / "_notice_files.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["file_id", "file_name", "file_size", "download_status", "file_url"],
        )
        writer.writeheader()
        writer.writerows(notice_files)

    (out_root / "_summary.json").write_text(
        json.dumps(
            {
                "standard_list_source": LIST_URL,
                "notice_source": NOTICE_URL,
                "downloaded_at": time.strftime("%Y-%m-%d %H:%M:%S %z"),
                "standard_files": len(rows),
                "notice_files": len(notice_files),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    failures = [row for row in rows + notice_files if row.get("download_status") != "ok"]
    print(f"완료: {len(rows)}개 PDF, {len(notice_files)}개 고시파일, 실패/누락 {len(failures)}개")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
