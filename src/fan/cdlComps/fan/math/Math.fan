//
// Copyright (c) 2024, SkyFoundry LLC
// Licensed under the Academic Free License version 3.0
//
// History:
//   17 Sep 2024  Matthew Giannini  Creation
//    1 Jan 2027  Lincoln Harmer  Carry in cdlComps, for stock Haxall 4.0.7
//

using xeto
using haystack
using hxComps::HxComp
using hxComps::StatusNumber

**
** The base spec for all math components
**
@Gen
abstract class Math : HxComp
{
  ** The computed value. If the inputs have incompatible units, then
  ** the value is NaN and the status is fault.
  @Gen virtual StatusNumber? out() { get("out") }
}
