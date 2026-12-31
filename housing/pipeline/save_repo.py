"""웹페이지에 올라간 자료 네 개를 이 저장소의 housing/data 에 저장한다.

python3 housing/pipeline/save_repo.py <페이지에서 받은 data 폴더>

기준은 페이지다. 다만 저장소에서 따로 고쳐서 페이지에 없는 내용이 있으면
그 파일은 덮어쓰지 않고 알린다. main 에 바로 올리며 강제로 올리지 않는다.
끝 코드: 0 저장함 또는 이미 같음, 5 그대로 둔 파일이 있음(나머지는 저장), 1 실패
"""
import json
import subprocess
import sys
from pathlib import Path

FILES = ("weekly.json", "prices.json", "meta.json", "events.json")
AUTO = ("주간 자료 갱신", "지역별 집값 주간 비교 페이지 추가")    # 이 제목의 커밋은 페이지에서 온 그대로다


def only_here(name, repo, page):
    """저장소에만 있고 페이지에는 없는 것(주차, 금리, 대책)"""
    if name == "weekly.json":
        have = {r[0] for r in page[1:]}
        return [r[0] for r in repo[1:] if r[0] not in have]
    if name == "events.json":
        return [" ".join(map(str, r[:2])) for k in ("rates", "policies") for r in repo[k] if r not in page[k]]
    return []


def main(src, root):
    git = lambda *a: subprocess.run(["git", "-C", root, *a], check=True, capture_output=True, text=True).stdout.strip()
    kept, saved, pages = [], [], {}
    for f in FILES:                                     # 하나라도 깨졌으면 아무것도 바꾸지 않는다
        pages[f] = Path(src, f).read_bytes()
        json.loads(pages[f])
    for f in FILES:
        path = f"housing/data/{f}"
        now = Path(root, path).read_bytes()
        if now == pages[f]:
            continue
        lost = only_here(f, json.loads(now), json.loads(pages[f]))
        if lost and not git("log", "-1", "--format=%s", "--", path).startswith(AUTO):
            kept.append(f"{f}({', '.join(lost[:5])})")
            continue
        Path(root, path).write_bytes(pages[f])
        git("add", path)
        saved.append(f)
    if saved:
        last = json.loads(pages["meta.json"])["last"]
        git("commit", "-q", "-m", f"주간 자료 갱신: {last} 주까지")
        git("push", "-q", "origin", "HEAD:main")
        if git("ls-remote", "origin", "refs/heads/main").split()[0] != git("rev-parse", "HEAD"):
            raise RuntimeError("올린 뒤 원격의 커밋이 다름")
        print(f"저장함: {', '.join(saved)} | {last} 주까지 | 커밋 {git('rev-parse', '--short', 'HEAD')}")
    else:
        print("저장할 변경 없음")
    if kept:
        print("저장소에서 따로 고친 내용이 페이지에 없어 그대로 둠: " + " / ".join(kept))
    return 5 if kept else 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1], str(Path(__file__).resolve().parents[2])))
    except subprocess.CalledProcessError as e:
        print("실패:", " ".join(e.cmd[3:]), "|", e.stderr.strip()[-400:])
        sys.exit(1)
    except Exception as e:
        print("실패:", type(e).__name__, e)
        sys.exit(1)
