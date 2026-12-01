"""法语「牛津-阿歇特 Refined」：单词语性词条（无 ohd-pos-block）也要按义项拆开。"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from tests.tmputil import local_temp  # noqa: E402

from rc.config import Config  # noqa: E402
from rc.service import Service  # noqa: E402

fails: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        fails.append(name)


def main() -> int:
    real = Path.home() / ".reading-companion" / "config.json"
    if not real.exists():
        print("没有真实配置，跳过")
        return 0
    with local_temp(prefix="fr-refined-") as tmp:
        data = Path(tmp)
        (data / "config.json").write_text(real.read_text(encoding="utf-8"), encoding="utf-8")
        cfg = Config(data)
        cfg.data["server_port"] = 18875
        cfg.save()
        svc = Service(cfg)
        dictionary = svc.dicts.anki_dictionary("fr")
        if dictionary is None:
            print("没有法语词典，跳过")
            return 0

        print("\n[单词语性词条 vers]")
        entry = dictionary.lookup("vers")
        check("查到了词条", entry is not None, "")
        word = getattr(entry, "word", "")
        check("词头去掉上标 1", word == "vers", word)
        check("词性 prép", getattr(entry, "pos", "") == "prép", getattr(entry, "pos", ""))
        senses = list(getattr(entry, "senses", None) or [])
        check("拆成多个义项", len(senses) >= 3, str(len(senses)))
        first = (senses[0].definition if senses else "") or ""
        check("义项是译文", "toward" in first, first[:60])
        check("没把导语当释义", "Lorsque vers indique" not in first, first[:60])

        print("\n[Anki Meaning]")
        from rc.rich import auto_extract, render_interpres

        blocks = auto_extract(dictionary.raw("vers") or "", "vers")
        html = render_interpres(blocks)
        check("有义项内容", "toward" in html, html[:80])
        check("不含整段导语", "Lorsque vers indique" not in html, html[:80])
        pairs = [pair for block in blocks for sense in block["senses"] for pair in sense["examples"]]
        quais = [pair for pair in pairs if "les quais" in pair[0]]
        check("收录短语型例句", bool(quais) and "trains" in quais[0][1], str(quais[:1]))
        check("例句数量和词典一致", len(pairs) == 18, str(len(pairs)))

        print("\n[多词性词条不受影响]")
        court = dictionary.lookup("court")
        court_senses = list(getattr(court, "senses", None) or [])
        check("court 仍有多义项", len(court_senses) >= 8, str(len(court_senses)))

    print("\n失败项：", fails if fails else "无")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
