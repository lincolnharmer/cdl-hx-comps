# Changelog

## 0.8.0

2 January 2027. Alpha. The first release.

- The CDL elementary blocks of ANSI/ASHRAE Standard 231-2026 on the component engine of a stock Haxall 4.0.7 or SkySpark 4.0.7 (`kw.cdl`, `kw.cdl.comps`, pod `cdlComps`).
- LBNL's Guideline 36 sequences: air handlers, fan coils and terminal units from the Modelica Buildings Library 14.0.0, and a primary-only chiller plant from a later commit (`kw.cdl.g36.*`).
- `cdlResolve`, which turns one configured sequence into a graph that runs, and `cdlExport`, which writes one as CXF (`kw.cdl.resolve`, pod `cdlResolve`).
- In the repo, not in the release files: the generator, the CXF importer, the validation harness and an example that runs a sequence in a Haxall task.

If you built an earlier 0.8.0 from source:
- A bad reading no longer leaves a sequence bad for good. A `BoolPre` or `NumberPre` now keeps its source's last good value, with status ok, while the source is null, NaN or invalid. Before, a fault could go round a loop until a restart.
- Every library says `maturity: "alpha"`. Haxall showed them as stable.
- `cdlComps`, `cdlResolve` and `kw.cdl.resolve` were at 0.1.0. They are at 0.8.0 with the rest.
