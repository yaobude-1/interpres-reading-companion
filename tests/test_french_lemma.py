"""词形还原优先级：词典/用户变形表优先（默认）与程序规则优先。"""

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
    with local_temp(prefix="fr-lemma-") as tmp:
        cfg = Config(Path(tmp))
        cfg.data["languages"] = {"fr": {"label": "Français"}}
        cfg.data["dictionaries"] = {"fr": {"items": [], "muted": []}}
        cfg.save()
        svc = Service(cfg)
        # 用固定结果代替真实词典，专测“先查谁”
        svc._rule_morph_analysis = lambda text, lang: {
            "lemma": "rule-lemma",
            "label": "规则",
            "tables": [],
            "form": text,
        }
        svc.user_lang.add_form("fr", "parlait", "user-lemma")

        print("\n[默认：词典/用户变形表优先]")
        check(
            "默认 form_priority 是 dictionary",
            str(cfg.get("form_priority", "dictionary")) == "dictionary",
            str(cfg.get("form_priority")),
        )
        hit = svc.morph_analysis("parlait", "fr")
        check("变形表先命中", bool(hit and hit["lemma"] == "user-lemma"), str(hit))

        print("\n[设置为：程序规则优先]")
        cfg.data["form_priority"] = "rules"
        hit = svc.morph_analysis("parlait", "fr")
        check("规则先命中", bool(hit and hit["lemma"] == "rule-lemma"), str(hit))

        # 规则没有结果时仍回落到变形表
        svc._rule_morph_analysis = lambda text, lang: None
        hit = svc.morph_analysis("parlait", "fr")
        check("规则无结果时回落变形表", bool(hit and hit["lemma"] == "user-lemma"), str(hit))

        svc.store.close()

    print("\n失败项：", fails if fails else "无")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
