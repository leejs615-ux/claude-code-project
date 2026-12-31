"""지역별 집값 주간 비교: 누적 자료 갱신.

사용: python3 pipeline/update.py <페이지 자료 폴더> <원본 저장소 폴더(없으면 받음)> [--again]
  --again 은 새 주차가 없어도 다시 계산해 쓴다(지역이나 금액 기준을 바꿨을 때).
  자료 폴더에 weekly.json, meta.json 이 있으면 이어 쌓고, 없으면 처음부터 만든다.
끝 코드: 0 새로 쓸 것이 있음 / 3 새 주차가 없음 / 4 점검에서 멈춤(파일을 바꾸지 않음)

weekly.json  첫 줄 {"codes":[...]}, 다음 줄부터 한 주에 한 줄 ["YYYY-MM-DD",[매매 지수...],[전세 지수...]]
prices.json  첫 줄 {"months":[...]}, 다음 줄부터 지역 하나에 한 줄
             [코드, 25평 중위(만원), 건수, 34평 중위, 건수, 39평 중위, 건수, 42평 중위, 건수, 평당가 중위(만원), 전체 건수] (달마다 배열)
meta.json    확인 시각, 과거 값이 수정된 내역, 점검 결과
events.json  기준금리와 부동산 대책. 금리 변화만 여기서 더한다. 대책은 add_policy.py 로 넣는다. 없으면 건너뛴다.
long.json    2003년부터의 월간 지수(long.py 로 만든다). 여기서는 건드리지 않는다.
"""
import calendar, collections, datetime as dt, json, os, statistics, subprocess, sys, urllib.request

REPO = "https://github.com/whitecoffee86/market-radar"
CHECK = "https://raw.githubusercontent.com/marine26k-sys/korea-apartment-public-data/HEAD/data/reb-weekly-index.json"
KST = dt.timezone(dt.timedelta(hours=9))
MAX_WEEK = 5.0      # 한 주 변동률이 이보다 크면 멈춘다(2023년 이후 실제 최대 3.05%)
MAX_REVISED = 0.5   # 이미 쌓은 값이 이보다 크게(%) 바뀌면 멈춘다
TOL = 0.0025        # 소수 셋째 자리 반올림 두 번까지는 같은 값으로 본다
# 평형 이름은 공급면적, 실거래 자료는 전용면적이다. 2024~2026년 분양 공고 5,004개 주택형의 두 면적으로 대응을 정했다.
# (이름, 전용 이상, 전용 미만, 합칠 달 수, 최소 건수). 39·42평은 거래가 드물어 1년을 합친다.
SIZES = [("25", 59, 61, 3, 10), ("34", 83, 86, 3, 10), ("39", 96, 102, 12, 5), ("42", 102, 110, 12, 5)]
RATIO = [(39, 1.407), (49, 1.41), (59, 1.372), (74, 1.35), (84, 1.322), (101, 1.305), (115, 1.29), (135, 1.275)]  # 공급 ÷ 전용
# 시군구보다 잘게 나눠 보는 곳: 코드 → 대조용 저장소의 (시도, 이름). 매매지수만 있다.
EXTRA = {"31249": ("경기", "화성 동탄구")}
DONGTAN = {"반송동", "석우동", "목동", "산척동", "송동", "신동", "여울동", "영천동", "장지동", "청계동", "오산동", "방교동", "금곡동", "중동"}


class Stop(Exception):
    pass


def decode(a, n):
    """[첫 주 번호, 첫 값×1000, 차이...] → 주마다 값(없으면 None)"""
    i, v, *rest = a
    out = [None] * i + [v / 1000]
    for x in rest:
        if x is None:
            out.append(None)
        else:
            v += x
            out.append(v / 1000)
    if len(out) > n:
        raise Stop("원본의 주 수와 값 수가 다릅니다")
    return out + [None] * (n - len(out))


def supply(area):
    """전용면적(㎡) → 공급면적 추정(평)"""
    a = min(max(area, RATIO[0][0]), RATIO[-1][0])
    for (x0, y0), (x1, y1) in zip(RATIO, RATIO[1:]):
        if a <= x1:
            return area * (y0 + (y1 - y0) * (a - x0) / (x1 - x0)) / 3.3058


def in_dongtan(ap):
    """화성시 단지 [번호, 이름, 법정동, 지번, 준공, 도로명] 이 동탄구인가. 능동은 병점구와 나뉘어 도로명으로 가른다."""
    code = ap[0].split("-")[0]
    if code != "41590":                                      # 구가 나뉜 뒤의 코드가 있으면 그대로 따른다
        return code == "41597"
    return ap[2] in DONGTAN or (ap[2] == "능동" and ap[5].startswith("동탄"))


