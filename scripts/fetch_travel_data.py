#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
트립브릿지 공공데이터 수집 스크립트 (data.go.kr 오픈 API · 일 1회 정적 스냅샷)

    DATA_GO_KR_API_KEY=<vault> python3 scripts/fetch_travel_data.py

- 인증키는 환경변수 DATA_GO_KR_API_KEY 로만 읽는다. 로그·파일에 남기지 않는다.
- 결과: data/travel_live/{camping,crowd_forecast,airports,rest_areas}.json + _meta.json
- 캐시(선택): scripts/.cache/rest_areas.csv (한국도로공사_휴게소정보 파일데이터)
              scripts/.cache/tats_sweep.json (관광지 집중률 시군구 스윕 캐시)
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "travel_live"
CACHE = ROOT / "scripts" / ".cache"
KST = timezone(timedelta(hours=9))
MOBILE = {"MobileOS": "ETC", "MobileApp": "TripBridge"}
BANNED = ("구리", "인창", "쿠폰", "제휴", "광고", "애드센스")

KEY = os.environ.get("DATA_GO_KR_API_KEY", "").strip()
if not KEY:
    raise SystemExit("DATA_GO_KR_API_KEY 환경변수가 비어 있습니다.")

_log_lines: list[str] = []


def scrub(text: str) -> str:
    """인증키 원문과 serviceKey 파라미터 값을 지운다."""
    if not text:
        return text
    text = text.replace(KEY, "[secret]")
    text = text.replace(urllib.parse.quote(KEY, safe=""), "[secret]")
    text = text.replace(urllib.parse.quote_plus(KEY), "[secret]")
    return re.sub(r"(serviceKey|servicekey)=[^&\s\"']+", r"\1=[redacted]", text)


def log(msg: str) -> None:
    msg = scrub(msg)
    _log_lines.append(msg)
    print(msg, flush=True)


