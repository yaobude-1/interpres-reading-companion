# Notes for coding agents

## Owner's standing preference (2026-12-18)

When something is broken, **first look at how mature open-source projects solve
the same problem** before proposing or implementing a fix. Sources worth
checking, depending on the area:

- dictionaries / MDX / MDD: GoldenDict (and GoldenDict-ng), MDict format docs,
  readmdict / mdict-analysis implementations
- TTS / clipboard / OCR: the upstream libraries bundled in `vendor/` and their
  issue trackers

Read their source or format documentation, say what they do and where the
reference is, compare it with what this project does, and then adapt the proven
approach instead of guessing from first principles.

The case that prompted this rule: a Collins MDX with `Encrypted="2"` was
rejected as "needs a registration code". That was wrong — GoldenDict decrypts
the keyword index with a key derived from the file's own checksum
(RIPEMD-128 + nibble-swap stream cipher), so no password is needed. The
implementation is in `rc/mdx.py` (`_ripemd128`, `_decrypt_key_index`).

## Other context

- The owner does not read code. Explain things in terms of visible behaviour
  and keep answers short and concrete.
- The owner runs the app from source (`python app.py` / pythonw) with the data
  in `%USERPROFILE%\.reading-companion`.
