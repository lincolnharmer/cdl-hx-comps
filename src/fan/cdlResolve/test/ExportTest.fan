//
// Copyright (c) 2026, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using util
using xeto
using haystack

**
** The CXF export of one composite
**
class ExportTest : ResolveTestBase
{
  static const Str src :=
    Str<|// Delays a signal
         A: kw.cdl::CdlBlock {
           // The delay
           delay: Number? <cdlParam, cdlName:"delTim", cdlType:"Real", cdlUnit:"s", cdlQuantityKind:"Time", minVal:"0"> "120"
           half: Number? <cdlParam, cdlName:"half", cdlType:"Real", cdlFinal, cdlProtected, cdlDefault:"delTim/2">
           have: Bool? <cdlParam, cdlName:"have", cdlType:"Boolean"> "false"
           num: Int? <cdlParam, cdlName:"num", cdlType:"Integer", minVal:"1"> "2"
           u: hx.comps::StatusBool? <cdlInput, cdlName:"u", cdlType:"Boolean", cdlCondition:"have">
           y: hx.comps::StatusBool? <cdlOutput, cdlName:"y", cdlType:"Boolean", transient, readonly, link:"tru.out">
           tru: hx.comps::BoolDelay? <cdlInstance, cdlName:"tru", cdlOf:@kw.cdl::cdl-LogicalTrueDelay, cdlBind:{delayTime:"half"}, cdlFinalBind:"delayTime", cdlProtected> { in: <link:"u">, offDelay: 0sec }
           pid: hx.comps::CdlPid? <cdlInstance, cdlName:"pid", cdlOf:@kw.cdl::cdl-RealsPid, cdlLiteralUnits:{ti:"sec"}, cdlLiteralExprs:{k:"1/4"}> { controllerType: "p", ti: 2min, k: 0.25 }
         }
         S: kw.cdl::CdlBlock {
           u: hx.comps::StatusBool? <cdlInput, cdlName:"u", cdlType:"Boolean">
           y: hx.comps::StatusBool? <cdlOutput, cdlName:"y", cdlType:"Boolean", transient, readonly, link:"lat.out">
           lat: hx.comps::SetResetLatch? <cdlInstance, cdlName:"lat", cdlOf:@kw.cdl::cdl-LogicalLatch> {
             in: <link:"u">
             inClear: <link:"not1.out", loopCut, cdlLinkVia:"pre1">
           }
           not1: hx.comps::Not? <cdlInstance, cdlName:"not1", cdlOf:@kw.cdl::cdl-LogicalNot> { in: <link:"lat.out"> }
           pre1: kw.cdl::CdlWire? <cdlInstance, cdlName:"pre1", cdlOf:@kw.cdl::cdl-LogicalPre, cdlBind:{pre_u_start:"true"}>
         }
         N: kw.cdl::CdlBlock {
           y: hx.comps::StatusBool? <cdlOutput, cdlName:"y", cdlType:"Boolean", transient, readonly, link:"s1.y">
           s1: S? <cdlInstance, cdlName:"s1">
         }
         R1: kw.cdl::CdlBlock { a: hx.comps::AbsValue? <cdlInstance, cdlName:"a"> }
         R2: kw.cdl::CdlBlock { a: hx.comps::Negative? <cdlInstance, cdlName:"a", cdlOf:@kw.cdl::cdl-RealsAbs> }
         R3: S { extra: hx.comps::AbsValue? }
         R4: kw.cdl::CdlBlock { tru: hx.comps::BoolDelay? <cdlInstance, cdlName:"tru", cdlOf:@kw.cdl::cdl-LogicalTrueDelay> { offDelay: 5sec } }
         R5: kw.cdl::CdlBlock {
           lat: hx.comps::SetResetLatch? <cdlInstance, cdlName:"lat", cdlOf:@kw.cdl::cdl-LogicalLatch> { in: <link:"lat.out", loopCut> }
         }
         R6: kw.cdl::CdlBlock { k: hx.comps::NumberConst? <cdlInstance, cdlName:"k", cdlOf:@kw.cdl::cdl-RealsSourcesConstant> { out: hx.comps::StatusNumber { val: 5°F } } }
         R7: kw.cdl::CdlBlock { pid: hx.comps::CdlPid? <cdlInstance, cdlName:"pid", cdlOf:@kw.cdl::cdl-RealsPid, cdlLiteralExprs:{k:"1/4"}> { k: 0.5 } }
         R8: kw.cdl::CdlBlock {
           a: hx.comps::AbsValue? <cdlInstance, cdlName:"a", cdlOf:@kw.cdl::cdl-RealsAbs>
           f: hx.comps::NumberConst? <cdlFeed:"a.k">
         }
         |>

  Lib lib() { if (libRef == null) libRef = temp(src); return libRef }
  private Lib? libRef

  ** The nodes of an exported composite, by id with its class path cut off
  Str:Map nodes(Spec spec)
  {
    acc := Str:Map[:]
    me := "ex:" + CdlExport.classPath(spec)
    json := (Map)JsonInStream(CdlExport(ns).export(spec).in).readJson
    ((List)json["@graph"]).each |n| { acc[((Map)n)["@id"].toStr.replace(me, "")] = n }
    return acc
  }

  ** The ids a node refers to with a property
  Str[] refs(Map? n, Str prop) { ((List)(n?.get("S231:$prop") ?: [,])).map |x->Str| { ((Map)x)["@id"].toStr.split('.')[-2..-1].join(".") } }

