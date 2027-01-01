<!--
title:      Comps
author:     Lincoln Harmer
created:    1 Jan 2027
copyright:  Copyright (c) 2027, kW Engineering
license:    Licensed under the Academic Free License version 3.0
-->

# Overview

`hx.comps` in Haxall 4.0.7 lacks 38 of the comps CDL needs. `kw.cdl.comps` holds them, and its own copy of each stock comp that a sequence could not use as it is. It is bound to the Fantom pod `cdlComps`. Both run beside an untouched `hx.comps`, on a stock Haxall 4.0.7 or SkySpark 4.0.7.

A resolved sequence mixes the two libraries. Points, constants, the two conversions to a plain value and the folder come from `hx.comps`. Everything that computes comes from `kw.cdl.comps`. Values travel as the status types of `hx.comps`, so the comps of both libraries link to each other.

# What it holds

| Comps | Why |
|-|-|
| `AccumTimer`, `ArcTangent2`, `Assert`, `BoolEdge`, `BoolHold`, `BoolPulse`, `CdlPid`, `Counter`, `Derivative`, `DewPoint`, `FirstOrderHold`, `FlooredModulus`, `GreaterThanHys`, `Hysteresis`, `Integrator`, `LessThanHys`, `Limiter`, `Line`, `MovingAverage`, `NumberChange`, `Proof`, `Round`, `SampleTrigger`, `Sampler`, `SetResetLatch`, `SlewRateLimit`, `SpecificEnthalpy`, `SortRank`, `Stage`, `Timer`, `Toggle`, `TriggeredMax`, `TriggeredMovingMean`, `TriggeredSampler`, `UnitDelay`, `VariablePulse`, `WetBulb`, `ZeroOrderHold` | Haxall 4.0.7 has no such comp |
| `BoolDelay` | Haxall 4.0.7 has the comp, and it does nothing |
| `Add`, `Multiply`, `Average` | The stock comps drop the unit of their inputs |
| `Maximum`, `Minimum`, `Subtract`, `Divide`, and the one-input math comps | The stock comps lose their links on a null input (below). Of these, the two-input and four-input ones also read an invalid input, or raise an error on units that do not fit, where these leave the input out or report a fault. |
| `And`, `Or`, `Xor`, `Not`, `Equal`, `GreaterThan`, `GreaterThanEqual`, `LessThan`, `LessThanEqual` | The same |
| `BoolSelect`, `NumberSelect` | The stock `BoolSelect` takes strings, and both lose their links on a null input |
| `BoolSwitch`, `NumberSwitch` | The stock comps lose their links on a null input |
| `BoolPre`, `NumberPre` | They break a loop (below) |

# Where they come from

Every comp but `BoolPre`, `NumberPre` and `SortRank` comes from a fork of Haxall, [lincolnharmer/haxall](https://github.com/lincolnharmer/haxall/tree/hxcomps/08b-proof-varpulse): branch `hxcomps/08b-proof-varpulse` at commit `411b33e5d8d81332080f47c940888e448cd7b6f0`, and for the two selects branch `hxcomps/fix-select-out-types` at commit `20057b147`. The switches are as Haxall 4.0.7 has them. Each file keeps SkyFoundry's copyright and the AFL 3.0 notice, and its history block says it was carried here.

A comp keeps the name it has in the fork. If a Haxall release ever ships one of them, a graph moves to it by changing the library's name alone.

The comps behave as the fork's do, except in the four ways this chapter names: loops, nulls, the cycle of three comps, and a clock that steps back. They also log to the log `cdlComps`, not `hxComps`.

# Loops

The engine orders comps by their links, each after the comps it reads. It cannot order a loop of links. It then runs every comp of the loop, and every comp that reads from it, in the order of their ids. A value can wait several cycles on its way, and the wait changes with the ids.

CDL breaks its loops with a `Logical.Pre` or a `Discrete.UnitDelay`, or settles them within one instant. Here a `BoolPre` or a `NumberPre` takes that place. It has no link in. It names its source in the slot `from`, as `comp.slot`, and gives the value the source had at the end of the previous cycle:

```
pre1: kw.cdl.comps::BoolPre {
  from: "pasSup.out"
  initOut: false
}
```

The links that are left have no loop, so the engine orders them. Every comp of the loop runs once a cycle, in the order of its links, and the value that closes the loop is one cycle late. This does not depend on ids or on the order comps were made in. `initOut` is the value before the source has one, CDL's `pre_u_start`.

A `Pre` passes no bad status on. While its source is null, NaN or has an invalid status, it keeps the last good value, with the status ok, and logs one warning. Otherwise a bad status would go round the loop for good, and one lost reading would leave an output bad until a restart. The comps that read the bad value directly still show its status.

The [resolver](Resolver.md) adds these comps. You need one yourself only when you wire a loop by hand. A block editor draws no wire into it, because it has no link.

Two limits when you wire a loop by hand:
- A `Pre` reads its source at the start of a cycle. If the source is a slot set between cycles, such as `curVal` of a point input, the value arrives with no delay. The resolver puts a select comp after the input for this reason.
- A `ZeroOrderHold` or `FirstOrderHold` does not break a loop here. Put a `NumberPre` with an `initOut` before it. A `UnitDelay` needs one before it too, which is how the resolver writes it.

# Nulls

The engine of Haxall 4.0.7 removes a slot that is set to null, and drops the links that read it. The reading comps then keep their last value for good, even after the slot has a value again.

So where a doc says a null input sets `out` to null, two cases differ:
- **No link reads `out`.** It goes null.
- **A link reads `out`.** It keeps its value and its status. If it never had a value, it stays null, and its links stay too: the engine removes only a slot that holds something.

What this means for you:
- A held value looks like a fresh one. Its status is the old one, usually ok.
- An input that has never had a value gives nulls further down, until it has one. No comp makes up a 0 or a false for it. Still, set every point input before the first execute, so that no comp starts on a null.
- **Never set a point input's `curVal` to null.** The point comps are the stock ones, so the null drops their links. When a point has no good value, set its last value with the status `fault`, `down`, `disabled` or `stale`. Each comp has a rule for an invalid status, given in its doc.

# Cycles

`Timer`, `AccumTimer` and `FirstOrderHold` update `out` on every cycle while it moves. The fork updates it once a second, which on a shorter cycle leaves `out` up to a second behind CDL's continuous value. In the [validation](Resolver.md#validation) the change moves one output, the supply fan speed of the multiple-zone air handler, and brings it closer to MBL: its largest difference fell from 1.9e-4 to 5.7e-5. On a cycle of a second or longer the two agree.

# A clock that steps back

The engine's timer does not fire again until the clock passes the last time it fired. So after the clock steps back, a comp that waits for its timer, such as `BoolHold` or `BoolDelay` in the middle of a delay, waits until then unless one of its inputs changes. The fork's engine does not have this limit. `Timer`, `AccumTimer` and the comps that run every cycle do not wait, and count the step as no time.
