#!/usr/bin/env python3
import csv
import html
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import unquote, urljoin
from urllib.request import Request, urlopen


LAW_BASE = "https://www.law.go.kr/LSW/"
ROOT_DIR = Path(__file__).resolve().parents[1] / "원문" / "추가_부처별_시험기준"

LAW_STANDARDS = [
    {
        "ministry": "식품의약품안전처",
        "folder": "01_식품의_기준_및_규격_현행_20260316",
        "title": "식품의 기준 및 규격",
        "note": "식품공전. 현재 시행본으로 확인된 국가법령정보센터 행정규칙.",
        "admRulSeq": "2100000276186",
    },
    {
        "ministry": "식품의약품안전처",
        "folder": "02_식품의_기준_및_규격_앞으로시행_20261001",
        "title": "식품의 기준 및 규격",
        "note": "식품공전. 앞으로 시행될 규칙으로 표시된 고시 제2026-1호.",
        "admRulSeq": "2100000272902",
    },
    {
        "ministry": "식품의약품안전처",
        "folder": "03_식품첨가물의_기준_및_규격",
        "title": "식품첨가물의 기준 및 규격",
        "note": "식품첨가물공전.",
        "admRulSeq": "2100000268862",
    },
    {
        "ministry": "식품의약품안전처",
        "folder": "04_대한민국약전",
        "title": "대한민국약전",
        "note": "Korean Pharmacopoeia.",
        "admRulSeq": "2100000257052",
    },
    {
        "ministry": "식품의약품안전처",
        "folder": "05_대한민국약전외한약_생약_규격집",
        "title": "대한민국약전외한약(생약)규격집",
        "note": "한약/생약 공정서.",
        "admRulSeq": "2100000251420",
    },
    {
        "ministry": "식품의약품안전처",
        "folder": "06_화장품_안전기준_등에_관한_규정",
        "title": "화장품 안전기준 등에 관한 규정",
        "note": "화장품 안전기준 및 시험법 관련 별표 포함.",
        "admRulSeq": "2100000276068",
    },
    {
        "ministry": "해양수산부_국립수산물품질관리원",
        "folder": "01_수산물_수산가공품_검사기준에_관한_고시",
        "title": "수산물ㆍ수산가공품 검사기준에 관한 고시",
        "note": "사용자가 말한 수산물 및 수산가공품 기준 후보의 현행 고시명.",
        "admRulSeq": "2100000274556",
    },
    {
        "ministry": "농촌진흥청",
        "folder": "01_비료_공정규격_설정",
        "title": "비료 공정규격 설정",
        "note": "비료 공정규격 및 관련 별표.",
        "admRulSeq": "2100000262400",
    },
    {
        "ministry": "국토교통부",
        "folder": "01_건설공사_품질관리_업무지침",
        "title": "건설공사 품질관리 업무지침",
        "note": "현행 건설공사 품질시험기준은 이 고시 별표 2에 포함.",
        "admRulSeq": "2100000260210",
    },
]

