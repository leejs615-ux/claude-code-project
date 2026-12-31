"""정부 발표를 읽는다. 새 부동산 대책을 찾을 때 쓴다.

python3 pipeline/read_gov.py list [며칠=21] [끝 날짜=오늘]  국토교통부·재정경제부·금융위원회 보도자료와 정책뉴스 가운데 집과 관련된 것
python3 pipeline/read_gov.py view <원문 주소>   보도자료 하나의 본문과 첨부 문서(hwpx)
끝 코드: 0 읽음 / 6 사이트에 연결하지 못함(목록이 완전하지 않으면 이쪽)

이 사이트들은 해외에서 연결이 자주 끊긴다. 그래서 한 번 연결되면 그 연결로 끝까지 읽는다.
"""
import datetime as dt
import gzip
import html
import http.client
import io
import os
import re
import sys
import time
import zipfile
from urllib.parse import urlencode, urljoin, urlparse

KST = dt.timezone(dt.timedelta(hours=9))
DEPTS = {"국토교통부": ("A", "A00006"), "재정경제부": ("A", "A00041"), "금융위원회": ("C", "C00003")}
HOSTS = {"www.korea.kr", "www.fsc.go.kr", "www.molit.go.kr"}
WORDS = re.compile(r"주택|부동산|아파트|규제지역|조정대상|투기과열|토지거래|주담대|담보대출|전세|월세|임대|가계대출|가계부채|DSR|LTV|재건축|재개발|정비사업|분양|청약|종부세|종합부동산|양도세|양도소득|취득세|공시가격|세제|세법|택지|신도시")
TRIES = 7
PAGES = 12
NEWS = ("부동산", "주택", "전월세", "대출", "세법")      # 정책뉴스는 이 말로 찾는다. 부처를 넘는 발표가 여기에 올라온다
END = re.compile(r"“이 자료는|저작권정책\s*담당자안내|이전다음기사")


