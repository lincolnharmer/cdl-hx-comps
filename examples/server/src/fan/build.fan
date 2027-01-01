#! /usr/bin/env fan
//
// Copyright (c) 2027, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using build

**
** Build: cdlRunExample
**
** See "Running under a server" in src/xeto/kw.cdl.doc/Resolver.md.
**
class Build : BuildPod
{
  new make()
  {
    podName = "cdlRunExample"
    summary = "Example: run one resolved CDL sequence in a Haxall task"
    version = Version("0.8.0")
    meta    = ["org.name":     "kW Engineering",
               "license.name": "Academic Free License 3.0"]
    depends = ["sys 1.0",
               "concurrent 1.0",
               "xeto 4.0",
               "haystack 4.0",
               "axon 4.0",
               "hx 4.0",
               "hxComps 4.0",
               "hxTask 4.0",
               "cdlResolve 0.8"]
    srcDirs = [`fan/`, `test/`]
    index   = ["xeto.bindings": "example.cdl.run"]
  }
}