EXTERNAL_STANDARDS = [
    {
        "ministry": "식품의약품안전처",
        "folder": "07_농약잔류허용기준_분석정보",
        "title": "농약잔류허용기준 한국 엑셀",
        "source_url": (
            "https://www.foodsafetykorea.go.kr/residue/prd/info/"
            "excelSaveNotUsKr.do?menuKey=1&subMenuKey=9&searchFlag=prd&excelSave=1&excelSaveInput="
        ),
        "file_name": "농약잔류허용기준_한국_엑셀_20260513.xls",
        "note": "식품안전나라 잔류물질정보에서 제공하는 농약잔류허용기준 한국 엑셀저장.",
    },
    {
        "ministry": "식품의약품안전처",
        "folder": "07_농약잔류허용기준_분석정보",
        "title": "농약분석정보 GC 분석조건",
        "source_url": "https://www.foodsafetykorea.go.kr/residue/prd/manual/gcRule.do?menuKey=1&subMenuKey=322",
        "file_name": "농약분석정보_GC분석조건.html",
        "note": "식품안전나라 잔류물질정보 농약분석정보 HTML 원문.",
    },
    {
        "ministry": "식품의약품안전처",
        "folder": "07_농약잔류허용기준_분석정보",
        "title": "농약분석정보 GC 분석정보",
        "source_url": "https://www.foodsafetykorea.go.kr/residue/prd/manual/gcInfo.do?menuKey=1&subMenuKey=322",
        "file_name": "농약분석정보_GC분석정보.html",
        "note": "식품안전나라 잔류물질정보 농약분석정보 HTML 원문.",
    },
    {
        "ministry": "식품의약품안전처",
        "folder": "07_농약잔류허용기준_분석정보",
        "title": "농약분석정보 HPLC 분석조건",
        "source_url": "https://www.foodsafetykorea.go.kr/residue/prd/manual/hplcRule.do?menuKey=1&subMenuKey=322",
        "file_name": "농약분석정보_HPLC분석조건.html",
        "note": "식품안전나라 잔류물질정보 농약분석정보 HTML 원문.",
    },
    {
        "ministry": "식품의약품안전처",
        "folder": "07_농약잔류허용기준_분석정보",
        "title": "농약분석정보 HPLC 분석정보",
        "source_url": "https://www.foodsafetykorea.go.kr/residue/prd/manual/hplcInfo.do?menuKey=1&subMenuKey=322",
        "file_name": "농약분석정보_HPLC분석정보.html",
        "note": "식품안전나라 잔류물질정보 농약분석정보 HTML 원문.",
    },
]


def request(url, *, binary=False, retries=3):
    req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            with urlopen(req, timeout=90) as resp:
                body = resp.read()
                headers = dict(resp.headers)
                return (body, headers) if binary else (body.decode("utf-8", errors="replace"), headers)
        except Exception as exc:  # pragma: no cover - operational retry path
            last_error = exc
            time.sleep(0.8 * attempt)
    raise RuntimeError(f"request failed after {retries} attempts: {url}: {last_error}")