def get_json(url: str, params: dict, timeout: int = 40, retries: int = 2):
    q = dict(params)
    q["serviceKey"] = KEY
    full = url + "?" + urllib.parse.urlencode(q, safe="")
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(full, headers={"User-Agent": "TripBridge/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8", errors="replace").replace(KEY, "[secret]")
            return json.loads(raw)
        except Exception as e:  # noqa: BLE001
            last = scrub(str(e))
            time.sleep(1.2)
    log(f"  ! request failed: {url.split('?')[0]} ({last})")
    return None


def banned(text: str) -> bool:
    return any(b in (text or "") for b in BANNED)


def items_of(payload: dict):
    """KTO/공공데이터 공통 response.body.items.item 목록 꺼내기."""
    if not payload:
        return []
    resp = payload.get("response", payload)
    body = resp.get("body", {})
    items = body.get("items")
    if isinstance(items, dict):
        items = items.get("item", [])
    if isinstance(items, dict):
        items = [items]
    return items or []


def total_of(payload: dict) -> int:
    if not payload:
        return 0
    resp = payload.get("response", payload)
    try:
        return int(resp.get("body", {}).get("totalCount") or 0)
    except (TypeError, ValueError):
        return 0


# --------------------------------------------------------------------------- #
# 1. 고캠핑 (15101933)
# --------------------------------------------------------------------------- #
def fetch_camping():
    url = "https://apis.data.go.kr/B551011/GoCamping/basedList"
    rows: list[dict] = []
    page = 1
    total = None
    while page <= 10:
        payload = get_json(url, {**MOBILE, "numOfRows": 1000, "pageNo": page, "_type": "json"})
        got = items_of(payload)
        if not got:
            break
        rows.extend(got)
        total = total_of(payload)
        log(f"  camping page {page}: {len(got)} rows (total {total})")
        if total and len(rows) >= total:
            break
        page += 1

    fields = [
        "id", "name", "types", "lct", "sido", "sggu", "addr", "tel", "homepage", "resveUrl", "resveCl",
        "img", "lat", "lng", "sbrs", "sbrsEtc", "toilet", "swrm", "wtrpl", "brazier", "animal", "theme",
        "rent", "glampInner", "caravInner", "trler", "caravAcmpny", "gnrl", "auto", "glampCo", "caravCo",
        "status", "feature", "insrnc", "manage", "updated",
    ]
    out = []
    skipped = 0
    for r in rows:
        addr = " ".join(x for x in [r.get("addr1", ""), r.get("addr2", "")] if x).strip()
        feat = r.get("featureNm") or r.get("lineIntro") or r.get("intro") or ""
        feat = re.sub(r"<[^>]+>", " ", feat)
        feat = re.sub(r"\s+", " ", feat).strip()[:160]
        rec = [
            str(r.get("contentId", "")), str(r.get("facltNm", "")).strip(), str(r.get("induty", "")),
            str(r.get("lctCl", "")), str(r.get("doNm", "")), str(r.get("sigunguNm", "")), addr,
            str(r.get("tel", "")), str(r.get("homepage", "")), str(r.get("resveUrl", "")),
            str(r.get("resveCl", "")), str(r.get("firstImageUrl", "")), str(r.get("mapY", "")),
            str(r.get("mapX", "")), str(r.get("sbrsCl", "")), str(r.get("sbrsEtc", "")),
            int(str(r.get("toiletCo") or 0).split(".")[0] or 0), int(str(r.get("swrmCo") or 0).split(".")[0] or 0),
            int(str(r.get("wtrplCo") or 0).split(".")[0] or 0), str(r.get("brazierCl", "")),
            str(r.get("animalCmgCl", "")), str(r.get("themaEnvrnCl", "")), str(r.get("eqpmnLendCl", "")),
            str(r.get("glampInnerFclty", "")), str(r.get("caravInnerFclty", "")),
            str(r.get("trlerAcmpnyAt", "")), str(r.get("caravAcmpnyAt", "")),
            int(str(r.get("gnrlSiteCo") or 0).split(".")[0] or 0), int(str(r.get("autoSiteCo") or 0).split(".")[0] or 0),
            int(str(r.get("glampSiteCo") or 0).split(".")[0] or 0), int(str(r.get("caravSiteCo") or 0).split(".")[0] or 0),
            str(r.get("manageSttus", "")), feat, str(r.get("insrncAt", "")),
            str(r.get("mangeDivNm", "")), str(r.get("modifiedtime", "")),
        ]
        if banned(" ".join(str(x) for x in rec)):
            skipped += 1
            continue
        out.append(rec)

    payload = {
        "source": "한국관광공사_고캠핑 정보 조회서비스_GW (data.go.kr 15101933)",
        "license": "이용허락범위 제한 없음 (공공데이터포털)",
        "fetched_at": now_iso(),
        "count": len(out),
        "skipped": skipped,
        "fields": fields,
        "items": out,
    }
    (OUT / "camping.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log(f"  camping saved: {len(out)} (skipped {skipped})")
    return len(out)


# --------------------------------------------------------------------------- #
# 2. 관광지 집중률 방문자 추이 예측 (15128555)
# --------------------------------------------------------------------------- #
def fetch_crowd_forecast():
    cache = CACHE / "tats_sweep.json"
    url = "https://apis.data.go.kr/B551011/TatsCnctrRateService/tatsCnctrRatedList"
    if cache.exists():
        sweep = json.loads(cache.read_text(encoding="utf-8"))
        log(f"  crowd: cache {cache.name} ({len(sweep)} districts)")
    else:
        log("  crowd: no cache — sweeping districts (slow)")
        codes: dict[str, tuple[str, str]] = {}
        kd_path = CACHE / "kd.json"
        if not kd_path.exists():
            raise SystemExit("scripts/.cache/kd.json (시군구 코드 목록)이 필요합니다.")
        kd = json.loads(kd_path.read_text(encoding="utf-8"))
        for sido in kd["data"]:
            for sg in sido.get("children", []):
                codes[sg["code"][:5]] = (sg["name"], sido["name"])
                for gu in sg.get("children", []):
                    if gu["name"].endswith(("구", "군")):
                        codes.setdefault(gu["code"][:5], (gu["name"], sido["name"]))
        sweep = {}
        for code, (nm, sido) in sorted(codes.items()):
            params = {**MOBILE, "numOfRows": 1000, "pageNo": 1, "areaCd": code[:2], "signguCd": code, "_type": "json"}
            payload = get_json(url, params, timeout=25, retries=1)
            rows = items_of(payload)
            tc = total_of(payload)
            page = 2
            while rows and len(rows) < tc and page <= 30:
                params["pageNo"] = page
                more = items_of(get_json(url, params, timeout=25, retries=1))
                if not more:
                    break
                rows.extend(more)
                page += 1
            sweep[code] = {"name": nm, "sido": sido, "tc": tc, "rows": rows}
        cache.write_text(json.dumps(sweep, ensure_ascii=False), encoding="utf-8")

    by_att: dict[tuple, dict] = {}
    all_dates: set[str] = set()
    for v in sweep.values():
        for r in v.get("rows", []):
            ymd = str(r.get("baseYmd", ""))
            try:
                rate = float(r.get("cnctrRate"))
            except (TypeError, ValueError):
                continue
            key = (r.get("areaCd", ""), r.get("signguCd", ""), r.get("tAtsNm", ""))
            ent = by_att.setdefault(key, {"sido": r.get("areaNm", ""), "sggu": r.get("signguNm", ""), "name": r.get("tAtsNm", ""), "rates": {}})
            ent["rates"][ymd] = rate
            all_dates.add(ymd)
    dates = sorted(all_dates)
    out = []
    skipped = 0
    for (_, _, _), ent in by_att.items():
        if banned(ent["name"] + ent["sido"] + ent["sggu"]):
            skipped += 1
            continue
        rates = [str(int(round(ent["rates"][d]))) if d in ent["rates"] else "" for d in dates]
        out.append([ent["name"], ent["sido"], ent["sggu"], ",".join(rates)])
    out.sort(key=lambda x: (x[1], x[2], x[0]))
    payload = {
        "source": "한국관광공사_관광지 집중률 방문자 추이 예측 정보 (data.go.kr 15128555)",
        "license": "이용허락범위 제한 없음 (공공데이터포털)",
        "note": "집중률(0~100)은 해당 관광지의 기준 대비 예상 혼잡도 지수입니다. 0에 가까울수록 한산합니다.",
        "fetched_at": now_iso(),
        "d0": dates[0] if dates else "",
        "dates": dates,
        "count": len(out),
        "skipped": skipped,
        "fields": ["name", "sido", "sggu", "rates"],
        "items": out,
    }
    (OUT / "crowd_forecast.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log(f"  crowd saved: {len(out)} attractions x {len(dates)} days (skipped {skipped})")
    return len(out), (dates[0] if dates else ""), (dates[-1] if dates else ""), len(dates)


# --------------------------------------------------------------------------- #
# 3. 공항 혼잡도 · 항공기 운항 (15159598 / 15148225 / 15161098 / 15158625)
# --------------------------------------------------------------------------- #
def fetch_airports():
    kac = []
    for path in ("v1", "v2"):
        payload = get_json(f"https://apis.data.go.kr/B551178/airport-congestion/{path}",
                           {"pageNo": 1, "numOfRows": 50, "type": "json"})
        for it in items_of(payload):
            kac.append({
                "code": it.get("IATA_APCD", ""), "time": it.get("PRC_HR", ""),
                "a": it.get("CGDR_A_LVL", ""), "b": it.get("CGDR_B_LVL", ""),
                "c": it.get("CGDR_C_LVL", ""), "all": it.get("CGDR_ALL_LVL", ""),
            })
    log(f"  kac congestion: {len(kac)} rows")

    def icn(url, extra=None):
        payload = get_json(url, {"pageNo": 1, "numOfRows": 50, "type": "json"})
        rows = []
        resp = (payload or {}).get("response", payload or {})
        body = resp.get("body", {}) if isinstance(resp, dict) else {}
        items = body.get("items", [])
        if isinstance(items, dict):
            items = items.get("item", [])
        if isinstance(items, dict):
            items = [items]
        for it in items or []:
            rows.append({
                "gate": it.get("gateId", ""), "terminal": it.get("terminalId", ""),
                "waitTime": it.get("waitTime", ""), "waitLength": it.get("waitLength", ""),
                "occurtime": it.get("occurtime", ""), "operatingTime": it.get("operatingTime", ""),
            })
        return rows

    icn_t1 = icn("https://apis.data.go.kr/B551177/statusOfDepartureCongestion/getDepartureCongestion")
    icn_t2 = icn("https://apis.data.go.kr/B551177/statusOfDepartureCongestionT2/getDepartureCongestionT2")
    log(f"  icn T1 gates: {len(icn_t1)} · T2 gates: {len(icn_t2)}")

    today = datetime.now(KST).strftime("%Y%m%d")
    fl_url = "https://apis.data.go.kr/B551178/flight-status/depart"
    flights = {}
    for code, name in [("GMP", "김포"), ("CJU", "제주"), ("PUS", "김해"), ("TAE", "대구"), ("CJJ", "청주")]:
        rows = []
        page = 1
        while page <= 12:
            payload = get_json(fl_url, {
                "pageNo": page, "numOfRows": 100, "searchday": today,
                "from_time": "0000", "to_time": "2359", "airport_code": code, "type": "json",
            }, timeout=45)
            got = items_of(payload)
            if not got:
                break
            rows.extend(got)
            if len(rows) >= total_of(payload):
                break
            page += 1
        delayed, cancelled = [], []
        items = []
        for r in rows:
            rmk = str(r.get("rmkKor", "") or "")
            rec = {
                "flightid": r.get("flightid", ""), "airline": r.get("airline", ""),
                "dep": r.get("depAirport", ""), "arr": r.get("arrAirport", ""),
                "line": r.get("line", ""), "sched": r.get("scheduledatetime", ""),
                "est": r.get("estimateddatetime", ""), "rmk": rmk,
            }
            items.append(rec)
            if "결항" in rmk:
                cancelled.append(rec)
            elif "지연" in rmk:
                delayed.append(rec)
        items.sort(key=lambda x: (x["sched"], x["flightid"]))
        flights[code] = {
            "name": name, "date": today, "total": len(items),
            "delayedCount": len(delayed), "cancelledCount": len(cancelled),
            "delayed": delayed[:40], "cancelled": cancelled[:40],
            "items": items[:400],
        }
        log(f"  flights {code}: {len(items)} total · delayed {len(delayed)} · cancelled {len(cancelled)}")

    payload = {
        "source": "한국공항공사_공항 혼잡도 정보_GW(15159598) · 인천국제공항공사_출국장 혼잡도 T1(15148225)/T2(15161098) · 한국공항공사_실시간 항공기 운항정보 조회_GW(15158625)",
        "license": "이용허락범위 제한 없음 (공공데이터포털)",
        "fetched_at": now_iso(),
        "kacCongestion": kac,
        "icnT1": icn_t1, "icnT2": icn_t2,
        "flights": {"date": today, "airports": flights},
    }
    (OUT / "airports.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(kac), len(icn_t1), len(icn_t2), sum(v["total"] for v in flights.values())


# --------------------------------------------------------------------------- #
# 4. 고속도로 휴게소 기준정보 (15076770 LINK → 파일데이터 15025446 대체)
# --------------------------------------------------------------------------- #
def fetch_rest_areas():
    csv_path = CACHE / "rest_areas.csv"
    if not csv_path.exists():
        log("  rest areas: scripts/.cache/rest_areas.csv 없음 — 건너뜀")
        return 0
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    cols = {
        "휴게소명": "name", "도로종류": "roadType", "도로노선번호": "routeNo", "도로노선명": "routeName",
        "도로노선방향": "dir", "위도": "lat", "경도": "lng", "휴게소종류": "kind",
        "휴게소운영시작시각": "openFrom", "휴게소운영종료시각": "openTo", "도로점용면적": "area",
        "주차면수": "parking", "경정비가능여부": "repair", "주유소유무": "gas", "LPG충전소유무": "lpg",
        "전기차충전소유무": "ev", "버스환승가능여부": "bus", "쉼터유무": "shelter", "화장실유무": "toilet",
        "약국유무": "pharmacy", "수유실유무": "nursing", "매점유무": "store", "음식점유무": "food",
        "기타편의시설": "etc", "휴게소대표음식명": "foodName", "휴게소전화번호": "tel",
        "데이터기준일자": "basisDate",
    }
    out = []
    skipped = 0
    basis = ""
    for r in rows:
        rec = {v: (r.get(k) or "").strip() for k, v in cols.items()}
        basis = max(basis, rec.get("basisDate", ""))
        if banned(" ".join(rec.values())):
            skipped += 1
            continue
        out.append(rec)
    out.sort(key=lambda x: (x["routeName"], x["routeNo"], x["name"]))
    payload = {
        "source": "한국도로공사_휴게소정보 (data.go.kr 파일데이터 15025446 · 전국휴게소정보표준데이터)",
        "license": "이용허락범위 제한 없음 (공공데이터포털)",
        "note": "data.go.kr 15076770(고속도로 휴게소 기준정보 현황)은 외부 LINK형(data.ex.co.kr 별도 인증키 필요)이라, 같은 기관의 공개 파일데이터로 대체했습니다.",
        "fetched_at": now_iso(),
        "basisDate": basis,
        "count": len(out),
        "skipped": skipped,
        "items": out,
    }
    (OUT / "rest_areas.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log(f"  rest areas saved: {len(out)} (skipped {skipped}, basis {basis})")
    return len(out)


def now_iso() -> str:
    return datetime.now(KST).strftime("%Y-%m-%dT%H:%M:%S+09:00")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    only = set(sys.argv[1:])
    meta: dict = {}
    if (OUT / "_meta.json").exists():
        try:
            meta = json.loads((OUT / "_meta.json").read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            meta = {}
    apis = {a["id"]: a for a in meta.get("apis", [])}

    log(f"[{now_iso()}] fetch_travel_data start")
    if not only or "camping" in only:
        log("- 고캠핑 15101933")
        n = fetch_camping()
        apis["15101933"] = {"id": "15101933", "name": "한국관광공사_고캠핑 정보 조회서비스_GW", "status": "승인(개발 자동승인)", "count": n, "file": "camping.json"}
    if not only or "crowd" in only:
        log("- 관광지 집중률 예측 15128555")
        n, d0, d1, nd = fetch_crowd_forecast()
        apis["15128555"] = {"id": "15128555", "name": "한국관광공사_관광지 집중률 방문자 추이 예측 정보", "status": "승인(개발 자동승인)", "count": n, "days": nd, "from": d0, "to": d1, "file": "crowd_forecast.json"}
    if not only or "airports" in only:
        log("- 공항 혼잡도·운항 (15159598/15148225/15161098/15158625)")
        nk, n1, n2, nf = fetch_airports()
        for pid, nm, cnt in [
            ("15159598", "한국공항공사_공항 혼잡도 정보_GW", nk),
            ("15148225", "인천국제공항공사_출국장 혼잡도 조회 (T1)", n1),
            ("15161098", "인천국제공항공사_출국장 혼잡도_제2여객터미널 조회 (T2)", n2),
            ("15158625", "한국공항공사_실시간 항공기 운항정보 조회_GW", nf),
        ]:
            apis[pid] = {"id": pid, "name": nm, "status": "승인(개발 자동승인)", "count": cnt, "file": "airports.json"}
    if not only or "rest" in only:
        log("- 휴게소 (파일데이터 15025446)")
        n = fetch_rest_areas()
        apis["15025446"] = {"id": "15025446", "name": "한국도로공사_휴게소정보 (파일데이터)", "status": "파일데이터(로그인 없이 다운로드)", "count": n, "file": "rest_areas.json"}
        apis["15076770"] = {"id": "15076770", "name": "한국도로공사_고속도로 휴게소 기준정보 현황", "status": "LINK형(외부 data.ex.co.kr 별도 인증키 필요 — 포털 활용신청 대상 아님)", "count": 0, "file": ""}

    meta = {"fetched_at": now_iso(), "apis": [apis[k] for k in sorted(apis)]}
    (OUT / "_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"[{now_iso()}] done → {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
