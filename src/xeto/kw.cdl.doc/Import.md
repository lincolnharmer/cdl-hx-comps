<!--
title:      Import
author:     Lincoln Harmer
created:    1 Jan 2027
copyright:  Copyright (c) 2026, kW Engineering
license:    Licensed under the Academic Free License version 3.0
-->

# Overview

`cxf_import.py` reads CXF that another tool wrote and writes it as a Xeto lib. CXF is the JSON-LD form of ASHRAE Standard 231. The lib has the same form as the Guideline 36 libraries here: each CDL block is a comp of `hx.comps` or [kw.cdl.comps](Comps.md), and [cdlResolve](Resolver.md) turns a sequence into a graph that runs.

It is a command line tool in this repo, `src/gen/cxf_import.py`. It is not in the release files, so clone the repo to use it. It needs Python 3.12 or later and nothing else. It needs no copy of the Modelica Buildings Library and no network, and it opens no address a file names.

```
python3 -X utf8 src/gen/cxf_import.py rule.jsonld --lib acme.rules --out imported
```

It writes:
- `imported/acme.rules/`, the lib, as `lib.xeto` and `sequences.xeto`;
- `imported/acme.rules-import.md`, a report to read;
- `imported/acme.rules-import.json`, the same report in full, with every node and value.

# What import does not do

