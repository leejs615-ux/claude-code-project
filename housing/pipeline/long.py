"""data/long.json 만들기: 월간 아파트 매매·전세 지수(2003-11~)와 KB 연간 지수(1986~).

사용: python3 pipeline/long.py <매매 parquet> <전세 parquet> <KB data.csv> <자료 폴더>   (pandas, pyarrow 필요)
  매매 parquet  huggingface.co/datasets/kapanet-dev/rone-stats 의 data/A_2024_00045/current.parquet
  전세 parquet  같은 곳의 data/A_2024_00050/current.parquet
  KB data.csv   github.com/DesignFlex9/kb-apt-30y 의 data.csv
매주 돌릴 필요는 없다. 마지막 달 뒤는 화면이 weekly.json 으로 이어 붙인다.

long.json  첫 줄 {"from":"200311","to":"202610","kb":{...}}, 다음 줄부터 [코드, 매매 시작 달 번호, [지수×100...], 전세 시작 달 번호, [지수×100...]]
"""
import csv, json, os, sys


def region(full):
    """'경기>경부2권>수원시>장안구' → '경기 수원 장안구'. 권역이나 지방 묶음이면 빈 글"""
    p = full.split(">")
    if p[0] == "전남광주" and len(p) > 1:
        p = p[1:]
    rest = [x for x in p[1:] if not x.endswith("권") and x not in ("강남지역", "강북지역")]
    if len(p) > 1 and not rest:
        return ""
    if len(rest) == 2:
        rest = [rest[0][:-1], rest[1]]
    return " ".join([p[0]] + rest)


def main(sale, rent, kb, out):
    import pandas as pd
    names = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "names.json"), encoding="utf-8"))
    codes = json.load(open(f"{out}/weekly.json", encoding="utf-8"))[0]["codes"]
    got = []
    for f in (sale, rent):
        d = pd.read_parquet(f)
        d = d[d.value.notna() & d.cls_fullnm.notna()]
        t = {}
        for n, m, v in zip(d.cls_fullnm, d.period_raw.astype(str), d.value):
            t.setdefault(region(str(n)), {})[m] = float(v)
        got.append(t)
    lo, hi = min(got[0]["전국"]), max(got[0]["전국"])
    no = lambda m: (int(m[:4]) - int(lo[:4])) * 12 + int(m[4:]) - int(lo[4:])
    rows = []
    for c in codes:
        row = [c]
        for t in got:
            s = t.get(names[c]) or {}
            a = {no(m): round(v * 100) for m, v in s.items()}
            assert not a or len(a) == max(a) - min(a) + 1, f"빈 달이 있습니다: {names[c]}"
            row += [min(a), [a[i] for i in sorted(a)]] if a else [0, []]
        if row[2]:
            rows.append(row)
    table = list(csv.reader(open(kb, encoding="utf-8-sig")))
    col = {n: table[0].index(n) for n in ("전국", "서울", "강남11구", "강북14구", "인천")}
    years = [r for r in table[1:] if r and r[0].isdigit()]
    k = {"from": int(years[0][0]), "last": "202610", "v": {n: [round(float(r[i]), 3) for r in years] for n, i in col.items()}}
    text = "[\n" + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in [{"from": lo, "to": hi, "kb": k}, *rows]) + "\n]\n"
    open(f"{out}/long.json", "w", encoding="utf-8").write(text)
    print(f"지역 {len(rows)}곳, {lo}~{hi}, 없는 지역 {[names[c] for c in codes if c not in {r[0] for r in rows}]}")


if __name__ == "__main__":
    main(*sys.argv[1:5])
