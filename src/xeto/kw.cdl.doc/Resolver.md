<!--
title:      Resolver
author:     Lincoln Harmer
created:    1 Nov 2026
copyright:  Copyright (c) 2026, kW Engineering
license:    Licensed under the Academic Free License version 3.0
-->

# Overview

A Guideline 36 composite cannot run as it stands. It still carries CDL parameter expressions, conditions, alternative links and array sizes, and those depend on how one piece of equipment is configured. Instantiating a sequence turns one configured composite into a concrete comp graph that the engine runs as is.

Instantiation needs:
- the parameter values for one piece of equipment, in CDL names;
- each remaining parameter from its default or its `cdlDefault` expression;
- every `cdlCondition` evaluated, with absent children, connectors and their links dropped;
- each `cdlAltLink` sink given the one driver that is present;
- every `cdlBind` evaluated and written to its comp slot or feed, converted per the child's `CdlClass`;
- every array expanded, for a `cdlExpand` composite;
- every loop broken by a `BoolPre` or `NumberPre` ([Comps](Comps.md#loops));
- every value given its unit, and converted where a point unit reaches it ([Units](Units.md));
- every bound checked.

It needs nothing from the building except, optionally, the unit of each bound point. Binding connectors to a building's points is a separate step that takes the resolved graph as input ([Points](Points.md)).

# The resolver pod

The resolver is the pod `cdlResolve`, in this repo under `src/fan/cdlResolve`.

The pod depends only on Fantom and Haxall pods: `sys`, `concurrent`, `util`, `xeto`, `haystack`, `axon`, `hx` and `hxComps`. It binds a small Xeto library, `kw.cdl.resolve`, which declares the Axon function and depends on `sys`, `axon` and `hx`.

## Fantom

```
CdlResolver(Namespace ns)
Dict CdlResolver.resolve(Str qname, Dict params, Dict? opts := null)
Dict CdlResolver.resolveSpec(Spec spec, Dict params, Dict? opts := null)
static Str CdlResolver.toXeto(Namespace ns, Dict graph)
Str? CdlResolver.carrier(Str signal)
```

- `ns` is a namespace holding `hx.comps`, `kw.cdl.comps`, `kw.cdl` and the Guideline 36 libraries. A namespace made for a Guideline 36 library holds the others.
- `qname` names a composite, such as `kw.cdl.g36.terminal::TerminalUnitsCoolingOnlyController`. `resolveSpec` takes the spec instead.
- `params` gives parameter values by CDL name, such as `VCooMax_flow` rather than its slot name `vCooMax_flow`. A Real may carry a unit, and converts to SI. A temperature difference given in a unit with an offset must use the delta unit, such as `Δ°F`, not `°F`. A number with no unit is taken as SI. An enumeration parameter takes its CDL key, such as `ASHRAE62_1` or `WaterBased`, not the Xeto item name.
- `toXeto` writes the graph as Xeto instance text, which `CompSpace.loadXeto` loads keeping every comp id.
- `carrier` names the `comp.slot` of the graph last resolved that carries a signal inside the composite, given by its CDL path: `upProCon.yChi[1]`. It is null when this configuration has no such signal.

## Axon

```
cdlResolve(qname, params, opts)
```

For example:

```
cdlResolve("kw.cdl.g36.common::GenericTimeSuppression", {})
```

The [readme](https://github.com/lincolnharmer/cdl-hx-comps#in-a-project) resolves an air handler and lists a controller's parameters.

An Axon dict literal refuses a name that starts with a capital, and many CDL names do. Build such a dict with `set`:

```
cdlResolve("kw.cdl.g36.common::GenericTimeSuppression", {maxTim: 15min}, {pointUnits: {}.set("TSet", "°F").set("TZon", "°F")})
```

The same composite with Fahrenheit points, from Fantom:

```
CdlResolver(ns).resolve("kw.cdl.g36.common::GenericTimeSuppression", Etc.dict0,
  Etc.dict1("pointUnits", Etc.dict2("TSet", "°F", "TZon", "°F")))
```

In that graph `gai` writes `chaRat` as 540 sec, unconverted, and its 1 K point as 1.8 Δ°F ([Units](Units.md)).

## Options

| Option | Meaning |
|-|-|
| `pointUnits` | A dict of input or output connector, by CDL name, to the unit of the point bound to it, as a Str symbol or a Unit. Each unit group a point unit reaches is resolved in that unit, and every literal and parameter value in it converts. With none, every value stays SI. A difference connector needs a delta unit, and a unit `1` connector takes only its `cdlPointUnit`. |
| `id` | The root id, and the prefix of every comp id. The default is `cdl`. |

## Output

The result is `sys.comp` data: one `hx.comps::Folder` whose children are comps of `hx.comps` and `kw.cdl.comps`.

- Each comp is named by its instance path in Xeto slot names, with `.` and brackets turned to `_`, because `sys.comp` refuses a dot in a name. `conTSup.conPID` becomes `conTSup_conPID`, and `booToInt[2]` becomes `booToInt_2`. Two paths that flatten to one name refuse.
- Each comp keeps its dotted path in CDL spelling in `cdlPath`. The point comp for `TSup` is named `tSup`, with `cdlPath` `TSup`.
- Comps the resolver adds, such as the nodes of an expanded array tree, carry names derived from the instance they serve.
- Each comp's id is `<id>-<name>`, so a re-resolve with new parameters keeps every id.
- Each input connector of the composite becomes a `NumberPointInput` or `BoolPointInput` comp, one per element of an array connector. Each output connector becomes a `NumberPointOutput` or `BoolPointOutput`. They carry `bindSpec` (the connector's point spec), `cdlName`, `cdlUnit`, and `pointUnit`, `cdlPointScope`, `cdlPointUnit` and `cdlPointScale` where they apply.
- A link marked `cdlLoopCut` reads a `BoolPre` or `NumberPre` instead of its source. See [Loops](#loops).

The resolver does not scale a `%` point. The point comp carries `cdlPointScale`, and the binder applies it at the boundary.

## Refusals

Every refusal raises `CdlResolveErr`, naming the parameter, expression, child, connector or unit group, and why. The resolver never guesses. It refuses, for example, when:
- a parameter has no value and no default, and its `cdlEnable` does not exempt it;
- a value is given for a `cdlFinal` or `cdlProtected` parameter;
- a value is outside its bounds: `minVal`, `maxVal`, `cdlSiMin`, `cdlSiMax`, a `cdlMinWhen` or `cdlMaxWhen` case whose condition holds, or a `cdlMinExpr` or `cdlMaxExpr`;
- an expression is outside the grammar;
- none, or more than one, of a sink's alternative drivers is present;
- a child runs an array class with no comp: one of the three `TimeTable` classes;
- an array instance is out of reach of its expansion, such as a `Sort` over more than 10 inputs or a `MultiMax` or `MultiMin` with no inputs;
- the configuration removes what drives an input that is still present;
- a loop passes through nothing that breaks it ([Loops](#loops));
- a point unit does not fit its connector;
- a unit group reaches two point units, or holds a value it cannot convert;
- a point unit changes the number on either side of a block with no unit rule, such as a square root ([Units](Units.md#blocks-with-no-unit-rule)).

## Expressions

Bindings, conditions, defaults, array sizes and bounds are CDL expressions. The resolver reads:
- `if c then a else b`, without `elseif`;
- `or`, `and` and `not`;
- one comparison, `< <= > >= == <>`;
- `+ - * /` and unary minus;
- numbers, `true`, `false`, names, and dotted names for enumeration items and package constants;
- lists `{ }`, matrices `[ ; ]`, ranges `a:b`, `fill(v, n)`, `fill(v, n, m)` and `size(a, 1|2)`;
- an element or a row, `a[i]`, `a[i, j]`, and `sum`, `min` and `max`;
- lists built by counting, `{x for i in 1:n}` and `{x for i in 1:n, j in 1:m}`. With two counters the last one is the outer, as in Modelica.

Anything else refuses with the whole expression quoted. The grammar is held to one table of accepted and refused cases, the same table the libraries' generator is tested against.

## Arrays

For a `cdlExpand` composite, vector connectors and vectorized children expand to their resolved sizes, in one or two dimensions. A vectorized child may be a comp, a composite, an array class or a `Logical.Pre`, and a link may run into or out of one element. Each array class child expands onto comps of `kw.cdl.comps`:
- **Reductions** (`MultiSum`, `MultiMax`, `MultiMin`, `MultiAnd`, `MultiOr`) become a balanced tree of the 4-input comps. `MultiSum` adds a `Multiply` or `Negative` comp for each gain other than 1 or 0, drops an input whose gain is 0, and with no inputs gives 0.
- **`MatrixGain`** becomes one `Add` tree per row over its nonzero entries. `MatrixMax` and `MatrixMin` become one `Maximum` or `Minimum` tree per row or column.
- **Routing** (the replicators, `VectorFilter`, `ExtractSignal`) is wiring and makes no comp. `Extractor` becomes one select comp, or a tree of them over more than 10 inputs.
- **`Sort`** becomes one `SortRank` comp per output, each giving the value of one rank and its index. It takes up to 10 inputs. Equal values keep the order MBL's own sort gives them. `kw.cdl` still lists `Sort` among the classes with no comp, because no one comp runs it.

Every comp an expansion makes carries the instance's path.

# Export

To read CXF, see [Import](Import.md).

`cdlExport(qname)` writes one composite as CXF, the JSON-LD form of ASHRAE Standard 231, from its spec alone. In Fantom it is `CdlExport(ns).export(spec)`. It needs no parameter values, because the composite keeps its expressions, conditions and sizes.

```
cdlExport("kw.cdl.g36.common::GenericTimeSuppression")
```

- A Guideline 36 composite keeps its MBL class name. Any other composite, a customized one included, is named by its own library, so a changed sequence never carries MBL's name.
- What has no CDL form refuses by name: a comp with no CDL class, an array child with an element missing, an input nothing drives, or a slot whose comp default is not what the CDL class means.
- Display units, start values, graphics and MBL's documentation text are not in the libraries, so they are not in the CXF.

- An array child the generator wrote as one child per element goes back to one array. A value the elements share is written `fill(v, n)`.
- A Modelica `constant` is written as a final, protected parameter.

Every composite of the four Guideline 36 libraries exports. The 73 of the plant were read back and compared with modelica-json's own output: 1597 blocks, 3070 wires, 2225 values. They are equal, but for two constants of one class written as parameters.

There is no export to Modelica text.

# Running a graph

This program resolves one small sequence, runs it for 20 minutes of model time and prints its output. It is [examples/run_sequence.fan](https://github.com/lincolnharmer/cdl-hx-comps/blob/main/examples/run_sequence.fan) in the repo. The release has it as `cdl-hx-comps-0.8.0/run_sequence.fan`. Install the release first, or build the libraries, as the [readme](https://github.com/lincolnharmer/cdl-hx-comps#installing) says, then run it with `$FAN_HOME/bin/fan` and its path.

```
using concurrent
using xeto
using haystack
using hxComps
using cdlResolve

** The clock the comps read
class Clock : CompContext
{
  override DateTime now := DateTime("2027-01-01T08:00:00Z UTC")
}

class RunSequence
{
  Void main()
  {
    // 1. resolve: one sequence and its parameter values, by CDL name and in SI units
    ns := XetoEnv.cur.resolveNamespace(["kw.cdl.g36.common"])
    graph := CdlResolver(ns).resolve("kw.cdl.g36.common::GenericTimeSuppression", Etc.dict1("maxTim", Number(900)))

    // 2. load the graph into a comp space
    clock := Clock()
    Actor.locals[ActorContext.actorLocalsKey] = clock
    cs := CompSpace(ns).install
    cs.loadXeto(CdlResolver.toXeto(ns, graph)).start

    // 3. run: set the inputs, move the clock one second, execute, read the output
    (0..1200).each |sec|
    {
      setpoint := sec < 300 ? 295.15f : 293.15f
      set(cs, "tSet", setpoint)
      set(cs, "tZon", 294.15f)
      cs.execute
      out := ((Comp)cs.root.get("yAftSup")).get("in") as StatusBool
      if (out.bool != last) echo("${sec} s  TSet ${setpoint} K  yAftSup $out.bool")
      last = out.bool
      clock.now += 1sec
    }
  }

  private Bool? last

  ** A number input takes a value with its unit and a status. Never set one to null: see the Comps chapter.
  private Void set(CompSpace cs, Str name, Float kelvin)
  {
    ((Comp)cs.root.get(name)).set("curVal", StatusNumber(Number(kelvin, Unit("K")), Status.ok))
  }
}
```

It prints:

```
0 s  TSet 295.15 K  yAftSup true
360 s  TSet 293.15 K  yAftSup false
901 s  TSet 293.15 K  yAftSup true
```

The setpoint drops by 2 K at 300 s. The sequence samples it every 120 s, so it sees the change at 360 s and turns `yAftSup` false. The zone is 1 K away from the new setpoint, and the sequence waits 540 s for each kelvin. So `yAftSup` turns true again once 540 s have passed.

A host does the same with real points: write each point's value to its input comp, move the clock, execute, and read the output comps. Two rules matter:
- Set every input before the first execute, and never set one to null. Give it a status instead ([Comps](Comps.md#nulls)).
- Execute at a steady rate. One second suits a building. The validation ran at 0.1 s.

# Running under a server

`cdlResolve` and `cdlExport` are Axon functions, so a project calls them. Running a graph is another matter. A stock Haxall 4.0.7 has no Axon function that runs comps, and no setting for it. Only Fantom code can make a `CompSpace`. SkySpark's manual says that a current rule can run a program of comps. We could not get a resolved graph to run that way on 4.0.7: it refused the function with `Undefined meta tag 'compTree'`. So on both it takes:
1. a Fantom pod with one Axon function that keeps the graph, sets its inputs, executes it and returns its outputs;
2. a small Xeto library that declares the function;
3. a [task](hx.task::doc) that reads your points, calls the function every second and writes the result.

The repo has the first two as an example to copy, in [examples/server](https://github.com/lincolnharmer/cdl-hx-comps/tree/main/examples/server): the pod `cdlRunExample` and the library `example.cdl.run`. They are not in the release files. With the release installed and `FAN_HOME` set, build them and copy them in. Stop the server first.

```
git clone https://github.com/lincolnharmer/cdl-hx-comps
cd cdl-hx-comps/examples/server
touch fan.props
$FAN_HOME/bin/fan src/fan/build.fan
$FAN_HOME/bin/fan xeto build example.cdl.run
cp lib/fan/cdlRunExample.pod $FAN_HOME/lib/fan/
cp lib/xeto/example.cdl.run.xetolib $FAN_HOME/lib/xeto/
```

Start the server and enable the libraries as the readme says, then `libAdd("example.cdl.run")`. The function is `cdlRunStep(qname, params, inputs, opts)`. It works only in a task, which keeps the graph between calls. `inputs` and the result are keyed by the name of the point comp, such as `tSet`, not `TSet`.

This makes three points and a task that runs the sequence of the program above, in an Axon shell:

```
do
  commit([
    diff(null, {dis:"Zone temp",        point, kind:"Number", unit:"K", demo:"tZon"}, {add}),
    diff(null, {dis:"Zone setpoint",    point, kind:"Number", unit:"K", demo:"tSet"}, {add}),
    diff(null, {dis:"Requests allowed", point, kind:"Bool",   demo:"yAftSup"},        {add})])
  commit(diff(read(demo=="tZon"), {curVal:294.15K, curStatus:"ok"}, {transient, force}))
  commit(diff(read(demo=="tSet"), {curVal:295.15K, curStatus:"ok"}, {transient, force}))
  code: """(msg) => do
             val: (n) => do
               p: read(demo==n)
               if (p["curStatus"] == "ok") p["curVal"] else null
             end
             out: cdlRunStep("kw.cdl.g36.common::GenericTimeSuppression", {maxTim: 900sec},
                    {tSet: val("tSet"), tZon: val("tZon")})
             y: out["yAftSup"]
             commit(diff(read(demo=="yAftSup"),
               if (y == null) {curStatus:"fault"} else {curVal:y, curStatus:"ok"}, {transient, force}))
           end"""
  commit(diff(null, {dis:"Time suppression", task, obsSchedule, obsScheduleFreq:1sec, taskExpr:code}, {add}))
end
```

`read(demo=="yAftSup")` shows the output, and `tasks()` shows the task's runs and errors. The output starts true, turns false within four minutes and is true again by the 15th. That is the sequence starting, as the first point below explains. After that, lower the setpoint:

```
commit(diff(read(demo=="tSet"), {curVal:293.15K}, {transient, force}))
```

The output turns false within two minutes, and true again about nine minutes later. To stop, add the marker `disabled` to the task's record.

For another sequence, `cdlResolve` shows the names: each `NumberPointInput` and `BoolPointInput` is an input. A call that misses one, or names one that is not there, raises an error that says so.

What to know before you build on it:
- **It starts at the time it is.** The samplers of a sequence sample at whole multiples of their period, not from the start. So the first minutes after a start can differ from a steady run. This sequence reads its first sample as a setpoint change, and holds its output false for up to `maxTim` once. Do not act on the outputs of the first minutes.
- **A restart forgets.** No comp saves its state. The task starts the sequence again when the server starts or when you change the task's record. The points of this example lose their `curVal` too when the server stops. The task then raises `Input tSet has no value yet` each second, until you set them again.
- **Give a bad reading as null.** The function then keeps the last value with the status `fault`. An output that depends on it is left out of the result until the reading is good again.
- **Units are checked, not converted.** An input takes the unit of its connector: SI, or the one you name in `pointUnits`. A fraction is 0.5, not 50%.
- **The example writes to a point's `curVal` only.** Commanding equipment takes more: point writes at a level, limits, an override and a way to stop it. Read [Known issues](KnownIssues.md) first.

# Why the graph is flat

The resolver writes one flat graph, with no nested composites. A nested composite runs, but not in the order CDL expects.

The `sys.comp` runtime in Haxall mounts nested comps into one map and orders them with Kahn's algorithm (`CompMap.sortByTopology`). A link from a composite input to a child, plus a link from a child to the composite output, closes a cycle in that sort. Every comp in a cycle, and everything downstream of one, then runs in hash order of its comp id. A value crossing a composite boundary can wait from one execute up to the length of the chain, and the wait changes whenever ids change.

A flat graph has no composite slots, so it sorts topologically, and a chain settles within one execute.

# Loops

A CDL sequence closes its loops through a `Logical.Pre` or a `Discrete.UnitDelay`. The libraries mark such a link `cdlLoopCut`, and the resolver puts a comp in its place:
- For a `Logical.Pre`, a `BoolPre` named after the Pre's own instance path, such as `pre1`. Its `initOut` is the Pre's `pre_u_start`, `false` unless MBL binds it.
- For a `UnitDelay`'s input, a `NumberPre` named after the source, such as `samSet_pre`, with `cdlPart` `pre`.

Where the source is an input connector, a select comp with `cdlPart` `pass` copies the input first, so the value is one cycle late there too. Links that leave one source through one Pre share one comp. The new comp names its source in `from` and has no link in, so the graph has no loop of links. Some of the plant's loops pass through neither. The resolver then breaks the loop at the input of an integral (`MovingAverage`, `IntegratorWithReset`), whose output is a state its input only moves. Where there is none it breaks it at a comparison of two Reals, whose Boolean Modelica also holds for the instant. A loop with none of these refuses. No air-side loop needs this. Each comp runs once a cycle, after the comps it reads, and the value that closes the loop is one cycle late. MBL settles a Pre within one instant, so a shorter cycle comes closer to it. [Comps](Comps.md#loops) says how the two comps work.

# Validation

On a stock Haxall 4.0.7, the resolver was run against MBL 14.0.0's own validation models for every air-side Guideline 36 controller: the 14 controller validation models (AHU, fan coil and terminal unit), which hold 17 controller instances. Each resolved graph was driven with the validation model's inputs at a 0.1 s step and compared with MBL's Dymola reference results.

- 158 outputs are recorded by the references, at 101 samples each. 131 agree within 1e-5 x max(1, |ref|) at every sample.
- All 158 agree within 1e-3 x max(1, |ref|) at every sample. That is the default tolerance of the BuildingsPy regression tester MBL's own tests run, applied pointwise.
- Of the 27 outputs that differ beyond 1e-5, 5 are explained by step size or by a documented comp departure. 22, up to 6.5e-4, are not yet explained.
- A one-step timing lag would show against these references in only 24 of the 158 outputs, all among the 27 that differ.

The chiller plant was run the same way against the 77 validation models of MBL's master branch at the commit it is generated from. They hold 175 instances, the whole plant controller among them, and all 175 replay:

- 603 outputs are recorded. 560 agree within 1e-5 x max(1, |ref|) at every sample, and 589 within 1e-3.
- 104 signals inside the instances are recorded too. 85 agree within 1e-5, and 96 within 1e-3.
- 22 signals are outside 1e-3 somewhere. 13 come from the one cycle a `Logical.Pre` takes here, 5 from the step, and 4 are moving averages that the reference works out from an interpolated integral. Three of the 13 are stage changes that come 15 minutes sooner ([Sequences](Sequences.md#timing)).
- It was not run on a real plant.

The [validation readme](https://github.com/lincolnharmer/cdl-hx-comps/blob/main/validation/mbl-g36/README.md) has the table and says how to run both.

# Not done

- **Layout.** The libraries carry no CDL placement, so the output carries no `compLayout`.
- **Binding.** The resolver does not bind points. That is a separate step.
