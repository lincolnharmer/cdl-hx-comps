//
// Copyright (c) 2027, kW Engineering
// Licensed under the Academic Free License version 3.0
//

using concurrent
using xeto
using haystack
using hxComps

**
** The whole chiller plant controller in each arrangement the docs list, and
** the arrangements MBL's classes leave with something undriven
**
class PlantTest : ResolveTestBase
{
  static const Str top := "kw.cdl.g36.plant::PlantsChillersController"

  override Namespace ns()
  {
    if (plantNs == null) plantNs = XetoEnv.cur.resolveNamespace(["kw.cdl.g36.plant"])
    return plantNs
  }
  private Namespace? plantNs

  ** The parameters of a plant of `n` equal chillers
  static Dict plant(Int n, Bool wse, Str:Obj? more := [:])
  {
    each := |Float x->Obj| { Obj[,].addAll((0..<n).map { Number(x) }) }
    onOff := |Int rows, |Int->Int| on->Obj| { (0..<rows).map |r->Obj| { (0..<n).map |c->Obj| { Number(c < on(r) ? 1 : 0) } } }
    stages := wse ? 2*n + 2 : n + 1
    acc := Str:Obj?[
      "nChi": Number(n), "have_WSE": wse, "have_airCoo": false, "have_parChi": true,
      "chiTyp": (0..<n).map |->Obj| { "PositiveDisplacement" }, "chiDesCap": each(200f), "chiMinCap": each(20f),
      "TChiWatSupMin": each(278.15f), "dTChiMinLif": each(12f), "dTChiMaxLif": each(18f),
      "nChiWatPum": Number(n), "nSenChiWatPum": Number(1), "staMat": onOff(n) |Int r->Int| { r + 1 },
      "minFloSet": each(0.0089f), "maxFloSet": each(0.025f), "nPum_nominal": Number(n),
      "VChiWat_flow_nominal": Number(0.5f), "dpChiWatMax": [Number(68947.6f)], "TPlaChiWatSupMax": Number(291.15f),
      "nConWatPum": Number(n), "have_heaConWatPum": true, "nTowCel": Number(2), "cooTowAppDes": Number(2),
      "watLevMin": Number(0.7f), "watLevMax": Number(1), "TConWatSup_nominal": each(293.15f), "TConWatRet_nominal": each(303.15f),
      "conWatPumStaMat": onOff(stages) |Int r->Int| { wse ? (r + 1) / 2 : r },
      "desConWatPumSpe": (0..<stages).map |r->Obj| { Number(r == 0 ? 0f : 0.5f) },
      "towCelOnSet": (0..<stages).map |r->Obj| { Number(r.min(2)) }]
    if (wse) acc.setAll(["heaExcAppDes": Number(2), "TOutWetDes": Number(288.15f), "VHeaExcDes_flow": Number(0.015f)])
    return Etc.dictFromMap(acc.setAll(more).exclude { it == null })
  }

  ** An air-cooled plant gives the condenser water parameters MBL still reads
  static Dict airCooled(Int n, Str:Obj? more := [:])
  {
    zeros := (0..<n).map |->Obj| { Number(0) }
    return plant(n, false, Str:Obj?["have_airCoo": true, "nTowCel": Number(1), "conWatPumStaMat": (0..n).map |->Obj| { zeros },
      "desConWatPumSpe": (0..n).map |->Obj| { Number(0) }, "towCelOnSet": null, "cooTowAppDes": null, "watLevMin": null, "watLevMax": null,
      "TConWatSup_nominal": null, "TConWatRet_nominal": null].setAll(more))
  }

  Dict run(Dict params) { CdlResolver(ns).resolve(top, params) }

  Bool has(Dict g, Str name) { g[name] is Dict }

  ** Wrong behaviour caught: a number of chillers the controller no longer
  ** resolves for, or one that leaves out a chiller or a pump.
  Void testParallelChillers()
  {
    (1..4).each |n|
    {
      [true, false].each |wse|
      {
        g := run(plant(n, wse))
        (1..n).each |i| { verify(has(g, "yChi_$i") && has(g, "yChiWatPum_$i") && has(g, "yConWatPum_$i"), "$n $i") }
        verify(!has(g, "yChi_${n+1}"))
        verifyEq(has(g, "yWsePumOn"), wse)
      }
    }
  }

