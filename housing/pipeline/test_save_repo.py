"""python3 housing/pipeline/test_save_repo.py : 임시 저장소에서만 시험한다."""
import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest

import save_repo as s

BASE = {
    "weekly.json": [{"codes": ["00"]}, ["2026-12-14", [1]], ["2026-12-21", [2]]],
    "prices.json": {"a": 1},
    "meta.json": {"last": "2026-12-21"},
    "events.json": {"rates": [["2026-11-26", 3.25]], "policies": [["2026-12-18", "연장", "강화"]]},
}


class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.remote, self.page = self.t.name + "/remote.git", self.t.name + "/page"
        self.git(".", "init", "-q", "--bare", "-b", "main", self.remote); os.mkdir(self.page)
        self.put(self.page, BASE)
        a = self.clone("a"); os.makedirs(a + "/housing/data"); self.put(a + "/housing/data", BASE)
        self.push(a, "지역별 집값 주간 비교 페이지 추가")

    def git(self, d, *a):
        return subprocess.run(["git", "-C", d, *a], check=True, capture_output=True, text=True).stdout.strip()

    def clone(self, n):
        d = f"{self.t.name}/{n}"; self.git(".", "clone", "-q", self.remote, d)
        self.git(d, "config", "user.name", "t"); self.git(d, "config", "user.email", "t@example.com"); self.git(d, "checkout", "-q", "-B", "main")
        return d

    def put(self, d, files):
        for f, v in files.items():
            with open(f"{d}/{f}", "w", encoding="utf-8") as h:
                json.dump(v, h, ensure_ascii=False)

    def push(self, d, msg):
        self.git(d, "add", "-A"); self.git(d, "commit", "-q", "-m", msg); self.git(d, "push", "-q", "origin", "HEAD:main")

    def run_(self, d):
        o = io.StringIO()
        with contextlib.redirect_stdout(o):
            c = s.main(self.page, d)
        return c, o.getvalue()

    def remote_file(self, f):
        return json.loads(self.git(self.remote, "show", f"main:housing/data/{f}"))

    def test_same(self):
        h = self.git(self.remote, "rev-parse", "main")
        self.assertEqual(self.run_(self.clone("b")), (0, "저장할 변경 없음\n")); self.assertEqual(self.git(self.remote, "rev-parse", "main"), h)

    def test_new_weeks(self):                            # 한 주를 빠뜨렸어도 한 번에 채운다
        new = BASE["weekly.json"] + [["2026-12-28", [3]], ["2027-01-04", [4]]]
        self.put(self.page, {"weekly.json": new, "meta.json": {"last": "2027-01-04"}})
        c, o = self.run_(self.clone("b")); self.assertEqual(c, 0); self.assertIn("weekly.json, meta.json", o)
        self.assertEqual(self.remote_file("weekly.json"), new); self.assertEqual(self.git(self.remote, "log", "-1", "--format=%s", "main"), "주간 자료 갱신: 2027-01-04 주까지")

    def test_hand_edit(self):
        e = json.loads(json.dumps(BASE["events.json"])); e["policies"].append(["2027-01-05", "새 대책", "공급"])
        a = self.clone("h"); self.put(a + "/housing/data", {"events.json": e}); self.push(a, "대책 추가")
        self.put(self.page, {"weekly.json": BASE["weekly.json"] + [["2026-12-28", [3]]]})
        c, o = self.run_(self.clone("b")); self.assertEqual(c, 5); self.assertIn("새 대책", o)       # 페이지에 없는 대책은 지우지 않는다
        self.assertEqual(self.remote_file("events.json"), e); self.assertEqual(len(self.remote_file("weekly.json")), 4)
        p = json.loads(json.dumps(e)); p["rates"].append(["2027-01-14", 3.5]); self.put(self.page, {"events.json": p})
        self.assertEqual(self.run_(self.clone("c"))[0], 0); self.assertEqual(self.remote_file("events.json"), p)   # 페이지에도 올린 뒤에는 다시 맞춘다

    def test_broken_or_moved(self):
        h = self.git(self.remote, "rev-parse", "main")
        with open(self.page + "/events.json", "w") as f:
            f.write("{")
        self.put(self.page, {"prices.json": {"a": 2}})
        self.assertRaises(ValueError, self.run_, self.clone("b")); self.assertEqual(self.git(self.remote, "rev-parse", "main"), h)
        self.put(self.page, {"events.json": BASE["events.json"]}); d = self.clone("c"); a = self.clone("m")
        open(a + "/x", "w").close(); self.push(a, "다른 작업")
        self.assertRaises(subprocess.CalledProcessError, self.run_, d); self.assertEqual(self.git(self.remote, "log", "-1", "--format=%s", "main"), "다른 작업")   # 덮어쓰지 않는다


unittest.main()
