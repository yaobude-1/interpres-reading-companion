"""MDX 2.0 关键词索引加密（Encrypted=2）的读取测试。"""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from rc.mdx import MDX, MDXError  # noqa: E402
from rc.mdx import _decrypt_key_index, _ripemd128  # noqa: E402
from tests.tmputil import local_temp  # noqa: E402

fails: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        fails.append(name)


def _encrypt_key_index(checksum: bytes, data: bytes) -> bytes:
    key = _ripemd128(checksum + b"\x95\x36\x00\x00")
    out = bytearray(data)
    prev = 0x36
    for i, plain in enumerate(out):
        swapped = plain ^ (i & 0xFF) ^ key[i % 16] ^ prev
        cipher = ((swapped >> 4) | (swapped << 4)) & 0xFF
        out[i] = cipher
        prev = cipher
    return bytes(out)


def _block(data: bytes) -> bytes:
    return (
        struct.pack("<I", 2)
        + struct.pack(">I", zlib.adler32(data) & 0xFFFFFFFF)
        + zlib.compress(data)
    )


def _make_mdx(path: Path, word: str, html: str, encrypted: int) -> None:
    header_text = (
        '<Dictionary GeneratedByEngineVersion="2.0" RequiredEngineVersion="2.0" '
        f'Encrypted="{encrypted}" Encoding="UTF-8" Format="Html" Title="Test" '
        'KeyCaseSensitive="No" StripKey="Yes"/>'
    )
    header_raw = header_text.encode("utf-16-le")
    header = (
        struct.pack(">I", len(header_raw))
        + header_raw
        + struct.pack(">I", zlib.adler32(header_raw) & 0xFFFFFFFF)
    )
    key_bytes = word.encode("utf-8")
    record = html.encode("utf-8") + b"\x00"
    record_block = _block(record)
    key_raw = struct.pack(">Q", 0) + key_bytes + b"\x00"
    key_block = _block(key_raw)
    info = (
        struct.pack(">Q", 1)
        + struct.pack(">H", len(key_bytes))
        + key_bytes
        + b"\x00"
        + struct.pack(">H", len(key_bytes))
        + key_bytes
        + b"\x00"
        + struct.pack(">QQ", len(key_block), len(key_raw))
    )
    index_block = _block(info)
    if encrypted & 2:
        index_block = index_block[:8] + _encrypt_key_index(index_block[4:8], index_block[8:])
    key_header = struct.pack(">QQQQQ", 1, 1, len(info), len(index_block), len(key_block))
    key_header += struct.pack(">I", zlib.adler32(key_header) & 0xFFFFFFFF)
    out = (
        header
        + key_header
        + index_block
        + key_block
        + struct.pack(">QQQQ", 1, 1, 16, len(record_block))
        + struct.pack(">QQ", len(record_block), len(record))
        + record_block
    )
    path.write_bytes(out)


def main() -> int:
    print("\n[RIPEMD-128 向量]")
    check("空串", _ripemd128(b"").hex() == "cdf26213a150dc3ecb610f18f6b38b46")
    check("abc", _ripemd128(b"abc").hex() == "c14a12199c66e4ba84636b0f69144c77")
    check(
        "message digest",
        _ripemd128(b"message digest").hex() == "9e327b3d6e523062afc1132d7df9d1b8",
    )

    with local_temp(prefix="mdx-enc-") as tmp:
        data = Path(tmp)

        print("\n[Encrypted=2：不用密码]")
        plain_path = data / "plain.mdx"
        enc_path = data / "enc2.mdx"
        html = "<b>test</b>"
        _make_mdx(plain_path, "test", html, 0)
        _make_mdx(enc_path, "test", html, 2)
        check(
            "解密函数与加密互逆",
            _decrypt_key_index(
                b"\x01\x02\x03\x04", _encrypt_key_index(b"\x01\x02\x03\x04", b"hello world" * 4)
            )
            == b"hello world" * 4,
        )
        plain = MDX(plain_path)
        encrypted = MDX(enc_path)
        check("加密词典能打开", encrypted.encrypted == "2")
        check("条目数一致", encrypted.entry_count == plain.entry_count == 1)
        check("能查到词条", (encrypted.lookup("test") or "").strip() == html)

        print("\n[Encrypted=1：需要注册码]")
        bad_path = data / "enc1.mdx"
        _make_mdx(bad_path, "test", html, 1)
        try:
            MDX(bad_path)
        except MDXError as exc:
            check("低位加密仍明确拒绝", "关键词头" in str(exc), str(exc))
        else:
            check("低位加密仍明确拒绝", False, "没有抛错")

    print("\n[真实加密词典（若有）]")
    real = Path(
        r"D:/Downloads/Compressed/Collins French-English (MDX)/Collins French-English/"
        "Collins French-English.mdx"
    )
    if not real.exists():
        print("  (本机没有该词典，跳过)")
    else:
        from rc.dictionary import Dictionary

        dictionary = Dictionary(real, real.with_suffix(".mdd"))
        entry = dictionary.lookup("maison")
        check("读到真实词条", bool(entry and entry.word == "maison"), str(getattr(entry, "word", "")))
        if entry:
            check("音标", bool(entry.phonetic), entry.phonetic)
            check("有多个义项", len(entry.senses) >= 3, str(len(entry.senses)))
            check("音频键", bool(entry.audio_keys), str(entry.audio_keys[:2]))

    print("\n失败项：", fails if fails else "无")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
