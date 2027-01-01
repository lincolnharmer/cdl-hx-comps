#! /usr/bin/env fan
//
// Copyright (c) 2027, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using build

**
** Build: cdlComps
**
class Build : BuildPod
{
  new make()
  {
    podName = "cdlComps"
    summary = "The comps the CDL libraries need beside hx.comps, for stock Haxall 4.0.7"
    version = Version("0.8.0")
    meta    = ["org.name":     "kW Engineering",
               "license.name": "Academic Free License 3.0",
               "vcs.name":     "Git"]
    depends = ["sys 1.0",
               "concurrent 1.0",
               "util 1.0",
               "xeto 4.0",
               "xetom 4.0",
               "haystack 4.0",
               "hx 4.0",
               "hxComps 4.0"]
    srcDirs = [`fan/logic/`, `fan/math/`, `fan/timer/`, `fan/util/`, `test/`]
    index   = ["xeto.bindings": "kw.cdl.comps"]
    docApi  = true
  }
}
