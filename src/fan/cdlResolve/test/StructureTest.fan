//
// Copyright (c) 2026, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using xeto
using haystack
using hxComps

**
** Conditions, alternative links, bindings and their conversions, the
** compound gain, Logical.Pre seeds and flattening
**
class StructureTest : ResolveTestBase
{
  static const Str src :=
    Str<|C1: kw.cdl::CdlBlock {
           mode: Bool? <cdlParam, cdlName:"mode", cdlType:"Boolean"> "true"
           u: hx.comps::StatusNumber? <cdlInput, cdlName:"u", cdlType:"Real">
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, link:"a1.out", cdlAltLink:"a1.out,a2.out">
           z: hx.comps::StatusNumber? <cdlOutput, cdlName:"z", cdlType:"Real", cdlCondition:"mode", transient, readonly, link:"a1.out">
           a1: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"a1", cdlOf:@kw.cdl::cdl-RealsAbs, cdlCondition:"mode"> { inA: <link:"u"> }
           a2: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"a2", cdlOf:@kw.cdl::cdl-RealsAbs, cdlCondition:"not mode"> { inA: <link:"u"> }
         }
         C2: kw.cdl::CdlBlock {
           u: hx.comps::StatusNumber? <cdlInput, cdlName:"u", cdlType:"Real">
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, cdlAltLink:"a1.out,a2.out">
           a1: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"a1", cdlOf:@kw.cdl::cdl-RealsAbs> { inA: <link:"u"> }
           a2: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"a2", cdlOf:@kw.cdl::cdl-RealsAbs> { inA: <link:"u"> }
         }
         B1: kw.cdl::CdlBlock {
           delay: Number? <cdlParam, cdlName:"delay", cdlType:"Real", cdlUnit:"s", quantity:"time", unit:"sec"> "120"
           u: hx.comps::StatusBool? <cdlInput, cdlName:"u", cdlType:"Boolean">
           y: hx.comps::StatusBool? <cdlOutput, cdlName:"y", cdlType:"Boolean", transient, readonly, link:"tru.out">
           tru: kw.cdl.comps::BoolDelay? <cdlInstance, cdlName:"tru", cdlOf:@kw.cdl::cdl-LogicalTrueDelay, cdlBind:{delayTime:"delay"}> { in: <link:"u"> }
           pid: kw.cdl.comps::CdlPid? <cdlInstance, cdlName:"pid", cdlOf:@kw.cdl::cdl-RealsPid, cdlBind:{controllerType:"Buildings.Controls.OBC.CDL.Types.SimpleController.P", k:"0.5", ti:"delay*2.5"}>
         }
         B2: kw.cdl::CdlBlock {
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, link:"abs.out">
           abs: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"abs", cdlOf:@kw.cdl::cdl-RealsAbs, cdlBind:{k:"1"}>
         }
         S1: kw.cdl::CdlBlock {
           u: hx.comps::StatusBool? <cdlInput, cdlName:"u", cdlType:"Boolean">
           y: hx.comps::StatusBool? <cdlOutput, cdlName:"y", cdlType:"Boolean", transient, readonly, link:"lat.out">
           lat: kw.cdl.comps::SetResetLatch? <cdlInstance, cdlName:"lat", cdlOf:@kw.cdl::cdl-LogicalLatch> {
             in: <link:"u">
             inClear: <link:"not1.out", cdlLoopCut, cdlLinkVia:"pre1">
           }
           not1: kw.cdl.comps::Not? <cdlInstance, cdlName:"not1", cdlOf:@kw.cdl::cdl-LogicalNot> { in: <link:"lat.out"> }
           pre1: kw.cdl::CdlWire? <cdlInstance, cdlName:"pre1", cdlOf:@kw.cdl::cdl-LogicalPre, cdlBind:{pre_u_start:"true"}>
         }
         F1: kw.cdl::CdlBlock {
           u: hx.comps::StatusNumber? <cdlInput, cdlName:"u", cdlType:"Real">
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, link:"a.out">
           a: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"a", cdlOf:@kw.cdl::cdl-RealsAbs> { inA: <link:"u"> }
         }
         F2: kw.cdl::CdlBlock {
           u: hx.comps::StatusNumber? <cdlInput, cdlName:"u", cdlType:"Real">
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, link:"inn.y">
           z: hx.comps::StatusNumber? <cdlOutput, cdlName:"z", cdlType:"Real", transient, readonly, link:"neg.out">
           inn: F1? <cdlInstance, cdlName:"inn"> { u: <link:"u"> }
           neg: kw.cdl.comps::Negative? <cdlInstance, cdlName:"neg", cdlOf:@kw.cdl::cdl-RealsAbs> { inA: <link:"inn.y"> }
         }
         F3: kw.cdl::CdlBlock {
           u: hx.comps::StatusNumber? <cdlInput, cdlName:"u", cdlType:"Real">
           inn: F1? <cdlInstance, cdlName:"inn"> { u: <link:"u"> }
           inn_a: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"inn_a", cdlOf:@kw.cdl::cdl-RealsAbs> { inA: <link:"u"> }
         }
         F4: kw.cdl::CdlBlock {
           u: hx.comps::StatusNumber? <cdlInput, cdlName:"u", cdlType:"Real">
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, link:"inn.y">
           inn: F1? <cdlInstance, cdlName:"inn">
         }
         S2: kw.cdl::CdlBlock {
           u: hx.comps::StatusBool? <cdlInput, cdlName:"u", cdlType:"Boolean">
           y: hx.comps::StatusBool? <cdlOutput, cdlName:"y", cdlType:"Boolean", transient, readonly, link:"lat.out">
           lat: kw.cdl.comps::SetResetLatch? <cdlInstance, cdlName:"lat", cdlOf:@kw.cdl::cdl-LogicalLatch> {
             in: <link:"u">
             inClear: <link:"not1.out", cdlLoopCut, cdlLinkVia:"pre1">
           }
           not1: kw.cdl.comps::Not? <cdlInstance, cdlName:"not1", cdlOf:@kw.cdl::cdl-LogicalNot> { in: <link:"lat.out"> }
           pre1: kw.cdl::CdlWire? <cdlInstance, cdlName:"pre1", cdlOf:@kw.cdl::cdl-LogicalPre>
         }
         S3: kw.cdl::CdlBlock {
           u: hx.comps::StatusNumber? <cdlInput, cdlName:"u", cdlType:"Real">
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, link:"sum.out">
           sum: kw.cdl.comps::Add? <cdlInstance, cdlName:"sum", cdlOf:@kw.cdl::cdl-RealsAdd> { inA: <link:"abs1.out">, inB: <link:"abs2.out"> }
           abs1: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"abs1", cdlOf:@kw.cdl::cdl-RealsAbs> { inA: <link:"u"> }
           abs2: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"abs2", cdlOf:@kw.cdl::cdl-RealsAbs> { inA: <link:"del.out"> }
           del: kw.cdl.comps::UnitDelay? <cdlInstance, cdlName:"del", cdlOf:@kw.cdl::cdl-DiscreteUnitDelay, cdlBind:{samplePeriod:"2", y_start:"0"}> { in: <link:"sum.out", cdlLoopCut> }
         }
         S4: kw.cdl::CdlBlock {
           u: hx.comps::StatusBool? <cdlInput, cdlName:"u", cdlType:"Boolean">
           y: hx.comps::StatusBool? <cdlOutput, cdlName:"y", cdlType:"Boolean", transient, readonly, link:"and1.out">
           and1: kw.cdl.comps::And? <cdlInstance, cdlName:"and1", cdlOf:@kw.cdl::cdl-LogicalAnd> { inA: <link:"u">, inB: <link:"not1.out"> }
           not1: kw.cdl.comps::Not? <cdlInstance, cdlName:"not1", cdlOf:@kw.cdl::cdl-LogicalNot> { in: <link:"u", cdlLoopCut, cdlLinkVia:"pre1"> }
           pre1: kw.cdl::CdlWire? <cdlInstance, cdlName:"pre1", cdlOf:@kw.cdl::cdl-LogicalPre>
         }
         S5: kw.cdl::CdlBlock {
           y: hx.comps::StatusBool? <cdlOutput, cdlName:"y", cdlType:"Boolean", transient, readonly, link:"not1.out", cdlLoopCut, cdlLinkVia:"pre1">
           not1: kw.cdl.comps::Not? <cdlInstance, cdlName:"not1", cdlOf:@kw.cdl::cdl-LogicalNot> { in: <link:"con.out"> }
           con: hx.comps::BoolConst? <cdlInstance, cdlName:"con", cdlOf:@kw.cdl::cdl-LogicalSourcesConstant> { out: hx.comps::StatusBool { val: "true" } }
           pre1: kw.cdl::CdlWire? <cdlInstance, cdlName:"pre1", cdlOf:@kw.cdl::cdl-LogicalPre, cdlBind:{pre_u_start:"true"}>
         }
         S6: kw.cdl::CdlBlock {
           y: hx.comps::StatusBool? <cdlOutput, cdlName:"y", cdlType:"Boolean", transient, readonly, link:"inn.y">
           inn: S5? <cdlInstance, cdlName:"inn">
         }
         S7: kw.cdl::CdlBlock {
           y: hx.comps::StatusBool? <cdlOutput, cdlName:"y", cdlType:"Boolean", transient, readonly, link:"a.out">
           a: kw.cdl.comps::Not? <cdlInstance, cdlName:"a", cdlOf:@kw.cdl::cdl-LogicalNot> { in: <link:"b.out"> }
           b: kw.cdl.comps::Not? <cdlInstance, cdlName:"b", cdlOf:@kw.cdl::cdl-LogicalNot> { in: <link:"a.out"> }
         }
         C3: kw.cdl::CdlBlock {
           mode: Bool? <cdlParam, cdlName:"mode", cdlType:"Boolean"> "true"
           u: hx.comps::StatusNumber? <cdlInput, cdlName:"u", cdlType:"Real">
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, link:"a1.out", cdlAltLink:"a1.out,a2.out">
           a1: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"a1", cdlOf:@kw.cdl::cdl-RealsAbs, cdlCondition:"mode and false"> { inA: <link:"u"> }
           a2: kw.cdl.comps::AbsValue? <cdlInstance, cdlName:"a2", cdlOf:@kw.cdl::cdl-RealsAbs, cdlCondition:"not mode"> { inA: <link:"u"> }
         }
         P5: kw.cdl::CdlBlock {
           n: Number? <cdlParam, cdlName:"n", cdlType:"Real"> "1"
           q: Number <cdlParam, cdlName:"q", cdlType:"Real", cdlEnable:"n">
           y: hx.comps::StatusNumber? <cdlOutput, cdlName:"y", cdlType:"Real", transient, readonly, link:"k.out">
           k: hx.comps::NumberConst? <cdlInstance, cdlName:"k", cdlOf:@kw.cdl::cdl-RealsSourcesConstant, cdlBind:{k:"n"}>
         }
         |>

