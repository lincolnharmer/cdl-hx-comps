//
// Copyright (c) 2026, kW Engineering
// Licensed under the Academic Free License version 3.0
//
// Writes each Guideline 36 sequence of this repo's libraries as CXF, as cdlExport does, one file per class. The chiller
// plant's go into a directory of their own, plant/, since its library has a class of its own that common has too.
//
//   fan ExportAll.fan <directory>
//
using xeto
using cdlResolve

class ExportAll
{
  static Void main(Str[] args)
  {
    dir := File.os(args[0]).normalize.uri.plusSlash.toFile
    libs := ["kw.cdl.g36.common", "kw.cdl.g36.ahu", "kw.cdl.g36.terminal", "kw.cdl.g36.plant"]
    ns := XetoEnv.cur.resolveNamespace(libs)
    n := 0
    libs.each |lib|
    {
      ns.lib(lib).specs.each |s|
      {
        cls := s.meta["cdlClass"]
        if (s.isEnum || cls == null) return
        // the class is internal to its pod, so it is reached by name
        Str text := Type.find("cdlResolve::CdlExport").make([ns])->export(s)
        out := lib == "kw.cdl.g36.plant" ? dir + `plant/` : dir
        (out + `${cls}.jsonld`).out.print(text).close
        n++
      }
    }
    echo("$n sequences in $dir.osPath")
  }
}
