#!/usr/bin/env python3
import csv
import html
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


BASE_URL = "https://qaqc.nier.go.kr"
LIST_URL = f"{BASE_URL}/qaqcnew/standard/standardlist.do"
AJAX_URL = f"{BASE_URL}/qaqcnew/simple/simplelistajax.do"
DOWNLOAD_URL = f"{BASE_URL}/qaqcnew/notice/boardfiledown.do"

FIELDS = [
    ("009", "01_대기오염"),
    ("003", "02_실내공기질"),
    ("008", "03_수질오염"),
    ("004", "04_먹는물수질"),
    ("001", "05_토양오염"),
    ("010", "06_악취"),
    ("006", "07_폐기물"),
    ("011", "08_빛공해"),
    ("005", "09_소음진동"),
    ("002", "10_잔류성유기오염물질"),
    ("007", "11_유해화학물질"),
    ("012", "12_환경유해인자"),
    ("013", "13_온실가스"),
]


def post(url, data, *, binary=False, retries=3):
    payload = urlencode(data).encode("utf-8")
    req = Request(
        url,
        data=payload,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Content-Type": "application/x-www-form-urlencoded",
            "Referer": LIST_URL,
        },
    )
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
    match = re.search(r"총\s*([\d,]+)건\s*\(<span>\d+</span>/(\d+)\s*페이지", page_html)
    if not match:
        return 0, 0
    return int(match.group(1).replace(",", "")), int(match.group(2))


def parse_rows(page_html):
    rows = re.findall(r"<tr>\s*(.*?)\s*</tr>", page_html, flags=re.S)
    parsed = []
    for row in rows:
        match = re.search(
            r"standardDetail\('([^']+)'\s*,\s*'([^']+)'\);\">(.*?)</a>",
            row,
            flags=re.S,
        )
        if not match:
            continue
        board_id, contents_no, title = match.groups()
        cells = [clean_text(cell) for cell in re.findall(r'<td[^>]*class="tbl1td[^"]*"[^>]*>(.*?)</td>', row, flags=re.S)]
        es_no = cells[2] if len(cells) > 2 else ""
        notice_date = cells[3] if len(cells) > 3 else ""
        parsed.append(
            {
                "board_id": board_id,
                "contents_no": contents_no,
                "title": clean_text(title),
                "es_no": es_no,
                "notice_date": notice_date,
            }
        )
    return parsed


def file_list(board_id, contents_no):
    raw = post(
        AJAX_URL,
        {
            "board_id": board_id,
            "contents_no": contents_no,
            "returnType": "json",
            "queryKey": "board.notice.getBoardFileList",
        },
    )
    if raw.strip() == "{[]}":
        return []
    return json.loads(raw)


def download_file(target, board_id, contents_no, file_uid):
    return post(
        DOWNLOAD_URL,
        {"file_uid": file_uid, "board_id": board_id, "contents_no": contents_no},
        binary=True,
    )


def main():
    root = Path(__file__).resolve().parents[1]
    out_root = root / "원문" / "국립환경과학원_QAQC"
    out_root.mkdir(parents=True, exist_ok=True)

    all_rows = []
    summary = []

    for field_code, field_name in FIELDS:
        field_dir = out_root / field_name
        field_dir.mkdir(parents=True, exist_ok=True)

        first_page = post(LIST_URL, {"matrices": field_code, "Search_Area": "30", "currentPage": "1"})
        total, pages = parse_total_pages(first_page)
        print(f"{field_name}: {total}건, {pages}페이지", flush=True)

        field_rows = []
        used_filenames = set()
        for page_num in range(1, pages + 1):
            page_html = first_page if page_num == 1 else post(
                LIST_URL,
                {"matrices": field_code, "Search_Area": "30", "currentPage": str(page_num)},
            )
            rows = parse_rows(page_html)
            field_rows.extend(rows)

        for index, row in enumerate(field_rows, start=1):
            try:
                files = file_list(row["board_id"], row["contents_no"])
            except Exception as exc:
                row["download_status"] = f"file-list-error: {exc}"
                all_rows.append({"field_code": field_code, "field": field_name, **row})
                continue

            if not files:
                row["download_status"] = "no-attachment"
                row["source_page"] = LIST_URL
                all_rows.append({"field_code": field_code, "field": field_name, **row})
                continue

            for file_info in files:
                local_name = safe_filename(file_info.get("LOCAL_FILE_NAME", ""))
                prefix = safe_filename(row.get("es_no") or f"{index:04d}")
                if local_name and not local_name.startswith(prefix):
                    filename = f"{prefix} {local_name}"
                else:
                    filename = local_name
                if filename in used_filenames:
                    filename = f"{prefix}_{row.get('notice_date', '').replace('-', '')}_{row['contents_no']} {local_name}"
                used_filenames.add(filename)
                target = field_dir / filename

                if not target.exists() or target.stat().st_size == 0:
                    data = download_file(target, row["board_id"], row["contents_no"], file_info.get("FILE_UID", "0"))
                    target.write_bytes(data)
                    time.sleep(0.05)

                all_rows.append(
                    {
                        "field_code": field_code,
                        "field": field_name,
                        **row,
                        "file_name": filename,
                        "file_size": target.stat().st_size if target.exists() else 0,
                        "download_status": "ok" if target.exists() and target.stat().st_size > 0 else "empty",
                        "source_page": LIST_URL,
                    }
                )

        with (field_dir / "_metadata.csv").open("w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.DictWriter(
                fh,
                fieldnames=[
                    "field_code",
                    "field",
                    "board_id",
                    "contents_no",
                    "title",
                    "es_no",
                    "notice_date",
                    "file_name",
                    "file_size",
                    "download_status",
                    "source_page",
                ],
            )
            writer.writeheader()
            writer.writerows([r for r in all_rows if r["field_code"] == field_code])

        ok_count = sum(1 for r in all_rows if r["field_code"] == field_code and r.get("download_status") == "ok")
        no_attachment_count = sum(
            1 for r in all_rows if r["field_code"] == field_code and r.get("download_status") == "no-attachment"
        )
        summary.append(
            {
                "field_code": field_code,
                "field": field_name,
                "listed": total,
                "downloaded": ok_count,
                "no_attachment": no_attachment_count,
            }
        )

    with (out_root / "_all_metadata.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "field_code",
                "field",
                "board_id",
                "contents_no",
                "title",
                "es_no",
                "notice_date",
                "file_name",
                "file_size",
                "download_status",
                "source_page",
            ],
        )
        writer.writeheader()
        writer.writerows(all_rows)

    (out_root / "_summary.json").write_text(
        json.dumps(
            {
                "source": LIST_URL,
                "downloaded_at": time.strftime("%Y-%m-%d %H:%M:%S %z"),
                "fields": summary,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    failures = [row for row in all_rows if row.get("download_status") not in {"ok", "no-attachment"}]
    print(f"완료: {len(all_rows) - len(failures)}개 다운로드, 실패/누락 {len(failures)}개")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
