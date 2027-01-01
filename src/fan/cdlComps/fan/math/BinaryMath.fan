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
using hxComps::Status
using hxComps::StatusNumber

**
** The base spec for all math components that operate on two inputs
**
@Gen
abstract class BinaryMath : Math
{
  ** Input A
  @Gen virtual StatusNumber? inA() { get("inA") }

  ** Input B
  @Gen virtual StatusNumber? inB() { get("inB") }

  override Void onExecute()
  {
    a := inA
    b := inB

    // if either input is null, set out to null
    if (a == null || b == null) return NullOut.set(this, "out")

    // compute value and status; incompatible units put out in fault
    s := a.status.merge(b.status)
    v := Number.nan
    if (a.status.isValid && b.status.isValid)
    {
      try
        v = calculate(a.val, b.val)
      catch (UnitErr e)
        s = s.set(Status.fault)
    }

    // set the output
    set("out", StatusNumber(v, s))
  }

  protected abstract Number calculate(Number a, Number b)
}

**
** Computes the difference of its inputs (A - B)
**
@Gen
class Subtract : BinaryMath
{

  protected override Number calculate(Number a, Number b) { a - b }
}

**
** Computes the quotient of its inputs (A / B)
**
@Gen
class Divide : BinaryMath
{

  protected override Number calculate(Number a, Number b) { a / b }
}
