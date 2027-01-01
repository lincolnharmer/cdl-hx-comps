<!--
title:      Intro
author:     Lincoln Harmer
created:    31 Oct 2026
copyright:  Copyright (c) 2026, kW Engineering
license:    Licensed under the Academic Free License version 3.0
-->

# Overview

The Control Description Language (CDL) is the block language of ANSI/ASHRAE Standard 231-2026. Clause 7 of that standard defines 132 elementary blocks: logic, math, timers, sampling, routing, PID control and psychrometrics. A control sequence is a composite of those blocks, wired by connections. LBNL's Guideline 36 sample library writes the ASHRAE Guideline 36 sequences for air handlers, terminal units and chiller plants in CDL.

These libraries carry CDL and that sample library into Xeto, for the component engine of Haxall and SkySpark. They run on a stock Haxall 4.0.7 or SkySpark 4.0.7. The comps come from Haxall's `hx.comps` and from `kw.cdl.comps`, a library in this repo.

Every CDL elementary block the libraries run is a comp, a link, a small composite of comps, or an array class that expands onto comps. Five classes with no comp and no Guideline 36 use are refused by name. `kw.cdl` does not model the blocks a second time. It records, for each CDL class, which comp runs it and what CDL calls that comp's slots. A Guideline 36 sequence is a composite spec whose children are typed as those comps and wired on their slot names. The sequence's own parameters and connectors keep their CDL names, so it still reads in CDL terms from outside.

# Source

The specs are generated, not written by hand. The source is LBNL's Modelica Buildings Library (MBL), the reference implementation of CDL, read through modelica-json. CXF carries no MBL version, so the generator pins it and names it in every generated file header:

| Source | Version |
|-|-|
| Modelica Buildings Library | 14.0.0, commit `ad48324b74e9751e2e49dac5fe3c4dcb546755a2` |
| modelica-json | commit `5460add3b273286157412d8f5992493bd48ab061` |

The chiller plant, `kw.cdl.g36.plant`, has pins of its own. The older modelica-json cannot read 16 of its classes, and one class was corrected after the release:

| Source | Version |
|-|-|
| Modelica Buildings Library | master branch of 23 December 2026, commit `a81f60acc3fbf98909a3437970e68d2475cb419c` |
| modelica-json | commit `194db6d0dcebc41fbfe37662176eaa7728260b1c` |

Every generated spec names the MBL class it came from in `cdlClass`. Every elementary class also records its Clause 7 number.

The generator is in this repo, under `src/gen`, in Python. It rebuilds its inputs from MBL with modelica-json, checks every input file against a committed sha256 manifest, and writes the five libraries. Run on the pinned versions, it writes them byte for byte as committed. The repo keeps neither MBL's source nor modelica-json's output: MBL's `.mo` files are downloaded by the commit the 14.0.0 release tag points to, and checked against their own sha256 manifest, and the modelica-json output is rebuilt on each machine. The repo's readme lists the prerequisites and the commands.

ASHRAE 231 links the Guideline 36 sample library informatively (A2.1) and does not make it normative. The G36 specs are the sample library's types, not the text of Guideline 36.

# Libraries

| Library | Depends on | Content |
|-|-|-|
| `kw.cdl.comps` | `sys`, `sys.comp`, `hx.comps`, `pi` | The comps CDL needs that Haxall 4.0.7 lacks or runs otherwise, bound to the pod `cdlComps`. See [Comps](Comps.md). |
| `kw.cdl` | `sys`, `sys.comp`, `hx.comps`, `kw.cdl.comps` | One `CdlClass` instance per elementary class, naming the comp that runs it. The 28 array classes as abstract specs, four classes composed from comps, the classes refused by name, the four CDL enumerations, the block base, `CdlConstants` and the meta tags. See [Blocks](Blocks.md). |
| `kw.cdl.g36.common` | `sys`, `sys.comp`, `hx.comps`, `kw.cdl.comps`, `kw.cdl`, `ph`, `ph.points`, `ph.points.x` | The Generic, Types, ThermalZones, VentilationZones and ZoneGroups packages: 14 composites, 10 enumerations and 4 packages of constants. |
| `kw.cdl.g36.ahu` | as `kw.cdl.g36.common`, and `kw.cdl.g36.common` | The AHUs package (single-zone and multiple-zone VAV air handlers) and the FanCoilUnits package: 42 composites. |
| `kw.cdl.g36.terminal` | as `kw.cdl.g36.common`, and `kw.cdl.g36.common` | The TerminalUnits package, the controllers and subsequences of ten terminal unit families: 60 composites. |
| `kw.cdl.g36.plant` | as `kw.cdl.g36.common` | The Plants.Chillers package, a primary-only chiller plant: 73 composites and 4 enumerations, with the shared classes it uses. See [Sequences](Sequences.md#the-chiller-plant). |
| `kw.cdl.resolve` | `sys`, `axon`, `hx` | The Axon functions `cdlResolve` and `cdlExport`, bound to the pod `cdlResolve`. See [Resolver](Resolver.md). |
| `kw.cdl.doc` | `sys` | This documentation. |

`kw.cdl.g36.ahu` and `kw.cdl.g36.terminal` each depend on `kw.cdl.g36.common`, and never on each other. `kw.cdl.g36.plant` depends on neither, and not on `kw.cdl.g36.common`. FanCoilUnits sits in `kw.cdl.g36.ahu` because it instantiates `AHUs.SingleZone.VAV.SetPoints.ModeAndSetPoints`.

The libraries depend only on open platform libraries and Project Haystack's `ph` libraries. They name no other building ontology. No library is `hxSysOnly`, so a project can enable them.

# Requirements

You need a stock Haxall 4.0.7 or SkySpark 4.0.7, and nothing else. No part of it is patched. Haxall 4.0.6 and earlier do not work.

To install, unzip the [release file](https://github.com/lincolnharmer/cdl-hx-comps/releases/tag/v0.8.0) over the directory of your Haxall or SkySpark. It adds two Fantom pods, `cdlComps` and `cdlResolve`, and eight Xeto libraries, and replaces no file. The [readme](https://github.com/lincolnharmer/cdl-hx-comps#installing) gives the commands for Haxall and SkySpark, for Windows too. It also says how to build them yourself.

Until January 2027 the comps came from a fork of Haxall, whose pull requests were closed without being merged.

# Status

Version 0.8.0 is an alpha release, and the first one. Names, slots and behavior can change in the next. The [readme](https://github.com/lincolnharmer/cdl-hx-comps#status) says what was checked. Nothing here has run on real equipment.

What is here:
- the five generated libraries and `kw.cdl.comps`, compiled on Haxall 4.0.7;
- the generator, which regenerates the five libraries from MBL (`src/gen`);
- an importer for other tools' CXF (`src/gen/cxf_import.py`). See [Import](Import.md);
- the resolver, `cdlResolve`, which turns one configured composite into a runnable comp graph. See [Resolver](Resolver.md);
- a validation of the resolved Guideline 36 controllers, and of the plant's subsequences, against MBL's own validation results. See [Resolver](Resolver.md#validation);
- an [example](Resolver.md#running-under-a-server) that runs a sequence under a server;
- this documentation.

What is not here yet:
- **Binding.** No binder that matches connectors to a building's points is in this repo. See [Points](Points.md).
- **Layout.** The libraries do not carry CDL placement, so a block editor lays a sequence out on its own.
- **Hot water plants, and chiller plants with secondary pumps.** LBNL's library has none.