- **It binds no points.** CXF has no term for a building's points. An imported sequence has inputs and outputs, and a person decides which point each one reads or writes.
- **It checks no sequence for safety.** A file that imports is well formed. That says nothing about whether its logic is right, or right for your building. Read the lib and the report, and test the sequence, before it writes to anything.
- **It does not run the sequence.** The lib it writes depends on `hx.comps`, `kw.cdl.comps` and `kw.cdl`, and on a Guideline 36 library here when a file uses one of its sequences. Install those as the [readme](https://github.com/lincolnharmer/cdl-hx-comps#installing) says, [build the lib](#building-the-lib-it-writes), then see [Resolver](Resolver.md).
- **It writes nothing back to the file's author.** To write CXF, see [Export](Resolver.md#export).

# The two rules

**Nothing vanishes.** Every block, wire, parameter and property of a file is in the lib or named in the report. After it writes a sequence, the tool reads it back and compares it with the file. It refuses when they differ. A number the lib rounds, to 12 digits, is listed.

**Nothing is guessed.** What the tool does not know, it refuses by name. Where a file says too little, it asks.

When anything is refused or asked, no lib is written, only the report.

| Exit status | Meaning |
|-|-|
| 0 | The lib is written |
| 1 | Something is refused |
| 2 | The command is wrong, or the lib is already there |
| 3 | Something is asked |

# What it reads

- Any JSON-LD form: expanded or compacted, with or without `@graph`, nodes nested or listed flat. The `@context` must be in the file. A link to a remote one is refused, because nothing is fetched.
- Ids of any form. A member takes its name from its id, else from its label.
- Ports and parameters under `hasInstance`, or under `hasInput`, `hasOutput` and `hasParameter`.
- Wires in either direction. CXF may state a wire from its source or from its sink.
- Several composite blocks, in one file or in several files on one command line. Each becomes a spec, and one may use another.
- A composite written in place, as a block that holds blocks of its own. It becomes a spec named after both, such as `Controller_damper`. Where its type names a class, such as one of Guideline 36, the tool reads what the file holds and says that it did not compare the two. A value of its own that names parameters of the block around it is bound there. Its other values are its defaults.
- Arrays of one or two dimensions, of values, connectors and blocks, with a size written out, given by a parameter or left to the value. Values may be written with subscripts, `{x for i in 1:n}`, `sum`, `min` and `max`, as [Resolver](Resolver.md#expressions) lists them.
- The CXF of an older and of a later modelica-json. The later one gives each element of an array of blocks a node of its own. Such a node may repeat the array's class and list connectors, and say nothing else.
- `!x` for `not x`, and a package of whole numbers, such as Guideline 36's `OperationModes`, as the type of an Integer. Some converters write both.

A block must be one of the CDL elementary blocks these libraries run ([Blocks](Blocks.md)), a Guideline 36 sequence of these libraries, or a composite block of the files.

# An example

`validation/cxf-import/example.jsonld` is a small fault rule. The supply air stays more than 3 K above its setpoint for ten minutes while the fan runs. It has four blocks, and its inputs carry a Brick class from the author. This is one of them, with the block it drives:

```
{ "@id": "urn:example:supply_air_high.TSup",
  "@type": "S231:RealInput",
  "qudt:hasUnit": { "@id": "http://qudt.org/vocab/unit/K" },
  "brickClass": "brick:Supply_Air_Temperature_Sensor",
  "S231:isConnectedTo": [ { "@id": "urn:example:supply_air_high.error.u1" } ] }

{ "@id": "urn:example:supply_air_high.error",
  "@type": "cdl:Reals.Subtract",
  "S231:hasOutput": [ { "@id": "urn:example:supply_air_high.error.y",
    "S231:isConnectedTo": [ { "@id": "urn:example:supply_air_high.tooWarm.u" } ] } ] }
```

The first run asks two things and exits 3. The inputs are in kelvin, and nothing says whether each is a temperature or a temperature difference. The two convert to Fahrenheit differently.

```
$ python3 -X utf8 src/gen/cxf_import.py validation/cxf-import/example.jsonld --lib try.example --out imported
asked: Supply_air_high.TSup: Supply_air_high.TSup is in K, and nothing says whether it is a temperature or a temperature difference
asked: Supply_air_high.TSupSet: Supply_air_high.TSupSet is in K, and nothing says whether it is a temperature or a temperature difference
asked: 1 sequence, 4 blocks, 7 wires; 0 refused, 2 asked. Report: imported/try.example-import.md
```

The report holds an empty answers file to fill in. Filled in, it reads:

```
{
  "quantities": {
    "Supply_air_high.TSup": "temperature",
    "Supply_air_high.TSupSet": "temperature"
  }
}
```

The second run passes it, and writes the lib:

```
$ python3 -X utf8 src/gen/cxf_import.py validation/cxf-import/example.jsonld --lib try.example --out imported --answers validation/cxf-import/example-answers.json
written: 1 sequence, 4 blocks, 7 wires; 0 refused, 0 asked. Report: imported/try.example-import.md
```

This is part of the spec it writes. The types of its inputs and outputs are from `hx.comps`, and its comps from `kw.cdl.comps`:

```
Supply_air_high: kw.cdl::CdlBlock <cdlClass:"try.example.Supply_air_high"> {
  delay: Number? <cdlParam, cdlName:"delay", cdlType:"Real", cdlUnit:"s", quantity:"time", unit:"sec"> "600"
  tSup: hx.comps::StatusNumber? <cdlInput, cdlName:"TSup", cdlType:"Real", cdlUnit:"K", quantity:"temperature", cdlQuantityInferred>
  yFault: hx.comps::StatusBool? <cdlOutput, cdlName:"yFault", cdlType:"Boolean", transient, readonly, link:"lasting.out">
  error: kw.cdl.comps::Subtract? <cdlInstance, cdlName:"error", cdlOf:@kw.cdl::cdl-RealsSubtract> {
    inA: <link:"tSup">
    inB: <link:"tSupSet">
  }
}
```

The report lists the Brick class of each input, under the author's own notes. It also lists what the tool assumed, such as a class's default for each parameter the file leaves out.

# Building the lib it writes

Xeto builds a lib from `src/xeto` of a Fantom work directory, which is any directory with a file `fan.props`. With the release installed and `FAN_HOME` set:

```
mkdir -p work/src/xeto
cp -r imported/try.example work/src/xeto/
cd work
touch fan.props
$FAN_HOME/bin/fan xeto build try.example
```

It ends with `Success` and writes `lib/xeto/try.example.xetolib`. Copy that into `$FAN_HOME/lib/xeto` to use it in a server, then `libAdd("try.example")`. `cdlResolve("try.example::Supply_air_high", {})` gives its graph.

# The report

| Section | What it lists |
|-|-|
| Refused | What stops the import, each with its node and the reason |
| Asked | What the file leaves open, and an empty answers file |
| One per sequence | Its inputs and outputs, and each block with its CDL class and the comp that runs it |
| The author's own notes | Properties of other vocabularies, such as a Brick class or a unit, on each port |
| Assumed | What the tool read where the file left room |
| Changed | Names and numbers the lib spells differently |
| Not kept | Properties no Xeto form carries, such as graphics, display units and start values |
| Numbers with no unit | Constants and thresholds no declared unit reaches |

Read the last one with care. Many tools write no units. A threshold of 5 then runs as 5, so the points bound around it must be in the unit the author meant. The author's notes often say which.

# Answers

An answers file is JSON with up to four parts. Each key is a name as the report gives it. An answer to something that was not asked is refused, so a misspelt key is not passed over.

| Part | Key | Value |
|-|-|-|
| `types` | `Spec.parameter` | `Real`, `Integer`, `Boolean`, or an enumeration such as `CDL.Types.SimpleController`. CXF leaves the type out for an enumeration with no default |
| `quantities` | `Spec.member` | `temperature` or `difference`, for a value in kelvin |
| `expressions` | `Spec.member`, `Spec.block` or `Spec.block.parameter` | The CDL expression a converter lost. An older modelica-json writes the word `undefined` in its place |
| `names` | The id of a composite block | The spec name to give it |

# What is refused

- A class, unit, data type or property the tool does not know. An unknown property of another vocabulary is not refused, and goes to the report.
- The five CDL blocks no comp runs, among them `CivilTime` and `CalendarTime`.
- An input or output nothing drives, or one that two sources drive at once. An element of an array counts by itself.
- A wire that leaves its class, ends at a node the file does not hold, or joins two types, sizes or units. A wire from a temperature to a temperature difference is one.
- An array fed both whole and by element at once, or with an element left out or past the end.
- A wire into one element of an output of the class itself, and one into an element of a block whose size is a parameter. Both are plain CDL, and no form of these libraries carries them. Drive the output whole, or have the size as a whole number written out.
- A value that cannot be worked out at the file's own values, such as an element an array lacks or a division by zero.
- A list built by counting, such as `{2*i for i in 1:n}`, given to an array of blocks that is wired by element. Write its values out.
- A count, a size or the end of a range that is a Real, even one that is whole.
- A value whose size is not its parameter's, one outside the min and max the parameter has, and one in another unit. A bound may be one number or an array with one for each element. A value that its class switches off is not held to its bounds, as in the resolver, and the report names it. CXF has no word for a parameter that is switched off. So this works for a class of this repo, and not for one the files define. MBL's minimum flow bypass controller for a chiller plant gives its PI loop a `Td` of 0, under the minimum. It imports with this repo's `PIDWithEnable`, and is refused when that class is among the files.
- A Real given to an Integer. As in Modelica, a division is a Real, even `4/2`.
- A value given to a final or protected parameter, unless it repeats the class's own.
- A signal loop with no `Logical.Pre` or `Discrete.UnitDelay` in it, and no comparison of Reals. A loop with only a comparison imports, because the resolver [cuts it there](Resolver.md#loops), and the report names it.
- An expression outside the grammar of [Resolver](Resolver.md), or one of the wrong type.
- A unit that is not SI, such as a degree Celsius, or one that does not fit its quantity. CDL values are in SI units.
- An array or a block of more than 10,000 elements, its dimensions multiplied, an expression nested more than 50 deep, and one whose `for` turns more than 20,000 times.
- A value of a composite written in place that names a parameter which both it and the block around it have. Which one is meant is not said. Only `k` given as the value of `k` is clear: it is the one around the block.
- An enumeration the file defines, and a String parameter of the class itself.
- A name of a Xeto type for a spec. Name it under `names`.

A name Xeto cannot take, such as `zone-1` or `links`, is changed, and the report says so. Two names that meet once changed are refused.

Sizes, bounds and drivers are worked out at the parameters' default values. A composite block another one uses is checked again at the values it is given there. Where no default settles a size or a condition, the report says so under what was assumed. Set other values, and the same checks are not made again.

Values that only make sense together are not judged. A limiter whose lower limit is above its upper one imports. So does a `Sort` of more than 10 inputs, which the resolver then refuses.

# What was checked

Importing:
- 141 fault rules of [open-control-library](https://github.com/jscott3201/open-control-library): 133 import, with all 1,841 wires. Eight are refused for `CivilTime`.
- 35 sequences that an older modelica-json made from the Modelica Buildings Library, kept by [open-control-engine](https://github.com/jscott3201/open-control-engine). 17 import as they are. 17 import once the lost expressions, types and quantities are answered. One is refused for a unit per degree Fahrenheit.
- That project's 64 files made to be rejected. All are refused, each with a reason. In all but two the reason is the fault the project planted. Those two put a block inside an elementary one, which is refused first.
- That project's 47 other files of Guideline 36 sequences, some with blocks written in place. 38 import, and 3 ask for a quantity first. Three are refused because they list single elements of an array as connectors. Three are refused because the wires of a part that is switched off are missing from the file.
- Three optimal start files of that project are refused. Their blocks name parameters that only the block around them has, and one value is in kelvin per second, a unit the tool does not read.
- This repo's 189 Guideline 36 sequences, exported with `cdlExport` and imported again: the 116 for air handlers and terminal units, and the chiller plant's 73. Each gives the same blocks, conditions, values, units, sizes, bounds and wires. 33 of them need to be told which kelvins are differences. One name differs. Two plant sequences use `Generic.TrimAndRespond`, and an import takes it from `kw.cdl.g36.common`, not from the plant library's own copy. The two copies differ only in their descriptions.
- The plant's 73 sequences as modelica-json itself writes them, at the later commit this repo pins: all import, with 1,597 blocks and 3,070 wires.

Resolving: the imported sequences of this repo were compiled as two libraries and resolved with the parameters of each controller instance of [validation/mbl-g36](https://github.com/lincolnharmer/cdl-hx-comps/tree/main/validation/mbl-g36), beside this repo's own. This was done once, and no script here repeats it. Point specs and class names aside:
- Of the plant's 175 instances 172 give the same graph. The other three lack a unit that this repo worked out and the file does not say.
- Of the 17 air-side ones 6 give the same graph, and 9 lack such a unit. Two fan-powered boxes with a series fan import, and the resolver refuses them: MBL gives a damper position hysteresis the unit m³/s, and this repo's own spec corrects it.

Running, on a stock Haxall 4.0.7 and a stock SkySpark 4.0.7 ([validation/cxf-import](https://github.com/lincolnharmer/cdl-hx-comps/tree/main/validation/cxf-import)):
- Three fault rules, one sequence and the example, against 60 values worked out by hand.
- All 133 fault rules and 32 sequences, every output at every minute, against a second evaluation written from the CDL definitions. 111 of 323,400 values differ, in five rules. All five take a moving average, which Haxall takes of straight lines between the samples.

Not checked:
- An imported Guideline 36 sequence was resolved, and was not run.
- Sequences with a PID, a trim and respond or a matrix gain have no second evaluation. They were imported and compiled, and most were not run.
- No file from a commercial tool was tried. The two public projects share an author.
- Nothing was run on a real building.