  Lib lib() { if (libRef == null) libRef = temp(src); return libRef }
  private Lib? libRef

  ** Wrong behaviour caught: a child whose condition is false still emitted,
  ** an output of a removed connector still emitted, or the alternative
  ** driver chosen by order instead of by presence.
  Void testConditionsAndAltLinks()
  {
    g := resolve(lib, "C1")
    verifyEq(compNames(g), ["a1", "u", "y", "z"])
    verifyEq(linkOf(g, "y", "in"), "a1.out")
    g = resolve(lib, "C1", Etc.dict1("mode", false))
    verifyEq(compNames(g), ["a2", "u", "y"])
    verifyEq(linkOf(g, "y", "in"), "a2.out")
    verifyRefuses(["output connector y", "more than one of its alternative drivers", "a1.out, a2.out"], |->Obj?| { return resolve(lib, "C2") })
  }

  ** Wrong behaviour caught: a seconds value written to a Duration slot as a
  ** bare number, an enumeration key not mapped to the comp's key, a Float
  ** slot given a Number, a class's fixed slot left at the comp default
  ** (offDelay 1sec), or a binding naming no parameter accepted.
  Void testBindingsAndConversions()
  {
    g := resolve(lib, "B1", Etc.dict1("delay", Number(60f)))
    verifyEq(comp(g, "tru")["onDelay"], 1min)
    verifyEq(comp(g, "tru")["offDelay"], 0sec)
    verifyEq(comp(g, "pid")["controllerType"].toStr, "p")
    verifyEq(comp(g, "pid")["k"], 0.5f)
    verifyEq(comp(g, "pid")["ti"], 150sec)
    verifyRefuses(["abs: the binding k is not a parameter", "Reals.Abs"], |->Obj?| { return resolve(lib, "B2") })
  }

