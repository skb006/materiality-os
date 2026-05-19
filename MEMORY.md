# v1.1 backlog

- Rename `memo.from_` to `memo_from` or add a Pydantic alias so on-disk JSON shows `from` not `from_`.
- Display logic: render `P(material) >= 0.999` as `> 99.9%` instead of `100.0%`.
- Add `--log-format json` flag for structured pipe-able output.
- Operations-only rubric variant (`default.v1.ops`): reweight to better handle operational-disruption incidents with no PII breach and no regulatory fine. Clorox 2023 case (`incidents/scenario_b_clorox.json`) is the calibration anchor — currently scores 0.457 indeterminate on v1.0 because two of four quant sub-weights are structurally zero. Investigate: (a) conditionally suppress zero-valued quant sub-weights and renormalize; (b) introduce an explicit business-interruption-revenue-loss sub-weight; (c) keep v1.0 as default and add v1.ops as a flag-selectable variant.