  ** Wrong behaviour caught: dedicated condenser water pumps, chillers in
  ** series or an air-cooled plant refused, or given another plant's points.
  Void testOtherArrangements()
  {
    [true, false].each |wse|
    {
      verify(has(run(plant(2, wse, ["have_heaConWatPum": false])), "yConWatPum_2"))
      verify(has(run(plant(2, wse, ["have_parChi": false])), "yChi_2"))
    }
    (1..4).each |n|
    {
      g := run(airCooled(n))
      verify(has(g, "yChi_$n") && !has(g, "yTowFanSpe") && !has(g, "yConWatPum_1"))
    }
  }

  ** Wrong behaviour caught: an arrangement MBL leaves with an input nothing
  ** drives resolved all the same, with that input at its comp's default.
  Void testArrangementsMblDoesNotFinish()
  {
    verifyRefuses(["gai3[1].inA", "nothing drives it"], |->Obj?| { run(plant(2, true, ["chiIsoValTyp": "TwoPosition"])) })
    verifyRefuses(["disChiIsoVal.cloVal[1]", "nothing drives it"], |->Obj?| { run(plant(2, true, ["chiIsoValTyp": "TwoPosition", "have_twoPosEndSwiChiVal": true])) })
    verifyRefuses(["desConWatPumSpe"], |->Obj?| { run(plant(2, false, ["have_fixSpeConWatPum": true, "desConWatPumSpe": null])) })
    verifyRefuses(["conWatPumStaMat"], |->Obj?| { run(airCooled(2, ["conWatPumStaMat": null])) })
  }

  ** Wrong behaviour caught: a loop the engine would run in the order of the
  ** comp ids, or a staging matrix with its rows in one list.
  Void testLoopsAndMatrices()
  {
    g := run(plant(2, true))
    g.each |v, n|
    {
      if (v isnot Dict || ((Dict)v)["cdlPart"] != "pre") return
      verify(((Dict)v)["from"] != null, n)
    }
    verify(has(g, "staSetCon_capReq_pro_ratio_pre"))
    verifyRefuses(["staMat", "takes an array"], |->Obj?| { run(plant(2, true, ["staMat": [Number(1), Number(1)]])) })
  }

  ** Wrong behaviour caught: a class refused for its own default of a
  ** parameter the configuration does not use (PIDWithEnable's Td of 0 on a PI
  ** loop), or a value somebody gave accepted below its bound.
  Void testUnusedDefaultsSkipTheirBounds()
  {
    pid := "kw.cdl.g36.plant::PlantsChillersMinimumFlowBypassController"
    flows := Str:Obj?["minFloSet": [Number(0.1f), Number(0.1f)]]
    CdlResolver(ns).resolve(pid, Etc.dictFromMap(flows))
    verifyRefuses(["Td", "below its minimum"], |->Obj?| { CdlResolver(ns).resolve(pid, Etc.dictFromMap(flows.dup.set("Td", Number(0)))) })
  }

  ** Wrong behaviour caught: an inner signal traced to the wrong comp, or to
  ** the point of another element.
  Void testCarrier()
  {
    r := CdlResolver(ns)
    r.resolve(top, plant(2, true))
    2.times |i| { verifyEq(r.carrier("upProCon.yChi[${i+1}]"), "upProCon_endUp_chiStaHol_${i+1}.out") }
    verifyEq(r.carrier("staSetCon.capReq.y"), "staSetCon_capReq_swi.out")
    verifyEq(r.carrier("wseSta.uPla"), r.carrier("plaEna.yPla"))
    verifyNull(r.carrier("noSuch.y"))
    r.resolve(top, plant(2, false))
    verifyNull(r.carrier("wseSta.uPla"))
  }

