# Build the atlas

[Project overview](../README.md) · [Data and methods](../tables/README.md)

Run commands from the repository root. The published [index.html](../index.html) already includes the viewer and its data.

## Rebuild the viewer

With the checked-in CSVs, this command uses only the Python standard library.

```sh
python build_viewer.py
```

The builder reads [the template](../viewer/atlas.template.html), [the graph renderer](../viewer/atlas-map.js) and [the tables](../tables/). It checks group identifiers, relation endpoints, operation labels and spin point assignments before replacing `index.html`. Edit the sources to keep changes across builds.

## Recompute the data

This writes the CSVs in `tables/`. Use Python 3.11 or later. The reference build uses Python 3.13 and the versions in [requirements.txt](../requirements.txt). Keep assertions enabled throughout the build.

### Set up Python

On Windows with PowerShell

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

On macOS or Linux

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### Run the generators in order

```sh
python -X utf8 scripts/build_tables.py --pyxtal-database vendor/pyxtal
python -X utf8 scripts/build_spin_points.py
python -X utf8 scripts/build_spin_edges.py
python -X utf8 scripts/build_spin_point_groups.py
python -X utf8 scripts/build_operation_changes.py
python -X utf8 build_viewer.py
```

| Step | Inputs and results |
| --- | --- |
| [Base catalogs](build_tables.py) | Reads [PyXtal data](../vendor/pyxtal/), spglib and FindSpinGroup. Writes the ordinary and magnetic catalogs, their subgroup tables and the spin space group catalog. |
| [Spin symbols](build_spin_points.py) | Resolves the spin-side display symbol for each FindSpinGroup label. |
| [Collinear subgroups](build_spin_edges.py) | Checks collinear embeddings and builds the setting correspondence used to validate the spin point groups. |
| [Paired spin point groups](build_spin_point_groups.py) | Reconstructs the paired operations, classifies representatives and computes direct inclusions. Reads the preceding two steps' outputs. |
| [Operation changes](build_operation_changes.py) | Computes operation differences for the other five layers. Spin point differences are already in their edge table. |
| [Viewer](../build_viewer.py) | Packages the validated tables and viewer into the standalone page. |

The base catalog and collinear subgroup scripts each use six worker processes by default. Pass `--jobs 2` to either command to reduce parallelism.

## Check the result

The pinned input data yield 21 CSVs. During magnetic group identification, spglib reports 27 unresolved embeddings. The collinear step recovers two unmatched settings. The [data guide](../tables/README.md#magnetic-groups) explains how the tables record these cases.

Open the regenerated page. In **Point groups**, select `mmm` and check for three supergroups and three subgroups. In **Spin point groups**, search for `SPG 1306`. The local graph should contain eight groups and seven edges. **All types** should show 4,508 groups and 28,996 edges.