def safe_filename(value):
    value = html.unescape(value or "")
    value = re.sub(r"<[^>]+>", "", value)
    value = value.replace("/", "_").replace("\\", "_").replace(":", "_")
    value = re.sub(r"[\0\r\n\t]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value[:180] or "unnamed"


def content_disposition_name(header):
    if not header:
        return ""
    match = re.search(r"filename\*?=(?:UTF-8''|\"?)([^\";]+)", header, flags=re.I)
    if not match:
        return ""
    return safe_filename(unquote(match.group(1)))


def parse_meta(body_html):
    text = re.sub(r"<[^>]+>", " ", body_html)
    text = html.unescape(re.sub(r"\s+", " ", text)).strip()
    title = re.search(r"<h2>(.*?)</h2>", body_html, flags=re.S)
    summary = re.search(r'<div class="subtit1">\s*(.*?)\s*</div>', body_html, flags=re.S)
    return {
        "page_title": safe_filename(title.group(1)) if title else "",
        "summary": safe_filename(summary.group(1)) if summary else "",
        "plain_text_head": text[:1000],
    }


def parse_attachments(att_html):
    links = re.findall(r'<a href="([^"]*flDownload\.do\?[^"]+)"[^>]*>(.*?)</a>', att_html, flags=re.S)
    files = []
    for href, label in links:
        files.append({"url": urljoin(LAW_BASE, html.unescape(href)), "label": safe_filename(label)})
    return files


def download_law_standard(item):
    out_dir = ROOT_DIR / item["ministry"] / item["folder"]
    out_dir.mkdir(parents=True, exist_ok=True)

    seq = item["admRulSeq"]
    info_url = f"{LAW_BASE}admRulInfoP.do?admRulSeq={seq}&chrClsCd=010201"
    body_url = f"{LAW_BASE}admRulLsInfoR.do?admRulSeq={seq}&joTpYn=Y&languageType=KO&chrClsCd=010201"
    att_url = f"{LAW_BASE}admRulAttFlList.do?admRulSeq={seq}"

    info_html, _ = request(info_url)
    body_html, _ = request(body_url)
    att_html, _ = request(att_url)

    (out_dir / "국가법령정보센터_페이지.html").write_text(info_html, encoding="utf-8")
    (out_dir / "본문.html").write_text(body_html, encoding="utf-8")
    (out_dir / "첨부파일_목록.html").write_text(att_html, encoding="utf-8")

    meta = parse_meta(body_html)
    attachment_rows = []
    for idx, file_info in enumerate(parse_attachments(att_html), start=1):
        data, headers = request(file_info["url"], binary=True)
        header_name = content_disposition_name(headers.get("Content-Disposition", ""))
        file_name = header_name or file_info["label"] or f"attachment_{idx}"
        target = out_dir / safe_filename(file_name)
        target.write_bytes(data)
        attachment_rows.append(
            {
                "title": item["title"],
                "admRulSeq": seq,
                "file_name": target.name,
                "file_size": target.stat().st_size,
                "download_status": "ok" if target.stat().st_size > 0 else "empty",
                "source_url": file_info["url"],
            }
        )

    meta.update(
        {
            "title": item["title"],
            "admRulSeq": seq,
            "note": item["note"],
            "info_url": info_url,
            "body_url": body_url,
            "attachment_list_url": att_url,
            "attachment_count": len(attachment_rows),
            "downloaded_at": time.strftime("%Y-%m-%d %H:%M:%S %z"),
        }
    )
    (out_dir / "_metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    with (out_dir / "_attachments.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["title", "admRulSeq", "file_name", "file_size", "download_status", "source_url"],
        )
        writer.writeheader()
        writer.writerows(attachment_rows)

    return {
        "group": "law",
        "ministry": item["ministry"],
        "folder": item["folder"],
        "title": item["title"],
        "admRulSeq": seq,
        "summary": meta.get("summary", ""),
        "attachment_count": len(attachment_rows),
        "source_url": info_url,
        "status": "ok",
    }


def download_external(item):
    out_dir = ROOT_DIR / item["ministry"] / item["folder"]
    out_dir.mkdir(parents=True, exist_ok=True)
    data, headers = request(item["source_url"], binary=True)
    file_name = content_disposition_name(headers.get("Content-Disposition", "")) or item["file_name"]
    target = out_dir / safe_filename(file_name)
    target.write_bytes(data)
    return {
        "group": "external",
        "ministry": item["ministry"],
        "folder": item["folder"],
        "title": item["title"],
        "file_name": target.name,
        "file_size": target.stat().st_size,
        "source_url": item["source_url"],
        "note": item["note"],
        "status": "ok" if target.stat().st_size > 0 else "empty",
    }


def main():
    ROOT_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    errors = []

    for item in LAW_STANDARDS:
        print(f"법령 다운로드: {item['ministry']} / {item['title']} ({item['admRulSeq']})", flush=True)
        try:
            rows.append(download_law_standard(item))
        except Exception as exc:
            errors.append({"title": item["title"], "source": item.get("admRulSeq", ""), "error": str(exc)})

    for item in EXTERNAL_STANDARDS:
        print(f"외부 공식자료 다운로드: {item['title']}", flush=True)
        try:
            rows.append(download_external(item))
        except Exception as exc:
            errors.append({"title": item["title"], "source": item.get("source_url", ""), "error": str(exc)})

    with (ROOT_DIR / "_summary.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        fieldnames = sorted({key for row in rows for key in row.keys()})
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    (ROOT_DIR / "_summary.json").write_text(
        json.dumps(
            {
                "downloaded_at": time.strftime("%Y-%m-%d %H:%M:%S %z"),
                "success_count": len(rows),
                "error_count": len(errors),
                "errors": errors,
                "items": rows,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    if errors:
        print(json.dumps(errors, ensure_ascii=False, indent=2))
        return 1
    print(f"완료: {len(rows)}개 기준/자료 묶음 저장")
    return 0


if __name__ == "__main__":
    sys.exit(main())
