# Known issues

These libraries copy the Guideline 36 sequences of the Modelica Buildings Library (MBL) as MBL wrote them: the air side from 14.0.0, the chiller plant from a later commit. Where MBL has a bug, the copy has it too. Nothing here is corrected, so that a replay against MBL's reference results stays a fair test.

Check this page before you run a sequence on equipment. The two air-side issues were checked in this repo's libraries and in MBL's master branch on 2027-01-01, by reading the code. The plant's were checked in MBL's master on that date, in OpenModelica. All were open then.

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

Three issues are known. None makes a plant that resolves run wrongly.

- **Two-position chilled water isolation valves do not work** ([#4998](https://github.com/lbl-srg/modelica-buildings/issues/4998)). The valve type does not reach every block that needs it. Use `chiIsoValTyp` of `Modulating`.
- **An air-cooled plant needs `have_WSE` set to `false`** ([#4999](https://github.com/lbl-srg/modelica-buildings/issues/4999)). The default is `true`, which leaves two economizer outputs with no source.
- **The minimum flow bypass loop's `Td` defaults to 0** ([#5000](https://github.com/lbl-srg/modelica-buildings/issues/5000)), below its own minimum. It does nothing with the default PI loop. Give `TdMinFloBypCon` a value, such as 0.1 s, before you choose PID.

There may be more. The plant is newer than the air side. [Sequences](Sequences.md#arrangements) lists the arrangements it does not cover.

## Before you correct one

A corrected class is no longer MBL's. Give it a name of your own, and drop its `cdlClass`, so that nobody takes it for the published sequence. Its outputs will then differ from MBL's reference results where the bug showed.

LBNL is reviewing its control package in [#4961](https://github.com/lbl-srg/modelica-buildings/pull/4961), and more corrections may follow. This list holds only what we have checked. It is not a full review of MBL.
