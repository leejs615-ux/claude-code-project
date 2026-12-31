import copy, datetime as dt, json, os, unittest
import add_policy as a
from update import Stop, events_text

NOW = dt.date(2027, 1, 8)
EV = {"asof": "2026-12-30", "rate_month": "202611", "meetings": ["2027-01-14"], "rates": [["2026-11-26", 3.25]],
      "policies": [["2020-06-17", "6·17 대책", "강화", 2, "조정지역을 넓히고 전세 낀 매수를 제한", "https://www.molit.go.kr/USR/NEWS/m_71/dtl.jsp?id=1"],
                   ["2026-12-18", "토허구역 연장", "강화", 0, "서울 전역의 토허구역을 다시 지정", "https://www.molit.go.kr/USR/NEWS/m_71/dtl.jsp?id=95092762"]]}
OK = ["2027-01-06", "1·6 대책", "공급", 1, "수도권에 새 주택 10만호를 추가로 공급", "https://www.korea.kr/briefing/pressReleaseView.do?newsId=156799999"]
but = lambda i, v: OK[:i] + [v] + OK[i + 1:]


class T(unittest.TestCase):
    def test_add_keeps_everything_else(self):
        ev = copy.deepcopy(EV); out = a.add(ev, [OK], NOW)
        self.assertEqual(ev, EV); self.assertEqual(out["policies"], EV["policies"] + [OK]); self.assertEqual(out["asof"], "2027-01-08")
        self.assertEqual({k: out[k] for k in ("rates", "meetings", "rate_month")}, {k: EV[k] for k in ("rates", "meetings", "rate_month")})

    def test_nothing_new_only_moves_the_date(self):
        self.assertEqual(a.add(EV, [], NOW), {**EV, "asof": "2027-01-08"})

    def test_older_one_goes_in_order(self):
        x = but(0, "2026-12-10"); self.assertEqual([p[0] for p in a.add(EV, [x], NOW)["policies"]], ["2020-06-17", "2026-12-10", "2026-12-18"])

    def test_refused(self):
        bad = {"미래": but(0, "2027-01-09"), "오래됨": but(0, "2026-11-01"), "없는 날짜": but(0, "2027-01-32"), "주 표기": but(0, "2027-W01-3"), "구분": but(2, "세제"),
               "우선순위": but(3, 3), "참거짓": but(3, True), "긴 이름": but(1, "가" * 15), "긴 내용": but(4, "가" * 91), "태그": but(4, "<b>수도권 주택 공급 확대</b>"),
               "신문": but(5, "https://www.yna.co.kr/view/AKR1"), "흉내낸 주소": but(5, "https://korea.kr.example.com/a"), "http": but(5, OK[5].replace("https", "http")),
               "같은 날": but(0, "2026-12-18"), "같은 원문": but(5, "https://molit.go.kr/USR/NEWS/m_71/dtl.jsp?lcmspage=1&id=95092762"),
               "같은 이름": but(1, "토허구역 연장"), "칸 수": OK[:5], "글자": "1·6 대책"}
        for k, x in bad.items():
            with self.subTest(k), self.assertRaises(Stop):
                a.add(EV, [x], NOW)
        with self.assertRaises(Stop):
            a.add(EV, [OK, OK], NOW)
        with self.assertRaises(Stop):
            a.add(EV, [OK, but(0, "2027-01-05"), but(0, "2027-01-04")], NOW)

    def test_same_name_much_later_is_fine(self):
        self.assertEqual(len(a.add(EV, [["2027-06-25", *but(1, "토허구역 연장")[1:]]], dt.date(2027, 6, 26))["policies"]), 3)

    def test_real_file_is_written_back_the_same(self):
        t = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../data/events.json"), encoding="utf-8").read()
        self.assertEqual(events_text(json.loads(t)), t)


unittest.main()