  ** Wrong behaviour caught: a parameter, condition or modifier dropped or
  ** renamed, an expression written as its value, a comp's own slot name, key
  ** or time unit written in place of CDL's, or a comp's fixed slot written.
  Void testDeclarations()
  {
    n := nodes(lib.spec("A"))
    verifyEq(n[""]["S231:description"], "Delays a signal")
    verifyEq(n[".delTim"]["S231:value"], 120)
    verifyEq(n[".delTim"]["S231:min"], 0)
    verifyEq(n[".delTim"]["S231:description"], "The delay")
    verifyEq(n[".delTim"]["qudt:hasUnit"]->get("@id"), "unit:SEC")
    verifyEq(n[".half"]["S231:value"], "delTim/2")
    verifyEq(n[".half"]["S231:isFinal"], true)
    verifyEq(n[".half"]["S231:accessSpecifier"], "protected")
    verifyEq(n[".have"]["S231:value"], false)
    verifyEq(n[".num"]["S231:value"], 2)
    verifyEq(n[".num"]["S231:min"], 1)
    verifyEq(n[".u"]["S231:conditionalExpression"], "have")
    verifyEq(n[".tru"]["@type"], "ex:Buildings.Controls.OBC.CDL.Logical.TrueDelay")
    verifyEq(n[".tru"]["S231:accessSpecifier"], "protected")
    verifyEq(n[".tru.delayTime"]["S231:value"], "half")
    verifyEq(n[".tru.delayTime"]["S231:isFinal"], true)
    verifyNull(n[".tru.offDelay"])
    verifyEq(n[".pid.controllerType"]["S231:value"], "Buildings.Controls.OBC.CDL.Types.SimpleController.P")
    verifyEq(n[".pid.Ti"]["S231:value"], 120)
    verifyEq(n[".pid.k"]["S231:value"], "1/4")
  }

  ** Wrong behaviour caught: a wire pointing the wrong way, or the Pre a
  ** loopCut link stands for left out, so the CDL has an algebraic loop.
  Void testWires()
  {
    n := nodes(lib.spec("S"))
    verifyEq(refs(n[".u"], "isConnectedTo"), ["lat.u"])
    verifyEq(refs(n[".lat.y"], "isConnectedTo").sort, ["not1.u", "S.y"].sort)
    verifyEq(refs(n[".not1.y"], "isConnectedTo"), ["pre1.u"])
    verifyEq(refs(n[".pre1.y"], "isConnectedTo"), ["lat.clr"])
    verifyEq(n[".pre1.pre_u_start"]["S231:value"], true)
  }

  ** Wrong behaviour caught: a sequence that is not MBL's, or a change to one
  ** that is, exported under MBL's class name; MBL's license notice left off
  ** either; or a gain in s/K written as its line comp, or without its unit.
  Void testNames()
  {
    verifyEq(nodes(lib.spec("N"))[".s1"]["@type"], "ex:${lib.name}.S")
    verify(!CdlExport(ns).export(lib.spec("S")).contains("Lawrence Berkeley"))

    g := ns.spec("kw.cdl.g36.common::GenericTimeSuppression")
    text := CdlExport(ns).export(g)
    verify(text.contains("Lawrence Berkeley"))
    verify(text.contains("urn:lbl#"))
    n := nodes(g)
    verifyEq(n["ex:Buildings"], null)
    verifyEq(n[""]["S231:label"], "TimeSuppression")
    verifyEq(n[".chaRat"]["LBL:unit"], "s/K")
    verifyEq(n[".gai"]["@type"], "ex:Buildings.Controls.OBC.CDL.Reals.MultiplyByParameter")
    verifyEq(n[".gai.k"]["S231:value"], "chaRat")
    verifyEq(refs(n[".gai"], "hasInstance").sort, ["gai.k", "gai.u", "gai.y"])

    mine := ns.compileTempLib(header.replace("{ lib: \"kw.cdl\" }", "{ lib: \"kw.cdl\" }, { lib: \"kw.cdl.g36.common\" }") + "Mine: kw.cdl.g36.common::GenericTimeSuppression { maxTim: \"900\" }\n")
    text = CdlExport(ns).export(mine.spec("Mine"))
    verify(!text.contains("G36.Generic.TimeSuppression"))
    verify(text.contains("Lawrence Berkeley"))
    n = nodes(mine.spec("Mine"))
    verifyEq(n[".maxTim"]["S231:value"], 900)
    verifyEq(n[".chaRat"]["S231:value"], 540)
  }

  ** Wrong behaviour caught: something with no CDL form left out of the file,
  ** or written as CDL it is not, instead of refused by name.
  Void testRefuses()
  {
    [
      "R1": ["child a", "hx.comps::AbsValue", "no CDL class"],
      "R2": ["child a", "hx.comps::Negative", "hx.comps::AbsValue"],
      "R3": ["extra", "no CDL class"],
      "R4": ["tru.offDelay", "fixes it at"],
      "R5": ["loopCut", "no Logical.Pre"],
      "R6": ["k.out", "cdlLiteralUnits"],
      "R7": ["pid.k", "1/4"],
      "R8": ["feed f", "supplies no child"],
    ].each |frags, name|
    {
      verifyRefuses(frags, |->Obj?| { return CdlExport(ns).export(lib.spec(name)) })
    }
    verifyRefuses(["not a CDL composite"], |->Obj?| { return CdlExport(ns).export(ns.spec("hx.comps::AbsValue")) })
  }
}