  ** Wrong behaviour caught: points in gal/min, °F, psi and kW that change
  ** what the plant computes, by a value, a product or a limit left in SI
  ** beside a converted one. The plant runs two hours both ways, and every
  ** output agrees.
  Void testPointUnits()
  {
    ip := Etc.dictFromMap([
      "TChiWatSup": "°F", "TChiWatRetUp": "°F", "TChiWatRetDow": "°F", "TChiWatEntChi": "°F", "TConWatTowRet": "°F",
      "TConWatSup": "°F", "TOut": "°F", "TEntHex": "°F", "VChiWat_flow": "gal/min", "dpChiWat_remote": "psi", "yChiDem": "kW"])
    si := trace(Etc.dict0)
    ft := trace(ip)
    verify(si.any |x| { x["yChi_1"] == 1f } && si.any |x| { x["yChi_1"] == 0f }, "no chiller starts")
    si.each |x, k| { x.each |v, n| { verify((v - ft[k][n]).abs <= 1e-7f * v.abs.max(1f), "$n at minute $k: $v in SI, ${ft[k][n]} from IP points") } }
  }

  ** The SI value of every output at each minute of two hours of one plant
  private [Str:Float][] trace(Dict pointUnits)
  {
    g := CdlResolver(ns).resolve(top, plant(2, true), Etc.dict1("pointUnits", pointUnits))
    cs := load(g)
    cx := (TestCx)Actor.locals[ActorContext.actorLocalsKey]
    acc := [Str:Float][,]
    c := |Str n->Comp| { cs.root.get(n) }
    unit := |Str n, Str key->Unit?| { u := comp(g, n)[key]?.toStr; return u == null || u == "1" ? null : Unit(u) }
    put := |Str n, Obj v|
    {
      if (v is Bool) { c(n).set("curVal", StatusBool(v, Status.ok)); return }
      f := ((Num)v).toFloat; si := unit(n, "cdlUnit"); pu := unit(n, "pointUnit") ?: si
      c(n).set("curVal", StatusNumber(si == null ? Number(f) : Number(si.convertTo(f, pu), pu), Status.ok))
    }
    fb := Str:Bool[:]
    for (k := 0; k < 720; ++k)
    {
      t := k * 10f
      g.each |v, n|
      {
        if (v isnot Dict || !((Dict)v)["spec"].toStr.contains("PointInput")) return
        put(n, ((Dict)v)["spec"].toStr.contains("Bool") ? (fb[n] == true || n == "uPlaSchEna") : 0)
      }
      ["tChiWatSup": 281.15f, "tChiWatRetUp": 288.15f + t/3600f, "tChiWatRetDow": 287.15f, "tChiWatEntChi": 287f, "tConWatTowRet": 303.15f,
       "tConWatSup": 298.15f, "tOut": 303.15f, "tEntHex": 288f, "phi": 0.6f, "vChiWat_flow": 0.01f + t*1e-6f, "dpChiWat_remote": 30000f + t,
       "dpChiWat_remote_1": 30000f + t, "chiPlaReq": 4f, "tChiWatSupResReq": 3f, "watLev": 0.8f].each |v, n| { if (has(g, n)) put(n, v) }
      cx.now = cx.now + 10sec
      cs.execute
      // each machine reports what the last cycle told it
      ["uChi": "yChi", "uChiWatPum": "yChiWatPum", "uConWatPum": "yConWatPum", "uTowSta": "yTowCel", "uChiWatReq": "yChi", "uConWatReq": "yChi"].each |from, to|
      {
        2.times |i| { o := "${from}_${i+1}"; if (has(g, o)) fb["${to}_${i+1}"] = (c(o).get("in") as StatusBool)?.val ?: false }
      }
      fb["uEcoPum"] = (c("yWsePumOn").get("in") as StatusBool)?.val ?: false
      if (k % 6 != 0) continue
      row := Str:Float[:]
      g.each |v, n|
      {
        if (v isnot Dict || !((Dict)v)["spec"].toStr.contains("PointOutput")) return
        x := c(n).get("in")
        verify(x is StatusVal && ((StatusVal)x).status.isOk, "$n is $x")
        if (x is StatusBool) { row[n] = ((StatusBool)x).val ? 1f : 0f; return }
        num := ((StatusNumber)x).num; si := unit(n, "cdlUnit")
        row[n] = si == null || num.unit == null ? num.toFloat : num.unit.convertTo(num.toFloat, si)
      }
      acc.add(row)
    }
    return acc
  }
}