def add_extra(codes, src, doc):
    """대조용 저장소에만 있는 구의 매매지수를 붙인다. 없으면 빈 값(전에 쌓은 값은 merge 가 지킨다)."""
    for c, (sido, name) in EXTRA.items():
        x = next((x for x in (doc or {"regions": []})["regions"] if x["province"] == sido and x["name"] == name), None)
        v = {p["date"][:10]: p["index"] for p in x["weekly"]} if x else {}
        codes = codes + [c]
        for w in src:
            src[w][0].append(round(v[w], 3) if w in v else None)
            src[w][1].append(None)
    return codes, src


def from_source(r):
    """rone.json → (codes, {주: (매매, 전세)})"""
    codes = sorted(r["sale"])
    n = len(r["weeks"])
    s = {c: decode(r["sale"][c], n) for c in codes}
    j = {c: decode(r["rent"][c], n) if c in r["rent"] else [None] * n for c in codes}
    return codes, {w: ([s[c][i] for c in codes], [j[c][i] for c in codes]) for i, w in enumerate(r["weeks"])}


def merge(codes, rows, scodes, src):
    """쌓아 둔 rows 뒤에 새 주를 붙인다. 지수 기준이 바뀌면 옛 기준으로 환산하고, 과거 수정은 반영하고 센다.
    반환: (codes, rows, 새 주 목록, 수정 내역 or None)"""
    gone = [c for c in codes if c not in scodes]
    if len(gone) > 5:
        raise Stop(f"지역 {len(gone)}곳이 원본에서 사라졌습니다")
    new_codes = codes + [c for c in scodes if c not in codes]
    at = {c: i for i, c in enumerate(scodes)}
    get = lambda w, k, c: src[w][k][at[c]] if c in at else None
    rows = {w: tuple(list(v) + [None] * (len(new_codes) - len(codes)) for v in vv) for w, vv in rows.items()}
    both = [w for w in rows if w in src]
    if rows and not both:
        raise Stop("쌓아 둔 주와 원본이 겹치지 않습니다")
    revised, biggest, seen, weeks_changed = 0, 0.0, 0, set()
    scale = {}
    for k in (0, 1):
        for i, c in enumerate(new_codes):
            pairs = [(w, rows[w][k][i], get(w, k, c)) for w in both]
            pairs = [p for p in pairs if p[1] and p[2]]
            f = statistics.median(a / b for _, a, b in pairs) if pairs else 1.0
            if all(abs(a - b) <= TOL for _, a, b in pairs) or abs(f - 1) * 100 <= TOL:
                f = 1.0
            scale[k, c] = f
            for w, a, b in pairs:
                seen += 1
                if abs(a - b * f) > TOL * max(1, f):
                    revised += 1
                    weeks_changed.add(w)
                    biggest = max(biggest, abs(b * f / a - 1) * 100)
                    rows[w][k][i] = round(b * f, 3)
            for w in both:                                   # 전에 비어 있던 값이 채워진 경우
                b = get(w, k, c)
                if rows[w][k][i] is None and b:
                    rows[w][k][i] = round(b * f, 3)
    if biggest > MAX_REVISED:
        raise Stop(f"이미 쌓은 값이 최대 {biggest:.2f}% 바뀌었습니다({revised}개)")
    last = max(rows) if rows else ""
    fresh = sorted(w for w in src if w > last)
    for w in fresh:
        rows[w] = tuple([None if (b := get(w, k, c)) is None else round(b * scale[k, c], 3) for c in new_codes] for k in (0, 1))
    note = {"regions_values": revised, "weeks": len(weeks_changed), "from": min(weeks_changed), "to": max(weeks_changed),
            "max_pct": round(biggest, 3)} if revised else None
    return new_codes, dict(sorted(rows.items())), fresh, note


def filled(old_codes, old, codes, rows):
    """쌓아 둔 마지막 주에서 비어 있다가 이번에 채워진 지역(늦게 올라온 동탄구 등)"""
    if not old:
        return []
    w = max(old)
    return [c for i, c in enumerate(codes) for k in (0, 1) if rows[w][k][i] is not None and (c not in old_codes or old[w][k][old_codes.index(c)] is None)]


