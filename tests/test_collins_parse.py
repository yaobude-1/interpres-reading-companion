"""Collins French-English 词条结构解析测试。"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from rc.dictionary import Dictionary  # noqa: E402

fails: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        fails.append(name)


HTML = """
<link href="collins_fe.css" rel="stylesheet"/>
<div class="cB cB-def dictionary biling">
  <div class="cB-h"><div class="title_container"><h2 class="h2_entry"><span class="orth">maison</span></h2></div></div>
  <div class="mini_h2"><span class="form"><span class="punctuation"> [</span>
    <span class="pron type-">mɛzɔ̃<a href="sound://french-english/sound/FR-W0041170.mp3"><img class="soundpng" src="file://sound.png"/></a></span>
    <span class="punctuation">]</span></span></div>
  <div class="content definitions dictionary biling">
    <div class="hom">
      <span class="gramGrp"><span class="xr ptr"></span><span class="hi rend-sc pos">feminine noun</span></span>
      <div class="sense"><span class="sensenum bluebold">1.</span>
        <span class="lbl type-syn"><span class="punctuation">(</span><span class="punctuation">= </span>bâtiment<span class="punctuation">)</span></span>
        <span class="cit type-translation quote">house</span>
        <div class="cit type-example"><span class="quote">Ils habitent dans la maison.</span>
          <span class="cit type-translation quote">They live in the house.</span></div>
        <div class="re type-phr"><span class="form type-phr orth">maisons mitoyennes</span>
          <span class="lbl type-misc">(en deux parties)</span>
          <span class="cit type-translation quote">semi-detached houses</span></div>
      </div>
      <div class="sense"><span class="sensenum bluebold">2.</span>
        <span class="lbl type-syn">(= chez-soi)</span>
        <span class="cit type-translation quote">home</span>
        <div class="cit type-example"><span class="quote">Je rentre à la maison.</span>
          <span class="cit type-translation quote">I am going home.</span></div>
      </div>
    </div>
    <div class="hom">
      <span class="linebreak"></span>
      <span class="gramGrp"><span class="hi rend-sc pos">invariable adjective</span></span>
      <div class="sense"><span class="sensenum bluebold">1.</span>
        <span class="lbl type-subj">(Cookery)</span>
        <div class="sense"><span class="gramGrp colloc">[gâteau]</span>
          <span class="cit type-translation quote">home-made</span></div>
        <div class="sense"><span class="lbl type-misc">(au restaurant)</span>
          <span class="cit type-translation quote">made by the chef</span></div>
      </div>
    </div>
  </div>
</div>
<div class="cB cB-e dcCorpEx">
  <div class="cB-h"><h2 class="entry_title">Examples of 'maison' in a sentence</h2></div>
  <div class="example_box"><blockquote>Une phrase de corpus.</blockquote></div>
</div>
"""


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    dictionary = Dictionary.__new__(Dictionary)
    dictionary._profiles = []
    dictionary.name = "Collins French-English"
    entry = dictionary._parse("maison", HTML)

    check("词头", entry.word == "maison", entry.word)
    check("音标", entry.phonetic == "mɛzɔ̃", entry.phonetic)
    check("首个词性", entry.pos == "feminine noun", entry.pos)
    check("音频键", entry.audio_keys == ["french-english/sound/FR-W0041170.mp3"], str(entry.audio_keys))

    print("\n义项：")
    for sense in entry.senses:
        print("  -", f"[{sense.pos}]", sense.definition, "|", sense.example, "→", sense.example_cn)

    check("义项数量", len(entry.senses) == 5, str(len(entry.senses)))
    if len(entry.senses) >= 5:
        first = entry.senses[0]
        check("第1个义项含标签", first.definition == "(= bâtiment) house", first.definition)
        check("第1个义项例句", first.example == "Ils habitent dans la maison.", first.example)
        check("第1个义项例句翻译", first.example_cn == "They live in the house.", first.example_cn)

        phrase = entry.senses[2]
        check(
            "短语义项",
            "maisons mitoyennes" in phrase.definition
            and "semi-detached houses" in phrase.definition,
            phrase.definition,
        )

        second = entry.senses[1]
        check("第2个义项", second.definition == "(= chez-soi) home", second.definition)

        adjective = entry.senses[3]
        check("子义项继承词性", adjective.pos == "invariable adjective", adjective.pos)
        check("子义项", "home-made" in adjective.definition, adjective.definition)

        last = entry.senses[4]
        check("第2个子义项", last.definition == "(Cookery) (au restaurant) made by the chef", last.definition)

    check(
        "语料块不混进义项",
        all("corpus" not in (s.definition + s.example) for s in entry.senses),
    )

    print("\n失败项：", fails if fails else "无")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
