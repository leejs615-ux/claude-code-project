"""새 부동산 대책을 events.json 에 더한다. 고르는 일은 사람이나 Claude 가 하고, 여기서는 형식과 겹침을 막는다.

python3 pipeline/add_policy.py <events.json> <new.json>
  new.json  [[날짜, 이름, 강화|완화|공급|임대차, 이름표 우선순위 0~2, 내용, 원문 주소], ...]
            새 대책이 없으면 [] 를 넣는다. 그러면 확인한 날짜(asof)만 바뀐다.
끝 코드: 0 씀 / 4 거부(파일을 바꾸지 않음)

이미 있는 대책은 고치거나 지우지 않는다. 하나라도 규칙에 어긋나면 아무것도 넣지 않는다.
"""
import datetime as dt
import json
import re
import sys
from urllib.parse import parse_qs, urlparse

from update import KST, Stop, events_text

KINDS = ("강화", "완화", "공급", "임대차")
OFFICIAL = {"korea.kr", "molit.go.kr", "fsc.go.kr"}     # 원문으로 인정하는 곳(정책브리핑, 국토교통부, 금융위원회)
DAYS = 35           # 이보다 오래된 발표는 저절로 넣지 않는다
MOST = 2            # 한 번에 넣는 최대 건수. 지금까지 한 해 3~7건이었다
SAME_NAME = 60      # 같은 이름은 이 날짜 안에 다시 나오면 겹친 것으로 본다


def host(url):
    return re.sub(r"^(www|m)\.", "", urlparse(url).hostname or "")


def doc_id(url):
    """같은 글을 다른 주소로 적어도 같은 값이 나오게 한다"""
    q = parse_qs(urlparse(url).query)
    return host(url), (q.get("newsId") or q.get("id") or [urlparse(url).path.rstrip("/")])[0]


def problem(x, have, today):
    """넣으면 안 되는 까닭. 없으면 None"""
    if not (isinstance(x, list) and len(x) == 6 and all(isinstance(x[i], str) for i in (0, 1, 2, 4, 5))):
        return "여섯 칸 [날짜, 이름, 구분, 우선순위, 내용, 주소]이 아님"
    d, name, kind, top, text, url = x
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", d):
        return "날짜 모양이 다름"
    try:
        day = dt.date.fromisoformat(d)
    except ValueError:
        return "없는 날짜"
    if not today - dt.timedelta(DAYS) <= day <= today:
        return f"날짜가 최근 {DAYS}일 안이 아님"
    if kind not in KINDS or type(top) is not int or top not in (0, 1, 2):
        return "구분이나 우선순위가 다름"
    if not 2 <= len(name) <= 14 or not 10 <= len(text) <= 90 or re.search(r"[<>\n\r\t]", name + text) or name != name.strip() or text != text.strip():
        return "이름은 2~14자, 내용은 10~90자의 한 줄이어야 함"
    if urlparse(url).scheme != "https" or host(url) not in OFFICIAL or re.search(r"[\s<>\"']", url):
        return "정부 원문 주소가 아님"
    for h in have:
        if h[0] == d:
            return f"같은 날 대책이 이미 있음: {h[1]}"
        if doc_id(h[5]) == doc_id(url):
            return f"같은 원문이 이미 있음: {h[1]}"
        if h[1] == name and abs((dt.date.fromisoformat(h[0]) - day).days) <= SAME_NAME:
            return f"같은 이름이 이미 있음: {h[0]}"
    return None


def add(ev, new, today):
    """새 대책을 더한 events 와 더한 것. 원래 값은 바꾸지 않는다"""
    if not isinstance(new, list) or len(new) > MOST:
        raise Stop(f"한 번에 {MOST}건까지만 넣는다")
    have = list(ev["policies"])
    for x in new:
        why = problem(x, have, today)
        if why:
            raise Stop(f"{x[1] if isinstance(x, list) and len(x) > 1 else x}: {why}")
        have.append(x)
    return {**ev, "asof": today.isoformat(), "policies": sorted(have, key=lambda x: x[0])}


def main(path, new):
    ev = json.load(open(path, encoding="utf-8"))
    new = json.load(open(new, encoding="utf-8"))
    out = add(ev, new, dt.datetime.now(KST).date())
    text = events_text(out)
    if json.loads(text) != out or [x for x in out["policies"] if x not in new] != ev["policies"]:
        raise Stop("기존 내용이 바뀜")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"더한 대책 {len(new)}건{''.join(' | ' + x[0] + ' ' + x[1] for x in new)} | 모두 {len(out['policies'])}건 | {out['asof']}까지 확인")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1], sys.argv[2]))
    except (Stop, ValueError) as e:
        print("거부:", e)
        sys.exit(4)