def inspect(codes, rows, fresh, today):
    ws = list(rows)
    for a, b in zip(ws, ws[1:]):
        gap = (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days
        if b in fresh and (gap % 7 or gap > 21):
            raise Stop(f"주 간격이 이상합니다: {a} → {b}")
    for w in fresh:
        if dt.date.fromisoformat(w) > today:
            raise Stop(f"미래 날짜입니다: {w}")
        p = ws[ws.index(w) - 1] if ws.index(w) else None
        for k, name in enumerate(("매매", "전세")):
            have = [v for v in rows[w][k] if v is not None]
            if len(have) < 0.95 * len(codes):
                raise Stop(f"{w} {name} 값이 {len(have)}곳뿐입니다")
            if p:
                for c, a, b in zip(codes, rows[p][k], rows[w][k]):
                    if a and b and abs(b / a - 1) * 100 > MAX_WEEK:
                        raise Stop(f"{w} {name} {c} 변동률 {100 * (b / a - 1):.2f}%")


def cross_check(doc, r, names):
    """다른 저장소가 따로 받은 같은 지수와 마지막 주 매매를 비교 → (비교한 지역 수, 다른 지역 수) 또는 None"""
    w = r["weeks"][-1]
    mine = {}
    for c, a in r["sale"].items():
        mine[names.get(c)] = decode(a, len(r["weeks"]))[-1]
    n = bad = 0
    for x in doc["regions"]:
        key = x["province"] if x["name"] == x["province"] else x["province"] + " " + x["name"]
        v = next((p["index"] for p in reversed(x["weekly"]) if p["date"][:10] == w), None)
        m = mine.get(key)
        if v is None or m is None:
            continue
        n += 1
        bad += abs(v - m) > 0.0011
    return (n, bad) if n else None


def settled(months, asof):
    """실거래 신고 기한(계약 뒤 30일)이 모두 지난 달만"""
    out = []
    for m in months:
        y, mm = int(m[:4]), int(m[4:])
        if dt.date(y, mm, calendar.monthrange(y, mm)[1]) + dt.timedelta(days=30) < asof:
            out.append(m)
    return out


def rolling(by, months, span=3, floor=10):
    """달마다 직전 span 개월을 합친 중위값과 건수"""
    med, cnt = [], []
    for i in range(len(months)):
        v = [x for m in months[max(0, i - span + 1):i + 1] for x in by.get(m, ())]
        cnt.append(len(v))
        med.append(round(statistics.median(v)) if len(v) >= floor and i >= span - 1 else None)
    return med, cnt


def prices(folder, asof):
    got, months = {}, set()                                  # got[지역][평형 또는 "py"][달] = [값...]
    for geo in sorted(os.listdir(folder)):
        for f in sorted(os.listdir(f"{folder}/{geo}")):
            d = json.load(open(f"{folder}/{geo}/{f}", encoding="utf-8"))
            dt_ = {i for i, a in enumerate(d["apts"]) if in_dongtan(a)} if geo == "31240" else ()
            for ap, md, area, floor, won, flag in d["rows"]:
                if flag & 3:                                 # 1 해제, 2 직거래
                    continue
                m = f"{d['year']}{md // 100:02d}"
                months.add(m)
                put = [("py", won / supply(area))] + [(n, won) for n, lo, hi, *_ in SIZES if lo <= area < hi]
                for code in ("00", geo[:2], geo) + (("31249",) if ap in dt_ else ()):
                    g = got.setdefault(code, {})
                    for k, v in put:
                        g.setdefault(k, collections.defaultdict(list))[m].append(v)
    months = settled(sorted(months), asof)
    out = []
    for c in sorted(got):
        row = [c]
        for n, lo, hi, span, floor in SIZES:
            row += rolling(got[c].get(n, {}), months, span, floor)
        out.append(row + [*rolling(got[c]["py"], months)])
    return months, out


def add_rates(ev, r):
    """market-radar 의 rates.json(달마다의 기준금리)에서 새로 바뀐 금리를 events 에 더한다 → 더한 것"""
    new = []
    for m, v in zip(r["months"], r["m"]["base"]):
        if v is None or m <= ev["rate_month"]:
            continue
        old = ev["rates"][-1][1]
        if abs(v * 4 - round(v * 4)) > 1e-6 or abs(v - old) > 1 or v <= 0:
            print(f"기준금리 {m} 값 {v}이 이상해 건너뜀")
            break
        if v != old:
            new.append([next((d for d in ev["meetings"] if d.replace("-", "").startswith(m)), f"{m[:4]}-{m[4:]}"), v])
            ev["rates"].append(new[-1])
        ev["rate_month"] = m
    return new


def events_text(ev):
    j = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    block = lambda k: f'"{k}":[\n' + ",\n".join(map(j, ev[k])) + "\n]"
    return "{\n" + ",\n".join([f'"{k}":{j(ev[k])}' for k in ("asof", "rate_month", "meetings")] + [block("rates"), block("policies")]) + "\n}\n"


def lines(head, rows):
    return "[\n" + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in [head, *rows]) + "\n]\n"