class Site:
    """한 사이트로 가는 연결 하나. 끊기면 다시 잇는다"""

    def __init__(self, host):
        if host not in HOSTS:
            raise ValueError("읽을 수 있는 사이트가 아님: " + host)
        self.host, self.c = host, None

    def open(self):
        p = urlparse(os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or "")
        self.c = Tunnel(p.hostname, p.port, self.host) if p.hostname else http.client.HTTPSConnection(self.host, timeout=20)
        self.c.connect()

    def get(self, path):
        for k in range(TRIES):
            try:
                if self.c is None:
                    self.open()
                self.c.request("GET", path, headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip", "Accept-Language": "ko"})
                r = self.c.getresponse()
                b = r.read()
                if r.status != 200:
                    raise ConnectionError(f"응답 {r.status}")
                return gzip.decompress(b) if r.getheader("Content-Encoding") == "gzip" else b
            except (OSError, http.client.HTTPException) as e:
                why = e
                if self.c:
                    self.c.close()
                self.c = None
                time.sleep(1)
        raise ConnectionError(f"{self.host} 연결 실패({TRIES}번): {type(why).__name__} {why}")


class Tunnel(http.client.HTTPSConnection):
    """http 프록시를 거쳐 https 사이트에 잇는다"""

    def __init__(self, proxy, port, host):
        super().__init__(proxy, port, timeout=20)
        self.set_tunnel(host, 443)


def plain(t):
    t = re.sub(r"<!--.*?-->|<script.*?</script>|<style.*?</style>", " ", t, flags=re.S)
    t = re.sub(r"<(?:br|/p|/div|/li|/tr|/h\d)[^>]*>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t)).replace("\xa0", " ")
    return "\n".join(x for x in (re.sub(r"[ \t\r\f\v]+", " ", x).strip() for x in t.split("\n")) if x)


def items(page):
    """목록 화면 → [(날짜, 제목, 요약, 주소)]. 옆에 붙은 인기 기사(제목 칸이 없음)는 뺀다"""
    out = []
    for li in re.findall(r'<li>\s*(<a href="[^"]*(?:pressRelease|policyNews)View\.do\?newsId=\d+.*?)</li>', page, re.S):
        path = re.search(r'href="[^"]*?(/\w+/\w+View\.do\?newsId=\d+)', li)
        if not path or "<strong>" not in li:
            continue
        d = re.findall(r"(20\d\d)[.\-](\d\d)[.\-](\d\d)", plain(re.sub(r'<span class="lead">.*?</span>', "", li, flags=re.S)))
        t, lead = re.search(r"<strong>(.*?)</strong>", li, re.S), re.search(r'<span class="lead">(.*?)</span>', li, re.S)
        out.append(("-".join(d[-1]) if d else "", plain(t[1]).replace("\n", " ") if t else "", plain(lead[1]).replace("\n", " ") if lead else "",
                    "https://www.korea.kr" + path[1]))
    return out


def listing(days, end=None):
    site, end = Site("www.korea.kr"), end or dt.datetime.now(KST).date()
    start = end - dt.timedelta(days)
    ask = [(n, "/briefing/pressReleaseList.do", {"repCodeType": k, "repCode": c}) for n, (k, c) in DEPTS.items()] + [(f"정책뉴스 '{w}'", "/news/policyNewsList.do", {"srchWord": w}) for w in NEWS]
    shown = set()
    for name, path, more in ask:
        seen = {}
        for p in range(1, PAGES + 1):
            q = urlencode({"pageIndex": p, "startDate": start, "endDate": end, "srchWord": "", "period": "direct", **more})
            got = [x for x in items(site.get(path + "?" + q).decode("utf-8", "replace")) if x[3] not in seen]
            seen.update((x[3], x) for x in got if start.isoformat() <= x[0] <= end.isoformat())
            if not got or min(x[0] for x in got) < start.isoformat():
                break
        else:
            print(f"주의: {name} 발표가 많아 {min(x[0] for x in seen.values())}까지만 읽음")
        hit = [x for x in seen.values() if WORDS.search(x[1] + " " + x[2][:300]) and x[3] not in shown]
        shown.update(x[3] for x in hit)
        print(f"## {name} {start}~{end}: 모두 {len(seen)}건, 집과 관련된 것 {len(hit)}건")
        for d, t, _, u in hit:
            print(d, "|", t, "|", u)


def hwpx(b):
    z = zipfile.ZipFile(io.BytesIO(b))
    if sum(i.file_size for i in z.infolist()) > 200_000_000:
        raise ValueError("첨부가 너무 큼")
    out = []
    for n in sorted(n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n)):
        t = re.sub(r"</hp:(?:p|tc)>", "\n", z.read(n).decode("utf-8", "replace"))
        out.append(plain("".join(re.findall(r"<hp:t(?: [^>]*)?>.*?</hp:t>|\n", t, re.S))))
    return "\n".join(out)


def trim(body):
    """본문 앞뒤의 화면 단추 글을 뺀다"""
    e = END.search(body)
    return re.sub(r"\n본문 ?듣기.*?\n목록(?=\n|$)", "", body[:e.start()] if e else body, count=1, flags=re.S).strip()


def view(url, most=30000):
    u = urlparse(url)
    site = Site(u.hostname or "")
    t = site.get(u.path + ("?" + u.query if u.query else "")).decode("utf-8", "replace")
    title = re.search(r"<title>(.*?)</title>", t, re.S)
    print("제목:", plain(title[1]) if title else "")
    i = max(t.find('class="article_head"'), t.find('class="board-view-wrap"'), 0)
    body = plain(t[t.find(">", i) + 1:])
    print(trim(body)[:most])
    for a, name in re.findall(r'href="([^"]*(?:download|getFile|fileDown)[^"]*)"[^>]*>(.*?)</a>', t, re.S):
        if "hwpx" in plain(name) or "hwpx" in t[max(t.find(a) - 400, 0):t.find(a) + 50]:
            print("\n## 첨부 문서")
            print(hwpx(site.get(re.sub(r"^https?://[^/]+", "", urljoin(url, html.unescape(a)))))[:most])
            break


if __name__ == "__main__":
    try:
        listing(int(sys.argv[2]) if len(sys.argv) > 2 else 21, dt.date.fromisoformat(sys.argv[3]) if len(sys.argv) > 3 else None) if sys.argv[1] == "list" else view(sys.argv[2])
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        print("읽지 못함:", e)
        sys.exit(6)
