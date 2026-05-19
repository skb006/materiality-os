# v1.1 backlog

- Rename `memo.from_` to `memo_from` or add a Pydantic alias so on-disk JSON shows `from` not `from_`.
- Display logic: render `P(material) >= 0.999` as `> 99.9%` instead of `100.0%`.
- Add `--log-format json` flag for structured pipe-able output.