def main(data, repo, again=False):
    now = dt.datetime.now(KST)
    if not os.path.isdir(repo):
        run = lambda *a, cwd=None: subprocess.run(a, cwd=cwd, check=True, timeout=300)
        run("git", "clone", "-q", "--depth", "1", "--branch", "data", "--filter=blob:none", "--no-checkout", REPO, repo)
        run("git", "sparse-checkout", "set", "--no-cone", "/trades/", "/rone.json", "/rates.json", "/trades_meta.json", cwd=repo)
        run("git", "checkout", "-q", "data", cwd=repo)
    r = json.load(open(f"{repo}/rone.json", encoding="utf-8"))
    scodes, src = from_source(r)
    doc = None
    try:
        with urllib.request.urlopen(CHECK, timeout=60) as f:
            doc = json.load(f)
    except OSError as e:
        print("대조용 자료를 받지 못함:", type(e).__name__)
    scodes, src = add_extra(scodes, src, doc)
    codes, rows, meta = [], {}, {"revisions": []}
    if os.path.exists(f"{data}/weekly.json"):
        meta = json.load(open(f"{data}/meta.json", encoding="utf-8"))
        head, *body = json.load(open(f"{data}/weekly.json", encoding="utf-8"))
        codes, rows = head["codes"], {w: (s, j) for w, s, j in body}
    before, old_codes, old = len(rows), codes, {w: tuple(list(v) for v in vv) for w, vv in rows.items()}
    codes, rows, fresh, note = merge(codes, rows, scodes, src)
    late = filled(old_codes, old, codes, rows)
    if not fresh and not late and not again:
        print("새 주차 없음. 마지막 주:", max(rows))
        return 3
    inspect(codes, rows, fresh, now.date())
    names = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "names.json"), encoding="utf-8"))
    chk = cross_check(doc, r, names) if doc else None
    if chk and chk[1] > 2:
        raise Stop(f"다른 출처와 {chk[0]}곳 중 {chk[1]}곳의 값이 다릅니다")
    asof = dt.date.fromisoformat(json.load(open(f"{repo}/trades_meta.json"))["asof"][:10])
    months, pr = prices(f"{repo}/trades", asof)
    if len(pr) < 240 or not months:
        raise Stop(f"실거래 지역이 {len(pr)}곳뿐입니다")
    if note:
        meta["revisions"].append({"found": now.date().isoformat(), **note})
    meta.update(updated=now.strftime("%Y-%m-%d %H:%M"), first=min(rows), last=max(rows), weeks=len(rows),
                price_month=months[-1], checked=chk and {"week": r["weeks"][-1], "regions": chk[0], "different": chk[1]})
    if len(rows) != before + len(fresh):
        raise Stop("쌓인 주 수가 맞지 않습니다")
    out = {"weekly.json": lines({"codes": codes}, [[w, *v] for w, v in rows.items()]),
           "prices.json": lines({"months": months, "sizes": SIZES}, pr),
           "meta.json": json.dumps(meta, ensure_ascii=False, indent=1) + "\n"}
    raised = None
    if os.path.exists(f"{data}/events.json") and os.path.exists(f"{repo}/rates.json"):
        ev = json.load(open(f"{data}/events.json", encoding="utf-8"))
        raised = add_rates(ev, json.load(open(f"{repo}/rates.json", encoding="utf-8")))
        out["events.json"] = events_text(ev)
    for f, t in out.items():
        json.loads(t)
        open(f"{data}/{f}", "w", encoding="utf-8").write(t)
    print(f"추가한 주: {', '.join(fresh) if len(fresh) < 5 else str(len(fresh)) + '주'} | 누적 {len(rows)}주 | 지역 {len(codes)}곳 | "
          f"실거래 {months[-1]}까지 | 대조 {chk} | 과거 수정 {note} | 기준금리 {'확인 못 함' if raised is None else raised or '변화 없음'} | "
          f"늦게 채운 지역 {late or '없음'} | 이번 주 값이 없는 지역 {[c for c in EXTRA if rows[max(rows)][0][codes.index(c)] is None] or '없음'}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1], sys.argv[2], "--again" in sys.argv))
    except Stop as e:
        print("멈춤:", e)
        sys.exit(4)
