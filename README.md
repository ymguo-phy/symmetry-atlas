# 3D Crystal Symmetry Atlas

[中文说明](README.zh-CN.md) · [Download ZIP](https://github.com/ymguo-phy/symmetry-atlas/archive/refs/heads/main.zip) · [Data and methods](tables/README.md) · [Build guide](scripts/README.md)

Explore group–subgroup relations across ordinary, magnetic and spin symmetries. Select a group to see which operations it gains or loses, then follow the links between point groups and space groups.

**Run offline.** Extract the ZIP and open `index.html` in a browser. The graph and inspector work from the [HTML file alone](https://github.com/ymguo-phy/symmetry-atlas/raw/refs/heads/main/index.html). Keep the `tables/` folder beside it for CSV downloads.

![The orthorhombic group mmm and its three supergroups and three subgroups, arranged across crystal systems](viewer/map-preview.png)

## Read a symmetry change

1. In **Point groups**, press `/`, enter `mmm` and press **Enter**.
2. Follow the red arrow to `222`. The label `−{i, 3σ}` means the group loses inversion and three mirror reflections. Its three twofold rotations remain.
3. Select `222`. The same link now reads `+{i, 3σ}` in green. The arrow always points from supergroup to subgroup. The sign describes the change from your selection.

Right-click a node to jump to a related layer. Dashed links show cross-layer correspondences. Drag a card or a crystal-system region to rearrange the graph, scroll to zoom and use **PNG** to export the current view.

## Compare two spin point groups

In **Spin point groups**, search for `SPG 478` and then `SPG 479`. Both show D∞h and 2/m. Open **Inspect [U ∥ R]** in the group inspector and choose spatial inversion `R1`.

| Local ID | Representative spin space group | Spin action paired with inversion |
| --- | --- | --- |
| SPG 478 | `10.2.1.1.L` | U₊ preserves the spin-axis direction |
| SPG 479 | `10.3.1.1.L` | U₋ reverses it |

The pairing distinguishes the two types. The graph opens on a single group and its direct neighbors. Choose **All types** for the full diagram. [See the operation matrices and inclusion test](tables/README.md#spin-point-groups).

## Coverage

| Layer | Catalog entries | Relations | Scope |
| --- | ---: | ---: | --- |
| Point groups | 32 | 80 | Maximal proper subgroup types |
| Space groups | 230 | 2,058 | Lattice-preserving and crystal-class-preserving embeddings |
| Magnetic point groups | 122 | 459 | Shubnikov types I–III |
| Magnetic space groups | 1,651 | 10,109 | Fixed unprimed translation lattice |
| Spin point groups | 4,508 | 28,996 | Direct inclusions within this catalog |
| Spin space groups | 130,065 | 8,436 | Fixed translation lattice for the 1,421 collinear labels |

The counts refer to relation records. Several embeddings can give the same relation. Spin point group IDs are local to this build. Five spin space group labels lack a verified assignment, and 27 magnetic space group embeddings remain unresolved. [Coverage details and source tables](tables/README.md)

## Work with the project

- **Use the data.** The [CSV directory](tables/) contains catalogs, relations, operation changes and the mappings used to verify them.
- **Edit the viewer.** Change the [HTML template](viewer/atlas.template.html) or [graph renderer](viewer/atlas-map.js), then run `python build_viewer.py` from the repository root. This step uses the Python standard library.
- **Recompute the tables.** Follow the [build guide](scripts/README.md) for the pinned dependencies, source data and command order.

The atlas draws on spglib, PyXtal and FindSpinGroup. The [data guide](tables/README.md#sources-and-attribution) records their versions, papers and [third-party license notices](licenses/).
