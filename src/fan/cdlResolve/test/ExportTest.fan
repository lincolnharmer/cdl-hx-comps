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
           tru: kw.cdl.comps::BoolDelay? <cdlInstance, cdlName:"tru", cdlOf:@kw.cdl::cdl-LogicalTrueDelay, cdlBind:{delayTime:"half"}, cdlFinalBind:"delayTime", cdlProtected> { in: <link:"u">, offDelay: 0sec }
           pid: kw.cdl.comps::CdlPid? <cdlInstance, cdlName:"pid", cdlOf:@kw.cdl::cdl-RealsPid, cdlLiteralUnits:{ti:"sec"}, cdlLiteralExprs:{k:"1/4"}> {
             controllerType: "p"
             ti: 2min
             k: 0.25
             inSetpoint: <link:"zer.out">
             inMeasurement: <link:"zer.out">
           }
           zer: hx.comps::NumberConst? <cdlInstance, cdlName:"zer", cdlOf:@kw.cdl::cdl-RealsSourcesConstant> { out: hx.comps::StatusNumber { val: 0 } }
         }
         B: kw.cdl::CdlBlock {
           hol: Number? <cdlParam, cdlName:"hol", cdlType:"Real"> "60"
           dp: Number? <cdlParam, cdlName:"dp", cdlType:"Real", cdlUnit:"Pa", cdlQuantityKind:"Pressure", cdlQuantity:"PressureDifference", minVal:"5", cdlMinOwn:"0", maxVal:"9", cdlMaxVia:"h1.trueHoldDuration"> "7"
           v: List? <cdlInput, cdlName:"v", cdlType:"Real", cdlArraySize:"(nZon, 2)">
           u: hx.comps::StatusBool? <cdlInput, cdlName:"u", cdlType:"Boolean">
           y: hx.comps::StatusBool? <cdlOutput, cdlName:"y", cdlType:"Boolean", transient, readonly, link:"h1.out", cdlAltLink:"h1.out,h2.out">
           h1: kw.cdl.comps::BoolHold? <cdlInstance, cdlName:"h1", cdlOf:@kw.cdl::cdl-LogicalTrueFalseHold, cdlBind:{trueHoldDuration:"hol", falseHoldDuration:"(hol)"}, cdlDefaulted:"falseHoldDuration", cdlCondition:"hol > 1"> { in: <link:"u"> }
           h2: kw.cdl.comps::BoolHold? <cdlInstance, cdlName:"h2", cdlOf:@kw.cdl::cdl-LogicalTrueFalseHold, cdlDefaulted:"falseHoldDuration", cdlCondition:"not hol > 1"> { in: <link:"u">, trueHold: 60sec, falseHold: 30sec }
         }
         S: kw.cdl::CdlBlock {
           u: hx.comps::StatusBool? <cdlInput, cdlName:"u", cdlType:"Boolean">
           y: hx.comps::StatusBool? <cdlOutput, cdlName:"y", cdlType:"Boolean", transient, readonly, link:"lat.out">
           lat: kw.cdl.comps::SetResetLatch? <cdlInstance, cdlName:"lat", cdlOf:@kw.cdl::cdl-LogicalLatch> {
             in: <link:"u">
             inClear: <link:"not1.out", cdlLoopCut, cdlLinkVia:"pre1">
           }
           not1: kw.cdl.comps::Not? <cdlInstance, cdlName:"not1", cdlOf:@kw.cdl::cdl-LogicalNot> { in: <link:"lat.out"> }
           pre1: kw.cdl::CdlWire? <cdlInstance, cdlName:"pre1", cdlOf:@kw.cdl::cdl-LogicalPre, cdlBind:{pre_u_start:"true"}>
         }
         V: kw.cdl::CdlBlock {
           u: hx.comps::StatusBool? <cdlInput, cdlName:"u", cdlType:"Boolean">
           y: hx.comps::StatusBool? <cdlOutput, cdlName:"y", cdlType:"Boolean", transient, readonly, link:"u", cdlLinkVia:"p1,p2">
           p1: kw.cdl::CdlWire? <cdlInstance, cdlName:"p1", cdlOf:@kw.cdl::cdl-LogicalPre>
           p2: kw.cdl::CdlWire? <cdlInstance, cdlName:"p2", cdlOf:@kw.cdl::cdl-LogicalPre>
         }
         D: kw.cdl::CdlBlock {
           u: hx.comps::StatusNumber? <cdlInput, cdlName:"u", cdlType:"Real">
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, link:"der.out">
           der: kw.cdl.comps::Derivative? <cdlInstance, cdlName:"der", cdlOf:@kw.cdl::cdl-RealsDerivative> { in: <link:"u">, k: <link:"der_k.out">, timeConst: <link:"der_t.out"> }
           der_k: hx.comps::StatusNumberToNumber? <cdlFeed:"der.k"> { in: <link:"u">, whenNull: 1 }
           der_t: hx.comps::StatusNumberToNumber? <cdlFeed:"der.t"> { in: <link:"u">, whenNull: 1 }
         }
         N: kw.cdl::CdlBlock {
           y: hx.comps::StatusBool? <cdlOutput, cdlName:"y", cdlType:"Boolean", transient, readonly, link:"s1.y">
           u: hx.comps::StatusBool? <cdlInput, cdlName:"u", cdlType:"Boolean">
           s1: S? <cdlInstance, cdlName:"s1"> { u: <link:"u"> }
         }
         R1: kw.cdl::CdlBlock { a: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"a"> }
         R2: kw.cdl::CdlBlock { a: kw.cdl.comps::Negative? <cdlInstance, cdlName:"a", cdlOf:@kw.cdl::cdl-RealsAbs> }
         R3: S { extra: kw.cdl.comps::AbsValue? }
         R4: kw.cdl::CdlBlock { tru: kw.cdl.comps::BoolDelay? <cdlInstance, cdlName:"tru", cdlOf:@kw.cdl::cdl-LogicalTrueDelay> { offDelay: 5sec } }
         R5: kw.cdl::CdlBlock {
           lat: kw.cdl.comps::SetResetLatch? <cdlInstance, cdlName:"lat", cdlOf:@kw.cdl::cdl-LogicalLatch> { in: <link:"lat.out", cdlLoopCut> }
         }
         R6: kw.cdl::CdlBlock { k: hx.comps::NumberConst? <cdlInstance, cdlName:"k", cdlOf:@kw.cdl::cdl-RealsSourcesConstant> { out: hx.comps::StatusNumber { val: 5°F } } }
         R7: kw.cdl::CdlBlock { pid: kw.cdl.comps::CdlPid? <cdlInstance, cdlName:"pid", cdlOf:@kw.cdl::cdl-RealsPid, cdlLiteralExprs:{k:"1/4"}> { k: 0.5 } }
         R9: kw.cdl::CdlBlock { n: kw.cdl::LogicalNor? <cdlInstance, cdlName:"n", cdlOf:@kw.cdl::cdl-LogicalNand> }
         R10: S { day: hx.comps::RampWaveform? <cdlParam, cdlName:"day", cdlType:"hx.comps::RampWaveform"> }
         R11: kw.cdl::CdlBlock { smp: kw.cdl.comps::Sampler? <cdlInstance, cdlName:"smp", cdlOf:@kw.cdl::cdl-DiscreteSampler> }
         R12: kw.cdl::CdlBlock { a: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"a", cdlOf:@kw.cdl::cdl-RealsAbs> }
         R13: S { z: hx.comps::StatusBool? <cdlOutput, cdlName:"z", cdlType:"Boolean", transient, readonly> }
         R14: kw.cdl::CdlBlock { k: hx.comps::NumberConst? <cdlInstance, cdlName:"k", cdlOf:@kw.cdl::cdl-RealsSourcesConstant, cdlLiteralUnits:{out:"K"}, cdlLiteralExprs:{out:"273.15+27.0"}> { out: hx.comps::StatusNumber { val: 300.15°F } } }
         R15: kw.cdl::CdlBlock {
           u: hx.comps::StatusBool? <cdlInput, cdlName:"u", cdlType:"Boolean">
           n: kw.cdl.comps::Not? <cdlInstance, cdlName:"n", cdlOf:@kw.cdl::cdl-LogicalNot> { in: hx.comps::StatusBool <link:"u"> { val: "true" } }
         }
         R16: V { w: hx.comps::StatusBool? <cdlInput, cdlName:"w", cdlType:"Boolean">, z: hx.comps::StatusBool? <cdlOutput, cdlName:"z", cdlType:"Boolean", transient, readonly, link:"w", cdlLinkVia:"p2"> }
         R17: kw.cdl::CdlBlock {
           x: hx.comps::StatusNumber? <cdlInput, cdlName:"x", cdlType:"Real">
           der: kw.cdl.comps::Derivative? <cdlInstance, cdlName:"der", cdlOf:@kw.cdl::cdl-RealsDerivative> { k: <link:"der_k.out"> }
           der_k: hx.comps::StatusNumberToNumber? <cdlFeed:"der.k"> { in: <link:"x">, whenNull: 5 }
         }
         R18: kw.cdl::CdlBlock {
           x: hx.comps::StatusNumber? <cdlInput, cdlName:"x", cdlType:"Real">
           a_2: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"a[2]", cdlOf:@kw.cdl::cdl-RealsAbs> { inA: <link:"x"> }
         }
         R24: kw.cdl::CdlBlock {
           x: hx.comps::StatusNumber? <cdlInput, cdlName:"x", cdlType:"Real">
           a_1: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"a[1]", cdlOf:@kw.cdl::cdl-RealsAbs> { inA: <link:"x"> }
           a_2: kw.cdl.comps::Sine? <cdlInstance, cdlName:"a[2]", cdlOf:@kw.cdl::cdl-RealsSin> { inA: <link:"x"> }
         }
         E: kw.cdl::CdlBlock {
           mat: List? <cdlParam, cdlName:"mat", cdlType:"Integer", cdlArraySize:"(:,:)">
           v: List? <cdlInput, cdlName:"v", cdlType:"Boolean", cdlArraySize:"(2)">
           y: hx.comps::StatusBool? <cdlOutput, cdlName:"y", cdlType:"Boolean", transient, readonly, link:"any.y">
           g_1: kw.cdl.comps::BoolDelay? <cdlInstance, cdlName:"g[1]", cdlOf:@kw.cdl::cdl-LogicalTrueDelay> { in: <link:"v[1]">, onDelay: 1sec, offDelay: 0sec }
           g_2: kw.cdl.comps::BoolDelay? <cdlInstance, cdlName:"g[2]", cdlOf:@kw.cdl::cdl-LogicalTrueDelay> { in: <link:"v[2]">, onDelay: 2sec, offDelay: 0sec }
           any: kw.cdl::LogicalMultiOr? <cdlInstance, cdlName:"any", cdlOf:@kw.cdl::cdl-LogicalMultiOr, cdlBind:{nin:"2"}> { u_1: <link:"g_1.out">, u_2: <link:"g_2.out"> }
         }
         R19: S { tim: Number? <cdlParam, cdlName:"tim", cdlType:"Real", cdlUnit:"s"> "15min" }
         R20: S { tim: Number? <cdlParam, cdlName:"tim", cdlType:"Real", cdlUnit:"s", maxVal:"15min"> "1" }
         R21: S { v: List? <cdlInput, cdlName:"v", cdlType:"Real", cdlArraySize:""> }
         R22: kw.cdl::CdlBlock {
           u: hx.comps::StatusBool? <cdlInput, cdlName:"u", cdlType:"Boolean">
           tru: kw.cdl.comps::BoolDelay? <cdlInstance, cdlName:"tru", cdlOf:@kw.cdl::cdl-LogicalTrueDelay> { in: <link:"u">, onDelay: 5sec }
         }
         R23: kw.cdl::CdlBlock {
           u: hx.comps::StatusBool? <cdlInput, cdlName:"u", cdlType:"Boolean">
           hol: kw.cdl.comps::BoolHold? <cdlInstance, cdlName:"hol", cdlOf:@kw.cdl::cdl-LogicalTrueFalseHold> { in: <link:"u">, trueHold: 60sec }
         }
         R8: kw.cdl::CdlBlock {
           a: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"a", cdlOf:@kw.cdl::cdl-RealsAbs>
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

  ** Wrong behaviour caught: MBL's looser bound lost under a tighter one, a
  ** child's bound written as the parameter's, a pressure difference written
  ** as a pressure, a matrix as a vector, or a CDL default the generator wrote
  ** out exported as a binding, and a changed one dropped with it.
  Void testBoundsAndDefaults()
  {
    n := nodes(lib.spec("B"))
    verifyEq(n[".dp"]["S231:min"], 0)
    verifyNull(n[".dp"]["S231:max"])
    verifyEq(n[".dp"]["qudt:isDeltaQuantity"], true)
    verifyEq(n[".v"]["S231:numberDimensions"], 2)
    verifyEq(n[".h1.trueHoldDuration"]["S231:value"], "hol")
    verifyNull(n[".h1.falseHoldDuration"])
    verifyEq(n[".h2.falseHoldDuration"]["S231:value"], 30)
    verifyEq(refs(n[".h1.y"], "isConnectedTo"), ["B.y"])
    verifyEq(refs(n[".h2.y"], "isConnectedTo"), ["B.y"])
  }

  ** Wrong behaviour caught: a composite of the G36 libs that no longer
  ** exports, or that loses its MBL name.
  Void testEveryG36Composite()
  {
    libs := ["kw.cdl.g36.common", "kw.cdl.g36.ahu", "kw.cdl.g36.terminal", "kw.cdl.g36.plant"]
    ns := XetoEnv.cur.resolveNamespace(libs)
    count := 0
    libs.each |name|
    {
      ns.lib(name).specs.each |s|
      {
        if (!s.metaOwn.has("cdlClass") || s.isEnum) return
        graph := (Map[])CdlExport(ns).graph(s)["@graph"]
        verifyEq(graph.first["@id"], "ex:" + s.metaOwn["cdlClass"])
        count++
      }
    }
    verifyEq(count, 189)
  }

  ** Wrong behaviour caught: the elements the generator writes as children of
  ** their own exported as so many instances CDL never declared, a value of
  ** one element lost, a link into or out of one element written to the whole
  ** array, or a matrix with no size exported as a vector.
  Void testElements()
  {
    n := nodes(lib.spec("E"))
    verifyEq(n[".mat"]["S231:numberDimensions"], 2)
    verify(!n[".mat"].containsKey("S231:sizeOfDimensions"))
    verifyEq(refs(n[""], "containsBlock").sort, ["E.any", "E.g"])
    verifyEq(n[".g"]["S231:sizeOfDimensions"], "(2)")
    verifyEq(n[".g.delayTime"]["S231:value"], "{1,2}")
    verifyEq(refs(n[".v%5B2%5D"], "isConnectedTo"), ["g%5B2%5D.u"])
    verifyEq(refs(n[".g%5B2%5D.y"], "isConnectedTo"), ["any.u%5B2%5D"])
    verifyNull(n[".g%5B2%5D.delayTime"])
  }

  ** Wrong behaviour caught: a wire pointing the wrong way, or the Pre a
  ** cdlLoopCut link stands for left out, so the CDL has an algebraic loop.
  Void testWires()
  {
    n := nodes(lib.spec("S"))
    verifyEq(refs(n[".u"], "isConnectedTo"), ["lat.u"])
    verifyEq(refs(n[".lat.y"], "isConnectedTo").sort, ["not1.u", "S.y"].sort)
    verifyEq(refs(n[".not1.y"], "isConnectedTo"), ["pre1.u"])
    verifyEq(refs(n[".pre1.y"], "isConnectedTo"), ["lat.clr"])
    verifyEq(n[".pre1.pre_u_start"]["S231:value"], true)

    n = nodes(lib.spec("V"))
    verifyEq(refs(n[".u"], "isConnectedTo"), ["p2.u"])
    verifyEq(refs(n[".p2.y"], "isConnectedTo"), ["p1.u"])
    verifyEq(refs(n[".p1.y"], "isConnectedTo"), ["V.y"])
    verifyEq(refs(nodes(lib.spec("D"))[".u"], "isConnectedTo").sort, ["der.T", "der.k", "der.u"])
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
    verifyEq(n[""]["S231:label"], "TimeSuppression")
    verifyEq(n[".chaRat"]["LBL:unit"], "s/K")
    verifyEq(n[".chaRat"]["S231:hasUnit"], "s/K")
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
      "R1": ["child a", "kw.cdl.comps::AbsValue", "no CDL class"],
      "R2": ["child a", "kw.cdl.comps::Negative", "kw.cdl.comps::AbsValue"],
      "R3": ["extra", "no CDL class"],
      "R4": ["tru.offDelay", "fixes it at"],
      "R5": ["cdlLoopCut", "no Logical.Pre"],
      "R6": ["k.out", "cdlLiteralUnits"],
      "R7": ["pid.k", "1/4"],
      "R8": ["feed f", "supplies no child"],
      "R9": ["child n", "LogicalNor", "runs on kw.cdl::LogicalNand"],
      "R10": ["parameter day", "hx.comps::RampWaveform", "no CDL enumeration"],
      "R11": ["smp: samplePeriod", "no value"],
      "R12": ["nothing drives", "a.u"],
      "R13": ["nothing drives", "R13.z"],
      "R14": ["k.out", "cdlLiteralUnits"],
      "R15": ["n.in", "both a link and a value"],
      "R16": ["p2.u is driven by both"],
      "R17": ["feed der_k", "whenNull"],
      "R18": ["the elements of a are not every one of its size [2]"],
      "R24": ["the elements of a differ in @type"],
      "R19": ["parameter tim is 15min", "no unit"],
      "R20": ["max of", "15min", "no unit"],
      "R21": ["v is an array with no size"],
      "R22": ["tru.offDelay is not written", "fixes it at 0sec"],
      "R23": ["hol.falseHold is not written", "is not CDL's"],
    ].each |frags, name|
    {
      verifyRefuses(frags, |->Obj?| { return CdlExport(ns).export(lib.spec(name)) })
    }
    verifyRefuses(["not a CDL composite"], |->Obj?| { return CdlExport(ns).export(ns.spec("kw.cdl.comps::AbsValue")) })
  }
}