  ** Wrong behaviour caught: a Logical.Pre left as a plain link, which closes
  ** a loop the engine cannot order; its pre_u_start dropped, or written as
  ** false when it is true.
  Void testPre()
  {
    g := resolve(lib, "S1")
    verifyEq(linkOf(g, "lat", "inClear"), "pre1.out")
    verifyEq(linkOf(g, "lat", "in"), "u.curVal")
    pre := comp(g, "pre1")
    verifyEq(pre["spec"], Ref("kw.cdl.comps::BoolPre"))
    verifyEq(pre["cdlPath"], "pre1")
    verifyEq(pre["from"], "not1.out")
    verifyEq(pre["initOut"], true)
    verifyNull(pre["links"])
    cs := load(g)
    (cs.root.get("u") as Comp).set("curVal", StatusBool(false, Status.ok))
    execute(cs)
    // the loop has a value on the first execute, from pre_u_start
    verifyEq((cs.root.get("lat") as Comp).get("inClear"), StatusBool(true))
    verifyEq((cs.root.get("lat") as Comp).get("out"), StatusBool(false))
  }

  ** Wrong behaviour caught: a Pre fed by an input connector, which the host
  ** sets before the cycle, giving the new value with no delay.
  Void testPreOfAnInput()
  {
    g := resolve(lib, "S4")
    verifyEq(comp(g, "pre1")["from"], "u_pass.out")
    cs := load(g)
    acc := StrBuf()
    "01110111".each |ch|
    {
      (cs.root.get("u") as Comp).set("curVal", StatusBool(ch == '1'))
      execute(cs)
      acc.add(((StatusBool)(cs.root.get("y") as Comp).get("in")).bool ? "1" : "0")
    }
    // y = u and not pre(u), the rises of u
    verifyEq(acc.toStr, "01000100")
  }

