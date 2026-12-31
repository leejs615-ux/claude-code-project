import contextlib, datetime as dt, io, os, unittest, zipfile
import read_gov as g

LI = '<li>\n <a href="/briefing/{v}.do?newsId={n}&amp;pageIndex=1&amp;startDate=2026-12-01"><span class="text"><strong>{t}</strong><span class="lead">2020.01.01 {l}</span><span class="source"><span>{d}</span><span>국토교통부</span></span></span></a></li>'
one = lambda n, t, l, d, v="pressReleaseView": LI.format(n=n, t=t, l=l, d=d, v=v)


class T(unittest.TestCase):
    def test_items(self):
        p = one(1, "규제지역 &middot; 지정", "요약", "2026.12.18") + '<li><a href="/news/policyNewsView.do?newsId=9&amp;x=1"><span>인기 기사</span></a></li>'
        self.assertEqual(g.items(p), [("2026-12-18", "규제지역 · 지정", "2020.01.01 요약", "https://www.korea.kr/briefing/pressReleaseView.do?newsId=1")])

    def test_listing_reads_until_the_start_day_and_keeps_housing(self):
        pages, asked = {1: one(3, "아파트 공급", "", "2026.12.30") + one(2, "철도 계획", "", "2026.12.29"), 2: one(1, "주택 대출", "", "2026.12.01")}, []

        class Fake:
            def __init__(self, h): pass
            def get(self, path):
                asked.append(path); return pages.get(int(path.split("pageIndex=")[1].split("&")[0]), "").encode() if "A00006" in path else b""
        old, g.Site, o = g.Site, Fake, io.StringIO()
        try:
            with contextlib.redirect_stdout(o):
                g.listing(21, dt.date(2026, 12, 31))
        finally:
            g.Site = old
        self.assertIn("모두 2건, 집과 관련된 것 1건", o.getvalue()); self.assertIn("아파트 공급", o.getvalue()); self.assertNotIn("주택 대출", o.getvalue())
        self.assertEqual(sum("A00006" in x for x in asked), 2)

    def test_trim(self):
        self.assertEqual(g.trim("부제\n2026.12.02\n본문듣기 시작\n크게\n목록\n본문 첫 줄\n목록\n끝 줄\n“이 자료는 전재"), "부제\n2026.12.02\n본문 첫 줄\n목록\n끝 줄")

    def test_hwpx(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("Contents/section0.xml", '<hp:p><hp:run><hp:t>주택 </hp:t></hp:run><hp:run><hp:t charPrIDRef="1">10만호&amp;<hp:fwSpace/></hp:t></hp:run></hp:p><hp:p><hp:t>다음</hp:t></hp:p>')
        self.assertEqual(g.hwpx(b.getvalue()), "주택 10만호&\n다음")

    def test_only_government_sites(self):
        for u in ("http://example.com/", "https://korea.kr.example.com/a", "/etc/passwd"):
            with self.assertRaises(ValueError):
                g.view(u)

    def test_gives_up_when_the_site_never_answers(self):
        s, n, sleep = g.Site("www.korea.kr"), [], g.time.sleep
        def fail(): n.append(1); raise TimeoutError("끊김")
        s.open, g.time.sleep = fail, lambda x: None
        try:
            with self.assertRaises(ConnectionError):
                s.get("/")
        finally:
            g.time.sleep = sleep
        self.assertEqual(len(n), g.TRIES)


unittest.main()
