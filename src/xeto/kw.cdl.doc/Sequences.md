<!--
title:      Sequences
author:     Lincoln Harmer
created:    31 Oct 2026
copyright:  Copyright (c) 2026, kW Engineering
license:    Licensed under the Academic Free License version 3.0
-->

# Overview

The Guideline 36 sequences are CDL composites. Each MBL composite under `Buildings.Controls.OBC.ASHRAE.G36` becomes one spec that subtypes `kw.cdl::CdlBlock`. Its name joins the MBL package path and class, with acronyms case-folded, so `TerminalUnits.CoolingOnly.Controller` is `TerminalUnitsCoolingOnlyController` and `AHUs.MultiZone.VAV.Controller` is `AhusMultiZoneVavController`.

The generator in `src/gen` writes every composite from modelica-json's output for its MBL class. See [Intro](Intro.md#source) for how it is pinned and run.

| Library | Composites | Also holds |
|-|-|-|
| `kw.cdl.g36.common` | 14 | 10 enumerations, 4 constant packages |
| `kw.cdl.g36.ahu` | 42 | |
| `kw.cdl.g36.terminal` | 60 | |
| `kw.cdl.g36.plant` | 73 | 4 enumerations, 1 constant package |

The first three come from MBL 14.0.0. The plant comes from a later commit, and has a section of its own: [The chiller plant](#the-chiller-plant).

# A composite

A composite has these kinds of slot:
- **Parameters**, marked `cdlParam`. They are plain `Number`, `Bool`, `Int`, `List` or enumeration slots carrying MBL's default.
- **Connectors**, marked `cdlInput` or `cdlOutput`. A scalar connector rides an `hx.comps` status type, `StatusNumber` or `StatusBool`. A vector connector is a `List`. Each keeps its CDL name in `cdlName`.
- **Children**, marked `cdlInstance`. An elementary child is typed as the comp that runs it, of `kw.cdl.comps` or `hx.comps`, or as the `kw.cdl` spec of an array, composed or link class, and `cdlOf` names its `CdlClass` instance. A composite child is typed as its G36 spec and has no `cdlOf`.
- **Feeds**, marked `cdlFeed`. These are comps the generator adds beside a child to supply a parameter or carry a signal.

Links are `sys.comp` `link` meta on a child's sink slots. On a comp child, sink and source are the comps' slot names (`inA`, `inB`, `out`), not CDL names. On a composite child they are the child's connectors in Xeto slot names, and a source may be one of the composite's own connectors, such as `tSet`.

An abridged example from `kw.cdl.g36.common`, `GenericTimeSuppression`:

```
GenericTimeSuppression: kw.cdl::CdlBlock <cdlClass:"Buildings.Controls.OBC.ASHRAE.G36.Generic.TimeSuppression"> {
  // Gain factor to calculate suppression time based on the change of the setpoint, seconds per Kelvin. ...
  chaRat: Number? <cdlParam, cdlName:"chaRat", cdlType:"Real", cdlUnit:"s/K", cdlValueInReference:"true"> "540"
  // Near zero temperature difference, below which the difference will be seen as zero
  dTHys: Number? <cdlParam, cdlName:"dTHys", cdlType:"Real", cdlUnit:"K", cdlQuantityKind:"TemperatureDifference", cdlDelta, cdlTab:"Advanced", cdlValueInReference:"false"> "0.25"
  // Maximum suppression time. ...
  maxTim: Number? <cdlParam, cdlName:"maxTim", cdlType:"Real", cdlUnit:"s", cdlQuantityKind:"Time", quantity:"time", unit:"sec", cdlValueInReference:"true"> "1800"
  // Zone temperature
  tZon: hx.comps::StatusNumber? <cdlInput, cdlName:"TZon", cdlType:"Real", cdlUnit:"K", cdlQuantityKind:"ThermodynamicTemperature", quantity:"temperature", cdlPointSpec:ph.points::ZoneAirTempSensor, cdlPointScope:"zone">
  // True when there is no setpoint change, or suppression time has passed after setpoint change
  yAftSup: hx.comps::StatusBool? <cdlOutput, cdlName:"yAftSup", cdlType:"Boolean", transient, readonly, link:"pasSupTim.out">
  // Check if there is setpoint change
  greThr: kw.cdl.comps::GreaterThanHys? <cdlInstance, cdlName:"greThr", cdlOf:@kw.cdl::cdl-RealsGreaterThreshold, cdlBind:{h:"0.5*dTHys", t:"dTHys"}, cdlFinalBind:"h,t"> {
    inB: <link:"greThr_t.out">
    inA: <link:"abs1.out">
  }
  // Maximum suppression time
  maxSupTim: hx.comps::NumberConst? <cdlInstance, cdlName:"maxSupTim", cdlOf:@kw.cdl::cdl-RealsSourcesConstant, cdlBind:{k:"maxTim"}, cdlFinalBind:"k">
  // Ignore the first sampling period
  truDel: kw.cdl.comps::BoolDelay? <cdlInstance, cdlName:"truDel", cdlOf:@kw.cdl::cdl-LogicalTrueDelay, cdlBind:{delayTime:"samplePeriod"}, cdlFinalBind:"delayOnInit,delayTime"> {
    delayOnInit: "true"
    offDelay: 0sec
    in: <link:"con1.out">
  }
  // Delay value to record input value
  uniDel: kw.cdl.comps::UnitDelay? <cdlInstance, cdlName:"uniDel", cdlOf:@kw.cdl::cdl-DiscreteUnitDelay, cdlBind:{samplePeriod:"samplePeriod"}, cdlFinalBind:"samplePeriod"> {
    in: <link:"samSet.out", cdlLoopCut>
  }
  greThr_t: hx.comps::NumberConst? <cdlFeed:"greThr.t">
}
```

Reading it:
- `greThr` runs CDL `Reals.GreaterThreshold` on `kw.cdl.comps::GreaterThanHys`. Its CDL input `u` is the comp's `inA`.
- `greThr`'s threshold `t` is bound to the expression `dTHys`. The class feeds `t` into the comp's `inB`, so the generator adds the feed `greThr_t`, a `NumberConst`, and links it. The resolver writes the bound value on the feed.
- `maxSupTim` is a constant comp. Its `k` is bound to the parameter `maxTim`, and MBL marks that binding final.
- `truDel` carries literals on its comp slots. `delayOnInit` is a binding MBL writes as a literal. `offDelay: 0sec` is a value the class always fixes.
- `uniDel`'s input link carries `cdlLoopCut`, because `Discrete.UnitDelay` breaks a loop.
- The composite's own output `yAftSup` links to the `out` slot of the `pasSupTim` child.

# Bindings

A child's CDL bindings take one of two forms:
- **A literal** is written as the comp slot's value, with its SI unit in `cdlLiteralUnits` (see [Units](Units.md)).
- **An expression** in the composite's parameters stays in `cdlBind`, keyed by CDL parameter with its first letter lowered. It resolves when the sequence is instantiated.

Where an instance leaves a parameter unbound, the generator writes the CDL default and names the parameter in `cdlDefaulted`. A composite child takes its bindings in `cdlBind` too:

```
conLoo: kw.cdl.g36.common::ThermalZonesControlLoops? <cdlInstance, cdlName:"conLoo", cdlBind:{tiCooCon:"TiCooCon", tiHeaCon:"TiHeaCon", dTHys:"dTHys", kCooCon:"kCooCon", kHeaCon:"kHeaCon", looHys:"looHys", timChe:"timChe"}, ...>
```

# Conditions and alternative links

A conditional child or connector carries its guard in `cdlCondition`, as a CDL expression of the composite's parameters. Where a sink is driven by one of several conditional sources, its link is `cdlAltLink`. In a valid configuration exactly one of the sources is present. From `TerminalUnitsCoolingOnlyController`, abridged:

```
minFlo: kw.cdl.g36.common::VentilationZonesTitle24Setpoints? <cdlInstance, cdlName:"minFlo", ..., cdlCondition:"venStd == Buildings.Controls.OBC.ASHRAE.G36.Types.VentilationStandard.California_Title_24">
setPoi: kw.cdl.g36.common::VentilationZonesAshrae62_1Setpoints? <cdlInstance, cdlName:"setPoi", ..., cdlCondition:"venStd == Buildings.Controls.OBC.ASHRAE.G36.Types.VentilationStandard.ASHRAE62_1">
actAirSet: kw.cdl.g36.terminal::TerminalUnitsCoolingOnlySubsequencesActiveAirFlow? <cdlInstance, cdlName:"actAirSet", cdlBind:{vCooMax_flow:"VCooMax_flow"}, cdlFinalBind:"vCooMax_flow"> {
  vOccMin_flow: <cdlAltLink:"minFlo.vOccZonMin_flow,setPoi.vOccZonMin_flow">
  uOpeMod: <link:"uOpeMod">
}
```

`venStd` picks one ventilation standard, so exactly one of `minFlo` and `setPoi` is present, and `actAirSet.vOccMin_flow` reads from that one.

# Arrays and expansion

Seven air-side composites and most of the plant's carry `cdlExpand`. Each holds a vector connector, a vectorized child or an array class child, and its sizes are parameters such as the number of zones. They expand when a sequence is instantiated for a building:
- a vector connector becomes numbered scalar connectors;
- a vectorized child becomes one child per element;
- an array class child expands onto existing comps, as [Blocks](Blocks.md) describes.

A vectorized child carries its size in `cdlArraySize`. An array class child is typed as its `kw.cdl` spec:

```
mulMax: kw.cdl::RealsMultiMax? <cdlInstance, cdlName:"mulMax", cdlOf:@kw.cdl::cdl-RealsMultiMax, cdlBind:{nin:"nZon"}, cdlFinalBind:"nin"> {
```

A link into one element of a child's vector input, CDL's `connect(T2, seq.TZon[2])`, is a slot in the child's body named after the element, the way the expansion names it: `tZon_2` for `TZon[2]`, `k_1_2` for a two-dimensional `k[1,2]`. It carries the same `link`, `cdlAltLink` and `cdlLoopCut` meta as a link into a whole connector. A Xeto slot name holds no brackets, so the index cannot stay in it. An element source keeps its index in the link text instead, as in `link:"sel.y[2]"`. The generator refuses an element link whose index is not integer literals, whose index count differs from the connector's dimensions, or whose element slot is already a slot of the child's class. From the array test fixture's `ArrWrap`, abridged:

```
seq: example::ArrSum? <cdlInstance, cdlName:"seq", cdlBind:{nZon:"3"}> {
  tZon_1: <link:"t1">
  tZon_2: <link:"t2">
  tZon_3: <link:"t3">
}
```

A link into one element of a vectorized child, CDL's `connect(a1, sub1[1].u1)` for `sub1[2]`, unrolls that child. Every element of a vectorized child shares one body, so the generator writes one scalar child per element instead. The elements are named and ordered as the resolver names the elements it expands: `sub1_1` and `sub1_2`, row by row, and `x_1_2` for two dimensions. Each carries its CDL name and its own element's bindings. A brace literal such as `k={1.5,2}` gives each element its item. A scalar, an `each` modifier or a `fill` of the child's size gives every element the same value. Every connect that touches the child moves onto its elements. `sub1[1].u1` becomes `sub1_1.u1`, and a whole-vector `connect(v, sub1.u2)` becomes one link per element, from `v[1]` into `sub1_1.u2` and from `v[2]` into `sub1_2.u2`:

```
sub1_1: kw.cdl.comps::Subtract? <cdlInstance, cdlName:"sub1[1]", cdlOf:@kw.cdl::cdl-RealsSubtract> {
  inA: <link:"a1">
  inB: <link:"v[1]">
}
```

The unroll spreads along whole-vector connects. A vectorized child that one joins to an unrolled child, `connect(sub1.y, abs2.u)` for `abs2[2]`, unrolls too, and so does any child joined to it, until no more join. `sub1_1.y` then links into `abs2_1.u`. A child whose elements are only read, or that joins only children left vectorized, is not unrolled. A link out of one element keeps its index in the link text, as in `link:"mul[1].out"`, and the resolver reads it from that element. What the generator cannot split or write refuses the class by name, naming the connect, so no link is lost: a size that is no integer literal, a binding that may be an array, or a link into one element of the class's own output.

The resolver reads every one of these forms: `mul[1].out`, `v[1]`, `sel.y[2]` and a body slot such as `tZon_2`. The plant uses them all. No air-side composite does.

# Top-level composites

21 air-side composites are top level: no other composite nests them. They are what a building instantiates. The seven air-side composites that carry `cdlExpand` are all among them. In the plant, `kw.cdl.g36.plant::PlantsChillersController` is the one to instantiate, and most of the composites inside it expand too.

| Composite | `cdlExpand` |
|-|-|
| `kw.cdl.g36.ahu::AhusMultiZoneVavController` | |
| `kw.cdl.g36.ahu::AhusSingleZoneVavController` | |
| `kw.cdl.g36.ahu::FanCoilUnitsController` | |
| `kw.cdl.g36.ahu::AhusMultiZoneVavSetPointsOutdoorAirFlowAshrae62_1SumZone` | yes |
| `kw.cdl.g36.ahu::AhusMultiZoneVavSetPointsOutdoorAirFlowTitle24SumZone` | yes |
| `kw.cdl.g36.ahu::AhusMultiZoneVavSetPointsReliefFanGroup` | yes |
| `kw.cdl.g36.ahu::AhusSingleZoneVavSetPointsReliefFanGroup` | yes |
| `kw.cdl.g36.common::ThermalZonesAlarms` | |
| `kw.cdl.g36.common::ZoneGroupsGroupStatus` | yes |
| `kw.cdl.g36.common::ZoneGroupsZoneGroupSystem` | yes |
| `kw.cdl.g36.common::ZoneGroupsZoneStatusDuplicator` | yes |
| `kw.cdl.g36.terminal::TerminalUnitsCoolingOnlyController` | |
| `kw.cdl.g36.terminal::TerminalUnitsDualDuctColdDuctMinController` | |
| `kw.cdl.g36.terminal::TerminalUnitsDualDuctMixConDischargeSensorController` | |
| `kw.cdl.g36.terminal::TerminalUnitsDualDuctMixConInletSensorController` | |
| `kw.cdl.g36.terminal::TerminalUnitsDualDuctSnapActingController` | |
| `kw.cdl.g36.terminal::TerminalUnitsParallelFanCVFController` | |
| `kw.cdl.g36.terminal::TerminalUnitsParallelFanVVFController` | |
| `kw.cdl.g36.terminal::TerminalUnitsReheatController` | |
| `kw.cdl.g36.terminal::TerminalUnitsSeriesFanCVFController` | |
| `kw.cdl.g36.terminal::TerminalUnitsSeriesFanVVFController` | |

The air-side controllers have no arrays. The multiple-zone controller takes zone totals through scalar connectors, such as `VSumAdjPopBreZon_flow` and `uZonTemResReq`, which are computed outside it. The SumZone composites compute the airflow totals.

# The chiller plant

`kw.cdl.g36.plant` holds LBNL's Guideline 36 chiller plant: the `Plants.Chillers` package of MBL. It has 73 composites: the package's 71 and the two shared classes they use. `PlantsChillersController` is the whole plant. It enables the plant, resets the chilled water supply temperature and differential pressure, stages the chillers up and down, and runs the chilled water pumps, the condenser water pumps, the minimum flow bypass, the cooling towers and a waterside economizer.

Three things to know before you use it:
- **It is for primary-only plants.** LBNL has not written the secondary pumps, rotation of lead and lag equipment, or the handling of a chiller that fails.
- **It comes from MBL's master branch, not from a release.** The commit is `a81f60ac` of 23 December 2026. In 14.0.0 the condenser water pump controller does not pass the number of chillers to one of its subsequences. MBL fixed that after the release (issue #4934). No other plant class differs in its parameters, connectors, instances or connections.
- **It was checked by replay, not on a real plant.** [Resolver](Resolver.md#validation) has the results.

## Arrangements

The resolver was run on the controller in these arrangements. Each gives a graph, and each needs the plant's own parameter values.

| Arrangement | Chillers resolved |
|-|-|
| Water-cooled, parallel chillers, headered pumps, with a waterside economizer | 1, 2, 3, 4 |
| The same without an economizer | 1, 2, 3, 4 |
| Dedicated condenser water pumps, with and without an economizer | 2, and 4 without one |
| Chillers in series, with and without an economizer | 2 |
| Air-cooled | 1, 2, 3, 4, and 2 in series |

With two parallel chillers these options resolve too: two remote pressure sensors, a local pressure sensor, a bypass valve at the economizer, a close coupled plant, valve position feedback, head pressure control by the chiller or none, pony chillers, each chiller type, and tower isolation valves at the inlet or at both ends, with or without end switches.

MBL validates the whole controller in one of these only: two parallel chillers, headered pumps and an economizer. So only that one was checked against MBL as a whole.

A graph is not a promise that LBNL finished the sequence. The documentation of MBL's own controller lists what it leaves out. Chiller staging and the chilled water pumps are "not implemented" there for chillers in series, and staging is not for dedicated pumps. Those arrangements resolve, because MBL's classes connect. Read MBL's table first.

These do not resolve. The resolver names the input or the parameter that is missing:
- **Two-position chilled water isolation valves** (`chiIsoValTyp` of `TwoPosition`), with or without end switches. Only modulating valves work.
- **An air-cooled plant with `nConWatPum`, `conWatPumStaMat` or `desConWatPumSpe` left out.** Give the two arrays as zeros of the right size.
- **Fixed speed condenser water pumps with `desConWatPumSpe` left out.**
- **Fixed speed condenser water pumps with an economizer**, unless the plant has no head pressure control (`chiHeaPreCon` of `NotRequired`).
- **Tower isolation valves with end switches at the outlet only.** MBL's own dialog offers the outlet valves only beside the inlet ones.

## Size

With an economizer, two chillers resolve to 2977 comps and 4357 links, and four chillers to 4348 comps and 6448 links. On stock Haxall 4.0.7 one cycle took about 0.7 ms with two chillers and 0.8 ms with four, on one core of a cloud machine. Resolving took under half a second once the process was warm, and up to about two seconds the first time.

## What the library carries itself

The plant library does not depend on `kw.cdl.g36.common`. It carries the two shared classes the plant uses, as its own MBL commit has them:

| Spec | MBL class | Against MBL 14.0.0 |
|-|-|-|
| `GenericTrimAndRespondMblMaster` | `G36.Generic.TrimAndRespond` | Two descriptions differ. Parameters, blocks and wires are the same as those of `kw.cdl.g36.common::GenericTrimAndRespond`. |
| `ObcUtilitiesPidWithEnable` | `OBC.Utilities.PIDWithEnable` | No other library holds it. |

It also holds the constants of `CDL.Constants`, as `@cdlConstants`.

The plant runs on the elementary blocks of `kw.cdl`, which come from 14.0.0. Of the blocks it uses, three have another text at the later commit. `Reals.IntegratorWithReset` and `Reals.PIDWithReset` changed in documentation only. `Logical.TrueFalseHold` moved a test into a helper variable and kept its conditions. A generator test holds this list to the two MBL checkouts.

## Timing

MBL settles a `Logical.Pre` within one instant. Here the value is one cycle late ([Comps](Comps.md#loops)). In one plant class this changes more than a fraction of a second. `PlantsChillersStagingSetPointsSubsequencesChange` holds a stage for `delStaCha`, 15 minutes, with two timers that start together in MBL and one cycle apart here. When a stage-up request lasts longer than the hold, MBL's two timers end in the same instant and the next stage can wait for another 15 minutes. Here the next stage can come 15 minutes sooner. The three validation runs of that class show it.

# Nested composites

A composite child stays nested in the library. It runs best flattened: [Resolver](Resolver.md) explains why, and how the resolver does it.

# Parameters in forms

Guideline 36 controllers have many parameters, and most apply only in some configurations. Each parameter carries MBL's dialog information:
- `cdlEnable`: when it applies;
- `cdlGroup` and `cdlTab`: where a form shows it.

A configuration tool can build its form from these tags alone.
