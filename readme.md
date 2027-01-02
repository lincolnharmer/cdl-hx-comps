# Overview

These Xeto libraries model the Control Description Language (CDL) of ANSI/ASHRAE Standard 231-2026 and LBNL's Guideline 36 sample library, which writes the ASHRAE Guideline 36 sequences in CDL. They run on a stock [Haxall](https://haxall.io/) 4.0.7 or SkySpark 4.0.7, where CDL runs on the component engine of `hx.comps`.

**[Download 0.8.0](https://github.com/lincolnharmer/cdl-hx-comps/releases/tag/v0.8.0)**, an alpha release, and see [Installing](#installing). Names, slots and behavior can change in the next one. See [Status](#status) for what was checked and what was not, and read [Known issues](src/xeto/kw.cdl.doc/KnownIssues.md) before you run a sequence on equipment.

The specs are generated from the Modelica Buildings Library (MBL), LBNL's reference implementation of CDL, read through modelica-json: MBL 14.0.0, and for the chiller plant a later commit of its master branch. The generator is in this repo, under `src/gen`. See [Regenerating](#regenerating).

# Libraries

| Library | Depends on | Content |
|-|-|-|
| `kw.cdl.comps` | `sys`, `sys.comp`, `hx.comps`, `pi` | The comps CDL needs that Haxall 4.0.7 lacks or runs otherwise, bound to the `cdlComps` pod |
| `kw.cdl` | `sys`, `sys.comp`, `hx.comps`, `kw.cdl.comps` | The CDL elementary classes, each mapped to the comp that runs it, plus the array classes, enumerations and meta tags |
| `kw.cdl.g36.common` | `sys`, `sys.comp`, `hx.comps`, `kw.cdl.comps`, `kw.cdl`, `ph`, `ph.points`, `ph.points.x` | Shared Guideline 36 types, constants and composites |
| `kw.cdl.g36.ahu` | as `kw.cdl.g36.common`, and `kw.cdl.g36.common` | Guideline 36 air handler and fan coil sequences |
| `kw.cdl.g36.terminal` | as `kw.cdl.g36.common`, and `kw.cdl.g36.common` | Guideline 36 terminal unit sequences |
| `kw.cdl.g36.plant` | as `kw.cdl.g36.common` | Guideline 36 chiller plant sequences, for primary-only plants |
| `kw.cdl.doc` | `sys` | Documentation |
| `kw.cdl.resolve` | `sys`, `axon`, `hx` | The Axon functions `cdlResolve` and `cdlExport`, bound to the `cdlResolve` pod |

The Fantom pod `cdlComps` (`src/fan/cdlComps`) holds the comps of `kw.cdl.comps`. See [Comps](src/xeto/kw.cdl.doc/Comps.md).

The Fantom pod `cdlResolve` (`src/fan/cdlResolve`) is the resolver. It turns one configured Guideline 36 sequence and its parameter values into a single flat graph of comps that runs as is. See [Resolver](src/xeto/kw.cdl.doc/Resolver.md). It also writes a composite back as CXF, the JSON-LD form of ASHRAE Standard 231: `cdlExport("kw.cdl.g36.common::GenericTimeSuppression")`.

`src/gen/cxf_import.py` goes the other way. It turns CXF that another tool wrote into a Xeto lib to review and install, with a report of what it mapped, refused and assumed. It binds no points and checks no sequence for safety. See [Import](src/xeto/kw.cdl.doc/Import.md).

# Model

Every CDL elementary block the libraries run is a comp of `hx.comps` or `kw.cdl.comps`, a link, a small composite of comps, or an array class that expands onto comps. Five classes with no comp and no Guideline 36 use are refused by name. `kw.cdl` holds one `CdlClass` instance per class, recording which comp runs it and what CDL calls the comp's slots. A Guideline 36 sequence is a composite whose children are typed as those comps and linked on their slot names, while its own parameters and connectors keep their CDL names. Each connector that reads or writes a building point names its Project Haystack point spec. A composite still carries CDL expressions, conditions and array sizes, which resolve when a sequence is instantiated for one piece of equipment.

The sequences are MBL's as written, its bugs included. On the air side two are known to matter: the economizer high limit works backwards, and cool-down and setup trade supply air temperatures. The chiller plant has three smaller ones. Read [Known issues](src/xeto/kw.cdl.doc/KnownIssues.md) before you run a sequence on equipment.

# Requirements

- Haxall 4.0.7 or SkySpark 4.0.7, as released. Nothing in it is patched or replaced. Version 4.0.6 and earlier do not work.
- Java, as your Haxall or SkySpark needs it. Haxall 4.0.7 was tested on Java 21.

# Installing

The [release](https://github.com/lincolnharmer/cdl-hx-comps/releases/tag/v0.8.0) has two files: `cdl-hx-comps-0.8.0.zip`, which holds everything below, and `SHA256SUMS`. To check the download, get both and run `sha256sum -c SHA256SUMS`.

| In the zip | What it is |
|-|-|
| `lib/fan/cdlComps.pod`, `lib/fan/cdlResolve.pod` | The two Fantom pods |
| `lib/xeto/kw.cdl*.xetolib` | The eight Xeto libraries of the table above |
| `cdl-hx-comps-0.8.0/` | `INSTALL.txt`, the license and notices, the changelog, the page of known issues, and the example `run_sequence.fan` |

Unzip it over the directory of your Haxall or SkySpark, the one that holds `bin` and `lib`. It adds these files and replaces none. Stop the server first if it runs.

1. Get Haxall 4.0.7, or skip this step and use your SkySpark 4.0.7.

   ```
   curl -LO https://github.com/haxall/haxall/releases/download/v4.0.7/haxall-4.0.7.zip
   unzip -q haxall-4.0.7.zip
   chmod +x haxall-4.0.7/bin/*
   export FAN_HOME=$PWD/haxall-4.0.7
   ```

   With SkySpark, set `FAN_HOME` to its directory: `export FAN_HOME=/path/to/skyspark-4.0.7`.

2. Unzip the release over it.

   ```
   curl -LO https://github.com/lincolnharmer/cdl-hx-comps/releases/download/v0.8.0/cdl-hx-comps-0.8.0.zip
   unzip cdl-hx-comps-0.8.0.zip -d $FAN_HOME
   ```

   Over an earlier copy of these files, use `unzip -o`.

3. Run the example. It resolves one small Guideline 36 sequence, runs it and prints its output. It needs no server.

   ```
   $FAN_HOME/bin/fan $FAN_HOME/cdl-hx-comps-0.8.0/run_sequence.fan
   ```

   After a line or two of Haxall's own, it prints these three. [Resolver](src/xeto/kw.cdl.doc/Resolver.md#running-a-graph) explains them.

   ```
   0 s  TSet 295.15 K  yAftSup true
   360 s  TSet 293.15 K  yAftSup false
   901 s  TSet 293.15 K  yAftSup true
   ```

On Windows, in PowerShell, with your own paths:

```
$env:FAN_HOME = "C:\haxall-4.0.7"
Expand-Archive cdl-hx-comps-0.8.0.zip -DestinationPath $env:FAN_HOME
& "$env:FAN_HOME\bin\fan.bat" "$env:FAN_HOME\cdl-hx-comps-0.8.0\run_sequence.fan"
```

On a Mac, unzip in Terminal as above. Dragging the `lib` folder in Finder replaces the one you have.

To remove the release, first take the libraries out of each project that has them, with `libRemove(["kw.cdl.resolve", ...])` and every `kw.cdl` name you enabled. Then stop the server and delete the files the table lists. A project that still names a deleted library logs an error at each start.

## In a project

Start the server. On SkySpark, open a project. A stock Haxall has one project, its database: `bin/hx init mydb` makes one and asks for a user and a port, `bin/hx run mydb` starts it, and its Axon shell is at `http://localhost:8080/`.

Then enable the libraries, in Axon, as an administrator. It answers `added`. This leaves out those the project already has, because `libAdd` refuses the whole list for one of them:

```
libAdd(["hx.comps", "ph.points", "ph.points.x", "kw.cdl.comps", "kw.cdl", "kw.cdl.g36.common",
  "kw.cdl.g36.ahu", "kw.cdl.g36.terminal", "kw.cdl.g36.plant", "kw.cdl.resolve"]
  .findAll(n => specLib(n, false) == null))
```

After that, `cdlResolve("kw.cdl.g36.common::GenericTimeSuppression", {})` returns a sequence as a graph, and `cdlExport("kw.cdl.g36.common::GenericTimeSuppression")` returns it as CXF.

A whole controller needs parameters. This resolves a multiple-zone air handler:

```
cdlResolve("kw.cdl.g36.ahu::AhusMultiZoneVavController",
  {eneStd:"ASHRAE90_1", venStd:"ASHRAE62_1", ashCliZon:"Zone_4B", minOADes:"DedicatedDampersAirflow",
   buiPreCon:"ReliefDamper", ecoHigLimCon:"FixedDryBulb"}
  .set("VUncDesOutAir_flow", 0.05).set("VDesTotOutAir_flow", 0.05))
```

The two `set` calls are there because an Axon dict literal takes no name that starts with a capital. This lists a controller's parameters, with the type, unit and default of each:

```
specSlots(spec("kw.cdl.g36.ahu::AhusMultiZoneVavController")).findAll(s => s.has("cdlParam"))
  .vals.map(s => {name: s["cdlName"], type: s["cdlType"], unit: s["cdlUnit"], val: s["val"], doc: s["doc"]}).toGrid
```

A parameter with no default that you leave out is refused by name. So is a value that is not one of an enumeration's, and the message lists those it has.

The documentation is also in the release, as markdown inside `lib/xeto/kw.cdl.doc.xetolib`, which is a zip file.

To run a graph under the server takes one Fantom function. The repo has an example to copy: see [Running under a server](src/xeto/kw.cdl.doc/Resolver.md#running-under-a-server).

The CXF importer is not in the zip. It is a Python tool in this repo: see [Import](src/xeto/kw.cdl.doc/Import.md).

# Status

Version 0.8.0, alpha. It is the first release. [CHANGELOG.md](CHANGELOG.md) says what is in it.

What was checked:
- The air-side controllers and the chiller plant were replayed against MBL's reference results, on a stock Haxall 4.0.7. Of 158 air-side outputs, all agree within 1e-3. Of 603 plant outputs, 589 do. [Resolver](src/xeto/kw.cdl.doc/Resolver.md#validation) has the details, the outputs that differ and why.
- The release files were installed by the steps above into a stock Haxall 4.0.7 and a SkySpark 4.0.7, both on Linux. On each, the example, a Guideline 36 air handler and the plant controller with two chillers were resolved and run, and both were exported as CXF.
- On a server of each, the libraries were enabled in a project, `cdlResolve` and `cdlExport` were called, and a sequence ran for some minutes while its points were changed.
- The CXF importer: [Import](src/xeto/kw.cdl.doc/Import.md#what-was-checked).

What was not:
- Nothing here ran on real equipment or a real building. Every check is a replay, a simulation or a server with points set by hand.
- A server on Windows, or anything on a Mac. On Windows, the commands above installed the release into a SkySpark 4.0.7 and ran the example.
- The chiller plant is for primary-only plants. LBNL has not written the secondary pumps, rotation of lead and lag equipment, or the handling of a chiller that fails. It comes from MBL's master branch and not from a release. [Sequences](src/xeto/kw.cdl.doc/Sequences.md#the-chiller-plant) says what it covers.
- MBL's own bugs are copied, not fixed. [Known issues](src/xeto/kw.cdl.doc/KnownIssues.md) lists those known.

Until January 2027 the comps came from a fork of Haxall, whose pull requests were closed without being merged.

# Building

You need this only to change the libraries or to check the release. In bash, from an empty directory. On Windows use Git Bash.

1. Get Haxall 4.0.7, or skip this step and use your SkySpark 4.0.7.

   ```
   curl -LO https://github.com/haxall/haxall/releases/download/v4.0.7/haxall-4.0.7.zip
   unzip -q haxall-4.0.7.zip
   chmod +x haxall-4.0.7/bin/*
   export FAN_HOME=$PWD/haxall-4.0.7
   ```

   With SkySpark, set `FAN_HOME` to its directory, the one that holds `bin` and `lib`: `export FAN_HOME=/path/to/skyspark-4.0.7`. The build only reads it.

2. Get this repo, and make it a Fantom work directory. The empty `fan.props` does that, so everything is built into the repo's own `lib`.

   ```
   git clone https://github.com/lincolnharmer/cdl-hx-comps
   cd cdl-hx-comps
   touch fan.props
   ```

3. Build the two pods, then the libraries.

   ```
   $FAN_HOME/bin/fan src/fan/cdlComps/build.fan
   $FAN_HOME/bin/fan src/fan/cdlResolve/build.fan
   $FAN_HOME/bin/fan xeto build kw.cdl.comps kw.cdl kw.cdl.g36.common kw.cdl.g36.ahu kw.cdl.g36.terminal kw.cdl.g36.plant kw.cdl.resolve kw.cdl.doc
   ```

   The last command must end with `Success`. It writes eight `.xetolib` files to `lib/xeto`, and the first two write `cdlComps.pod` and `cdlResolve.pod` to `lib/fan`.

4. Run the example. It resolves one small Guideline 36 sequence, runs it and prints its output. [Resolver](src/xeto/kw.cdl.doc/Resolver.md#running-a-graph) explains it.

   ```
   $FAN_HOME/bin/fan examples/run_sequence.fan
   ```

5. Run the tests, if you like.

   ```
   $FAN_HOME/bin/fant cdlComps
   CDL_RESOLVE_SRC=$PWD/src $FAN_HOME/bin/fant cdlResolve
   ```

6. Make the release files, if you like. [release/package.py](release/package.py) zips what you built and writes `SHA256SUMS`. It refuses a build of anything but a clean commit.

   ```
   python3 release/package.py dist
   ```

To use your own build in a server, unzip `dist/cdl-hx-comps-0.8.0.zip` over it as [Installing](#installing) says.

# Regenerating

The generator in `src/gen` rebuilds the five generated libraries: `kw.cdl`, `kw.cdl.g36.common`, `kw.cdl.g36.ahu` and `kw.cdl.g36.terminal` from MBL 14.0.0, and `kw.cdl.g36.plant` from a later commit. It is Python with no packages beyond the standard library; the tests need pytest. Run on the pinned versions, it writes `src/xeto/kw.cdl*/` byte for byte as committed.

The repo keeps no MBL source and no modelica-json output. The generator's inputs are rebuilt on each machine:
- `regen_cxf.sh` runs modelica-json over MBL and writes its output into a source directory outside the repo, `~/.cache/kw-cdl/source` unless `KW_CDL_SOURCE` names another. It empties that directory first, so it refuses one inside the repo, and a non-empty one it did not write itself. It then checks every file against `src/gen/source_manifest.json`. A file missing, differing or unlisted stops it, naming the file. `generate.py` makes the same check before it reads anything.
- `regen_plant.sh` does the same for the plant library, from its own two clones, into `~/.cache/kw-cdl/source-plant` or `KW_CDL_PLANT_SOURCE`, checked against `src/gen/source_manifest_plant.json`. `src/gen/stamp_plant.json` names the two commits.
- `generate.py` downloads the 132 CDL `.mo` files it reads from MBL's repository at the release commit, into `~/.cache/kw-cdl/mbl` unless `KW_CDL_MBL_CACHE` names another, and checks each one against `src/gen/mbl_manifest.json`.

Prerequisites:
- Python 3.12 or later, and pytest 9 for the tests.
- Node.js with npm, for modelica-json.
- git and bash (Git Bash on Windows).
- A clone of [modelica-buildings](https://github.com/lbl-srg/modelica-buildings) at tag `v14.0.0`, commit `ad48324b74e9751e2e49dac5fe3c4dcb546755a2`.
- A clone of [modelica-json](https://github.com/lbl-srg/modelica-json) at commit `5460add3b273286157412d8f5992493bd48ab061`. `regen_cxf.sh` copies `src/gen/package-lock.json` into it and runs `npm ci` there, which replaces its `node_modules`.
- For the plant library, a second clone of each: modelica-buildings at commit `a81f60acc3fbf98909a3437970e68d2475cb419c` and modelica-json at commit `194db6d0dcebc41fbfe37662176eaa7728260b1c`. `generate.py --no-plant` leaves that library alone and needs neither.
- Network access to github.com for the `.mo` download.

From the repo root, in bash:

```
git clone https://github.com/lbl-srg/modelica-buildings ../mbl
git -C ../mbl checkout ad48324b74e9751e2e49dac5fe3c4dcb546755a2
git clone https://github.com/lbl-srg/modelica-json ../modelica-json
git -C ../modelica-json checkout 5460add3b273286157412d8f5992493bd48ab061

git clone https://github.com/lbl-srg/modelica-buildings ../mbl-plant
git -C ../mbl-plant checkout a81f60acc3fbf98909a3437970e68d2475cb419c
git clone https://github.com/lbl-srg/modelica-json ../modelica-json-plant
git -C ../modelica-json-plant checkout 194db6d0dcebc41fbfe37662176eaa7728260b1c

MBL_DIR=$PWD/../mbl MJ_DIR=$PWD/../modelica-json bash src/gen/regen_cxf.sh    # rebuild and check the inputs
MBL_PLANT_DIR=$PWD/../mbl-plant MJ_PLANT_DIR=$PWD/../modelica-json-plant bash src/gen/regen_plant.sh
python3 -X utf8 src/gen/generate.py                                             # write the libraries and reports
python3 -X utf8 src/gen/class_facts.py                                          # write the facts cxf_import.py reads
git status --short src                                                          # a regeneration changes nothing
python3 -X utf8 src/gen/check_open_libs.py                                      # depends, notices, names
MBL_DIR=$PWD/../mbl MBL_PLANT_DIR=$PWD/../mbl-plant python3 -X utf8 -m pytest src/gen -q -p no:cacheprovider    # the generator's tests
```

Where `python3` is not the Python 3 interpreter, as on many Windows installs, run `python` instead; `regen_cxf.sh` makes that choice itself. On Windows, give `KW_CDL_SOURCE` and `KW_CDL_MBL_CACHE` as Windows paths if you set them.

The tests that read the source directory, the `.mo` cache or `MBL_DIR` are marked `inputs`. When one of those is missing or does not verify, they skip and the run ends with a line naming what is missing; the other tests run either way. The plant library's are marked `plant_inputs`, and need `MBL_PLANT_DIR` and its source directory as well. A few tests run only where more is installed, and skip elsewhere:
- `FAN_HOME` holds a Haxall toolchain: the xeto compiler's reading of the depends, and the xetolib packaging check.
- `CDL_FAN_WORK` names a work directory that holds the built `cdlComps` pod and `kw.cdl.comps`, such as this repo after [Building](#building), beside `FAN_HOME`: the comp semantics check. `CDL_BASH` names the shell that runs it, `bash` by default (Git Bash on Windows).
- `HX_COMPS_SRC` names `src/xeto/hx.comps` of a haxall checkout at tag `v4.0.7`: the check of `hx_comps_index.json`.
- `CDL_EXPORTS` names a directory of the 189 Guideline 36 sequences as CXF, which `validation/cxf-import/export.sh` makes: the round trip of export and import.
- `src/gen/cxf_corpora.py`, run once, fetches two public projects at pinned commits: the importer's tests on their files. `KW_CDL_CXF_CACHE` moves them from `~/.cache/kw-cdl/cxf`.
- `HAYSTACK_XETO_SRC` names a Project Haystack xeto checkout's `src/xeto` at commit `23be968cdf07dd23ce59c69a159608084c363451`: the checks of `xeto_names.json` and `ph_tags.json`.

# Documentation

Browse the markdown documentation in this repo: [kw.cdl.doc](src/xeto/kw.cdl.doc/index.md).

# Validation

[validation/mbl-g36](validation/mbl-g36/README.md) replays MBL's Guideline 36 validation models through the resolver on a stock Haxall 4.0.7, the air-side controllers and every chiller plant model, and compares every output with MBL's reference results. It downloads MBL at run time. No MBL results are kept in this repo.

[validation/cxf-import](validation/cxf-import/README.md) imports CXF from two public projects and runs it on the component engine: five sequences against values worked out by hand, and 165 against a second evaluation written from the CDL definitions.

# License

kW Engineering's work is licensed under the Academic Free License version 3.0 ([LICENSE](LICENSE)). So are the files `kw.cdl.comps` and `cdlComps` take from Haxall, which keep SkyFoundry's copyright line. The `NOTICE` of each library that carries MBL's material reproduces the MBL license, which covers the MBL names, defaults and descriptions the specs carry.