  ** Wrong behaviour caught: the Pre behind an output connector dropped, or
  ** its pre_u_start lost, at the root or in a nested composite.
  Void testPreOnAnOutput()
  {
    verifyEq(comp(resolve(lib, "S5"), "pre1")["initOut"], true)
    verifyEq(comp(resolve(lib, "S6"), "inn_pre1")["initOut"], true)
  }

  ** Wrong behaviour caught: a loop nothing breaks resolved without a word,
  ** to run in the order of its comp ids.
  Void testUnbrokenLoopRefuses()
  {
    verifyRefuses(["loop", "a", "b", "no Logical.Pre or UnitDelay"], |->Obj?| { return resolve(lib, "S7") })
  }

  ** Wrong behaviour caught: a loop through a UnitDelay that runs in the order
  ** of the comp ids, so the same sequence gives other values under other ids.
  Void testLoopSameForEveryId()
  {
    traces := Str[,]
    20.times |n|
    {
      g := resolve(lib, "S3", Etc.dict0, Etc.dict1("id", "x" + (n * 7919)))
      verifyEq(linkOf(g, "del", "in"), "sum_pre.out")
      verifyEq(comp(g, "sum_pre")["spec"], Ref("kw.cdl.comps::NumberPre"))
      cs := load(g)
      acc := Str[,]
      8.times |k|
      {
        (cs.root.get("u") as Comp).set("curVal", StatusNumber(Number(k + 1)))
        execute(cs)
        acc.add(((StatusNumber)(cs.root.get("y") as Comp).get("in")).num.toStr)
      }
      traces.add(acc.join(","))
    }
    // the delay samples every other step: y = u + y two steps before
    verifyEq(traces.unique, ["1,2,3,6,7,12,13,20"])
  }

  ** Wrong behaviour caught: a nested composite left as a comp, a composite
  ** slot left on the path so a value waits a cycle per boundary, or a comp
  ** named by its leaf so two instances collide.
  Void testFlatten()
  {
    g := resolve(lib, "F2")
    verifyEq(compNames(g), ["inn_a", "neg", "u", "y", "z"])
    verifyEq(comp(g, "inn_a")["cdlPath"], "inn.a")
    verifyEq(comp(g, "inn_a")["spec"], Ref("kw.cdl.comps::AbsValue"))
    verifyEq(linkOf(g, "inn_a", "inA"), "u.curVal")
    verifyEq(linkOf(g, "neg", "inA"), "inn_a.out")
    verifyEq(linkOf(g, "y", "in"), "inn_a.out")
    cs := load(g)
    (cs.root.get("u") as Comp).set("curVal", StatusNumber(Number(-3f), Status.ok))
    execute(cs)
    verifyEq(((StatusNumber)(cs.root.get("z") as Comp).get("in")).num, Number(-3f))
    verifyEq(((Comp)cs.root.get("inn_a")).id, Ref("cdl-inn_a"))
  }

  ** Wrong behaviour caught: two instance paths flattening to one name, the
  ** second silently replacing the first.
  Void testNameCollisionRefuses()
  {
    verifyRefuses(["inn.a", "inn_a", "both flatten"], |->Obj?| { return resolve(lib, "F3") })
  }

  ** Wrong behaviour caught: a nested composite's input that nothing drives
  ** left as an unlinked comp slot, which CDL forbids and the root refuses.
  Void testUndrivenNestedInputRefuses()
  {
    verifyRefuses(["inn.u", "nothing drives"], |->Obj?| { return resolve(lib, "F4") })
  }

  ** Wrong behaviour caught: a Pre with no pre_u_start seeding true, where
  ** CDL's default is false.
  Void testPreDefaultsFalse()
  {
    g := resolve(lib, "S2")
    verifyEq(comp(g, "pre1")["initOut"], false)
  }

  ** Wrong behaviour caught: a sink none of whose alternative drivers is
  ** present falling back to its primary link instead of refusing.
  Void testNoAlternativePresentRefuses()
  {
    verifyRefuses(["output connector y", "none of its alternative drivers is present"], |->Obj?| { return resolve(lib, "C3") })
  }

  ** Wrong behaviour caught: an enable condition that is not a Boolean read
  ** as false, so a required parameter is silently exempted.
  Void testEnableMustBeBoolean()
  {
    verifyRefuses(["parameter q"], |->Obj?| { return resolve(lib, "P5") })
  }
}
