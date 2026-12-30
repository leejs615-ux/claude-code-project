import datetime as dt, unittest
import update as u

S = {"2026-01-05": ([100.0, 50.0], [80.0, 40.0]), "2026-01-12": ([101.0, 50.5], [80.8, 40.4])}
C = ["11", "26"]
copy = lambda d: {w: tuple(list(x) for x in v) for w, v in d.items()}


class T(unittest.TestCase):
    def test_decode(self):
        self.assertEqual(u.decode([1, 100000, 5, None, -10], 6), [None, 100.0, 100.005, None, 99.995, None])

    def test_append_keeps_old(self):
        src = copy(S); src["2026-01-19"] = ([102.0, 51.0], [81.0, 41.0])
        c, r, new, note = u.merge(C, copy(S), C, src)
        self.assertEqual((new, note, r["2026-01-05"], r["2026-01-19"][0]), (["2026-01-19"], None, S["2026-01-05"], [102.0, 51.0]))

    def test_nothing_new(self):
        self.assertEqual(u.merge(C, copy(S), C, copy(S))[2:], ([], None))

    def test_old_weeks_survive_when_source_forgets_them(self):
        src = {"2026-01-12": S["2026-01-12"], "2026-01-19": ([102.0, 51.0], [81.0, 41.0])}
        self.assertEqual(list(u.merge(C, copy(S), C, src)[1]), ["2026-01-05", "2026-01-12", "2026-01-19"])

    def test_rebase_is_converted(self):
        src = {w: tuple([x / 2 for x in k] for k in v) for w, v in S.items()}
        src["2026-01-19"] = ([51.0, 25.5], [40.5, 20.5])
        _, r, _, note = u.merge(C, copy(S), C, src)
        self.assertIsNone(note)
        self.assertEqual(r["2026-01-19"], ([102.0, 51.0], [81.0, 41.0]))

    def test_revision_is_applied_and_logged(self):
        old = {f"2026-01-{d:02d}": ([100.0 + d, 50.0], [80.0, 40.0]) for d in (5, 12, 19)}
        src = copy(old); src["2026-01-12"][0][0] = 112.2; src["2026-01-26"] = ([120.0, 50.0], [80.0, 40.0])
        _, r, _, note = u.merge(C, copy(old), C, src)
        self.assertEqual((r["2026-01-12"][0][0], note["regions_values"], note["from"]), (112.2, 1, "2026-01-12"))

    def test_big_revision_stops(self):
        old = {f"2026-01-{d:02d}": ([100.0, 50.0], [80.0, 40.0]) for d in (5, 12, 19)}
        src = copy(old); src["2026-01-12"][0][0] = 103.0
        with self.assertRaises(u.Stop): u.merge(C, copy(old), C, src)

    def test_new_region_and_lost_region(self):
        src = {w: ([v[0][0], 7.0], [v[1][0], 8.0]) for w, v in S.items()}
        c, r, *_ = u.merge(C, copy(S), ["11", "31"], src)
        self.assertEqual((c, r["2026-01-05"][0]), (["11", "26", "31"], [100.0, 50.0, 7.0]))

    def test_inspect(self):
        d = dt.date(2026, 2, 1)
        for w, v in (("2026-01-20", 101.5), ("2026-01-19", 120.0), ("2026-02-09", 101.5)):
            r = copy(S); r[w] = ([v, 50.6], [80.8, 40.4])
            with self.assertRaises(u.Stop): u.inspect(C, r, [w], d)
        r = copy(S); r["2026-01-26"] = ([101.5, 50.6], [80.8, 40.4])
        u.inspect(C, r, ["2026-01-26"], d)

    def test_settled(self):
        self.assertEqual(u.settled(["202610", "202611", "202612"], dt.date(2026, 12, 30)), ["202610"])
        self.assertEqual(u.settled(["202610", "202611", "202612"], dt.date(2026, 12, 31)), ["202610", "202611"])

    def test_rolling(self):
        m, n = u.rolling({"1": [1] * 5, "2": [2], "3": [3] * 5, "4": [9]}, ["1", "2", "3", "4"])
        self.assertEqual((m, n), ([None, None, 2, None], [5, 6, 11, 7]))

        self.assertEqual(u.rolling({"1": [1], "2": [2, 3]}, ["1", "2"], 2, 3), ([None, 2], [1, 3]))

    def test_supply(self):
        for area, pyeong in ((59.9, 24.8), (84.9, 33.9), (101.5, 40.1), (105, 41.3)):
            self.assertAlmostEqual(u.supply(area), pyeong, delta=0.5)
        self.assertAlmostEqual(u.supply(20), 20 * 1.407 / 3.3058)
        self.assertAlmostEqual(u.supply(200), 200 * 1.275 / 3.3058)

    def test_dongtan(self):
        for code, dong, road, want in (("41590", "청계동", "", True), ("41590", "능동", "동탄숲속로 19", True), ("41590", "능동", "서동탄로 53", False),
                                       ("41590", "병점동", "", False), ("41597", "능동", "서동탄로 71", True), ("41595", "능동", "동탄숲속로 69", False)):
            self.assertEqual(u.in_dongtan([code + "-1", "", dong, "", 2010, road]), want)

    def test_extra_region_is_backfilled_and_kept(self):
        doc = {"regions": [{"province": "경기", "name": "화성 동탄구", "weekly": [{"date": "2026-01-12", "index": 109.12345}]}]}
        c, src = u.add_extra(C, copy(S), doc)
        c, r, new, note = u.merge(C, copy(S), c, src)
        self.assertEqual((c[-1], r["2026-01-05"][0][-1], r["2026-01-12"][0][-1], new, note), ("31249", None, 109.123, [], None))
        c2, src2 = u.add_extra(C, copy(S), None)
        self.assertEqual(u.merge(c, r, c2, src2)[1]["2026-01-12"][0][-1], 109.123)

    def test_late_value_is_noticed(self):
        old = {"2026-01-05": ([1.0, None], [1.0, None])}
        self.assertEqual(u.filled(["a", "b"], old, ["a", "b"], {"2026-01-05": ([1.0, 2.0], [1.0, None])}), ["b"])
        self.assertEqual(u.filled(["a", "b"], old, ["a", "b"], old), [])
        self.assertEqual(u.filled([], {}, ["a"], {"2026-01-05": ([1.0], [1.0])}), [])


    def test_rates(self):
        ev = lambda: {"asof": "2026-12-30", "rate_month": "202611", "meetings": ["2027-01-14", "2027-02-25"], "rates": [["2026-08-27", 3.0], ["2026-11-26", 3.25]], "policies": []}
        e = ev(); self.assertEqual((u.add_rates(e, {"months": ["202610", "202611", "202612"], "m": {"base": [3.0, 3.25, 3.25]}}), e["rates"][-1], e["rate_month"]), ([], ["2026-11-26", 3.25], "202612"))
        e = ev(); self.assertEqual(u.add_rates(e, {"months": ["202611", "202612", "202701"], "m": {"base": [3.25, None, 3.5]}}), [["2027-01-14", 3.5]])
        self.assertEqual((e["rates"][-1], e["rate_month"], len(e["rates"])), (["2027-01-14", 3.5], "202701", 3))
        self.assertEqual(u.add_rates(e, {"months": ["202701", "202803"], "m": {"base": [3.5, 3.25]}}), [["2028-03", 3.25]])   # 결정일을 모르면 달까지만
        for bad in (3.4, 5.0, 0):                                  # 0.25 단위가 아니거나 한 번에 1%p 넘게 바뀌면 쓰지 않는다
            e = ev(); self.assertEqual((u.add_rates(e, {"months": ["202701"], "m": {"base": [bad]}}), len(e["rates"]), e["rate_month"]), ([], 2, "202611"))
        e = ev(); self.assertEqual((u.add_rates(e, {"months": ["202611"], "m": {"base": [3.5]}}), len(e["rates"])), ([], 2))       # 확인을 마친 달은 건드리지 않는다


unittest.main()
