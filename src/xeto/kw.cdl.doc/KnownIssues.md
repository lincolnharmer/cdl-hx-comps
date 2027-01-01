# Known issues

These libraries copy the Guideline 36 sequences of the Modelica Buildings Library (MBL) as MBL wrote them: the air side from 14.0.0, the chiller plant from a later commit. Where MBL has a bug, the copy has it too. Nothing here is corrected, so that a replay against MBL's reference results stays a fair test.

Check this page before you run a sequence on equipment. Both issues below were checked in this repo's libraries and in MBL's master branch on 2027-01-01, by reading the code. Both were open on that date.

## The economizer high limit works backwards

MBL issue [#4969](https://github.com/lbl-srg/modelica-buildings/issues/4969)

**What happens:** the economizer is enabled when the outdoor air is above its high limit, and disabled below it. In hot weather the outdoor air damper can open fully. In cool weather it stays at its minimum and mechanical cooling does the work.

**Where:** `AhusMultiZoneVavEconomizersSubsequencesEnable` and `AhusSingleZoneVavEconomizersSubsequencesEnable` in `kw.cdl.g36.ahu`, and every controller that contains one of them.

**Cause:** `or2` is true when the air is above a high limit. It feeds the enable path with no `Not` between.

**Fix:** put a `Not` between `or2` and `truFalHol`. In each of the two specs, `truFalHol.in` links to the new comp, and the new comp's `in` links to `or2.out`.

## Cool-down and setup trade supply air temperatures

MBL issue [#4972](https://github.com/lbl-srg/modelica-buildings/issues/4972)

**What happens:** in cool-down the air handler gets the occupied reset instead of its coldest supply air setpoint. In setup it gets the coldest setpoint instead of the reset.

**Where:** `AhusMultiZoneVavSetPointsSupplyTemperature` in `kw.cdl.g36.ahu`, and every controller that contains it.

**Cause:** the class compares the operating mode with fixed numbers, where cool-down is 3 and setup is 2. MBL's `OperationModes` numbers them the other way round: cool-down is 2 and setup is 3.

**Fix:** compare with 2 for cool-down, and give modes 1 and 3 the reset.

## The chiller plant

No open MBL issue about the plant classes is listed here. That does not mean there are none. The plant is newer than the air side and is not in a release yet. [Sequences](Sequences.md#arrangements) lists the arrangements it does not cover.

## Before you correct one

A corrected class is no longer MBL's. Give it a name of your own, and drop its `cdlClass`, so that nobody takes it for the published sequence. Its outputs will then differ from MBL's reference results where the bug showed.

LBNL is reviewing its control package in [#4961](https://github.com/lbl-srg/modelica-buildings/pull/4961), and more corrections may follow. This list holds only what we have checked. It is not a full review of MBL.
