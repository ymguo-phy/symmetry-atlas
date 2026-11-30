# 3D Crystal Symmetry Atlas

An interactive, standalone browser atlas of three-dimensional crystallographic symmetry hierarchies across **point groups**, **space groups**, **magnetic point groups**, **magnetic space groups**, **spin point-group projections**, and **spin space groups**.

## Overview & Visual Design

Layout review informed by [Unslop by Damir Sokolovsky](https://heydamir.design/unslop) (CC BY 4.0).

Open `index.html` directly in any modern browser—no build step, package manager, or local server is required.

- **Crystal-System Organization:** The crystallographic point-group view opens in the standard Hasse reference layout. Space groups are grouped by crystal system, magnetic point groups by spatial projection, and spin point-group projections by the crystal class of $G_0$. Seven translucent convex hulls track the seven crystal systems (`Triclinic`, `Monoclinic`, `Orthorhombic`, `Tetragonal`, `Trigonal`, `Hexagonal`, `Cubic`). Drag individual cards to adjust node positions, drag the open interior of a crystal-system hull to move the entire system, and click **Reset** to restore the default layout.
- **Publication Typography:** Group symbols are typeset following *International Tables for Crystallography* (IUCr) conventions with true overbars ($\bar{1}, \bar{3}, \bar{4}, \bar{6}$), lowered screw-axis and BNS antitranslation subscripts ($P2_1/c$, $P_S\bar{1}$, $C_cmcm$), prime notation ($′$) for time reversal, and Schoenflies symbols ($D_{6h}$, $O_h$, $C_{\infty v}$). Parent point-group numbers `PG 1–32` follow the Bilbao SPGENPOS catalog.
- **Subgroup Relations & Operation Changes:** Selecting a group highlights direct maximal supergroups (**green**) and maximal subgroups (**red**), with arrows always directed from supergroup to subgroup. Edge labels show the operations gained (`+`) or lost (`−`) relative to the selected group—for example, from $6/mmm$ to $6/m$ the edge is labeled `−{6C₂, 6σ}`. Multiple distinct operation changes between the same pair of group types are separated by `/`. Subgroup indices `[G:H]` and space-group *t*/*k* types appear in the right-hand **Group Inspector**, alongside structured crystallographic invariants (crystal system, Laue class, group order, lattice centering, centrosymmetry, Sohncke/enantiomorphic and polar properties, Shubnikov Type I–IV, and spin configuration / wave type).
- **Navigation, Export & Reference:** Pan by dragging, zoom with the scroll wheel (or `+`/`−`), press `/` to search by Hermann–Mauguin symbol, Schoenflies notation, ITA/BNS/PG number, crystal system, or FSG label, right-click any node for a quick cross-layer menu, toggle **Cross-Layer** dashed projection links, switch between **Light / Dark** themes, export high-DPI **PNG** figures, and open the built-in **Notation** dialog for operation definitions and data citations.

## Symmetry Operation Notation

- $C_n$: proper $n$-fold rotation; coefficient indicates the number of operations in the coset difference.
- $\sigma$: mirror reflection plane; $i$: spatial inversion; $iC_n$: improper rotoinversion.
- $\tilde{C}_n$, $\tilde{\sigma}$: non-symmorphic screw rotation and glide reflection, counted modulo pure lattice translations (classified by a pure rotation or reflection representative when one exists in the coset).
- $′$, $\Theta$: time-reversal (anti-unitary) operation.
- $U_-$: collinear spin-flip operation reversing magnetic moment orientation along the spin axis.
- $\{E \mid \tau\}$: non-trivial fractional translation component.
- $T^G \setminus T^H$: pure lattice translations present in supergroup $G$ and lost in a *klassengleiche* (*k*-type) subgroup $H$.

See the [IUCr Commission on Crystallographic Nomenclature report on symmetry elements and operations](https://www.iucr.org/who-we-are/commissions/commission-on-crystallographic-nomenclature/published-reports/symsym).

## Coverage & Scientific Scope

| Layer | Catalog Size | Verified Relation Coverage & Boundaries |
|---|---:|---|
| Crystallographic Point Groups | 32 | 80 maximal proper subgroup type relations. |
| Crystallographic Space Groups | 230 | 2,058 relations merged by parent type, child type, *t*/*k* class, and index from 8,867 PyXtal embeddings. Does not exhaust arbitrary supercells. |
| Magnetic Point Groups | 122 | 459 maximal proper subgroup type relations across Shubnikov Types I–III; equivalent axis settings are merged by MPG ID. |
| Magnetic Space Groups | 1,651 | 10,109 identified type relations across BNS Types I–IV, restricted to maximal subgroups preserving the unprimed pure translation lattice. 27 enumerated embeddings unrecognized by spglib are listed separately and not drawn as known edges. Magnetic cell enlargements are excluded. |
| Spin Point-Group Projections | 157 spin-side symbols | Cataloged by pairing the spin-side point group with the spatial $G_0$ crystallographic point group across 130,060 FindSpinGroup labels. A single pair may admit multiple spin–space couplings. |
| Spin Space Groups | 130,065 catalog labels | Collinear batch covers all 1,421 collinear (`.L`) labels with 9,836 verified pure-translation-preserving embeddings merged into 8,436 maximal type relations. Overview aggregates inter-cluster edges across 230 $G_0$ clusters; cluster detail shows intra-cluster edges, with cross-cluster supergroups/subgroups in the inspector and node menu. |

From any crystallographic point group, the inspector links to its space groups, magnetic point groups (by spatial projection), magnetic space groups (via MPG), and spin groups (via $G_0$). Space-group menus distinguish spin space groups by $G_0$ and $L_0$ roles. Full spin–space paired operations are linked directly to the online FindSpinGroup database. All CSV files are UTF-8 with BOM; when opening in spreadsheets, import BNS, MPG ID, and FindSpinGroup label columns as text.

## Data Sources & Verification

- **Point Groups & Magnetic Point Groups:** Rotation matrices extracted from spglib; subgroup closure and maximal proper subgroups are computed directly from operation tables and merged by type. Magnetic point-group classification is cross-checked by spatial point group, unprimed subgroup, and group order.
- **Operation Changes:** Generated via `python build_operation_changes.py` (Python 3.13, `requirements.txt`) into `tables/operation_changes.csv`, then bundled via `python build_viewer.py`. Space-group *t*-type labels verify operation inclusion and translation lattices under each PyXtal transformation; magnetic and collinear spin space-group labels derive from verified embedding operation indices.
- **Crystallographic Space Groups:** Built from pinned [PyXtal `t_subgroup.json` / `k_subgroup.json`](https://github.com/qzhu2017/PyXtal/tree/653fcfd049c2e4c06004cee70885b2d9e6b13faf/pyxtal/database) (`653fcfd`). `space_group_embeddings.csv` preserves the raw $3 \times 4$ $[P \mid p]$ basis/origin transformations; isomorphic cell enlargements remain proper subgroups. For exhaustive supercell listings, consult the [International Tables Symmetry Database](https://symmdb.iucr.org/).
- **Magnetic Space Groups:** Operations extracted from [spglib v2.6.0](https://spglib.readthedocs.io/en/v2.6.0/api/python-api.html) default settings; maximal subgroups are enumerated in the finite quotient modulo unprimed pure translations and identified to BNS types. Because the kernel of the spatial-rotation projection has order 1 or 2, every maximal subgroup is either the preimage of a maximal spatial point-group subgroup or an index-2 subgroup avoiding the order-2 kernel. Operation indices in CSV tables are 1-based in the order returned by `get_magnetic_symmetry_from_database(UNI)`. This translation-preserving scope differs from [Litvin's index-bounded Magnetic Group Tables](https://www.iucr.org/what-we-do/publications/books/Magnetic-Group-Tables).
- **Spin Space Groups:** Cataloged from `ssg_label_acc_kpoint_wave_index_20260604.json` bundled in [FindSpinGroup 0.16.5](https://pypi.org/project/findspingroup/0.16.5/). Without an upper bound on magnetic supercells, the number of SSGs is infinite; see [Chen et al., *Phys. Rev. X* **14**, 031038 (2024)](https://doi.org/10.1103/PhysRevX.14.031038). Mapping SSGs to MSGs requires fixing spin orientation relative to the crystal lattice, so no SSG–MSG edges are fabricated from $G_0$/$L_0$ alone.
- **Spin Point-Group Projections:** Non-trivial spin-side point groups are read from `ssg_map.db` (FindSpinGroup 0.16.5), augmented by axial continuous symmetry (collinear `.L`) or pure-spin mirror planes (coplanar `.P`/`.P1`/`.P2`), with coplanar 222 special cases resolved via `coplanar_222_lookup_v0924.json`. Five legacy labels lack a verifiable identify-index entry and are left blank in CSV.
- **Collinear Spin Space Group Relations:** After quotienting the shared continuous pure-spin subgroup, each operation consists of a real-space affine transformation and a spin-axis sign flip, matching the operation algebra of Type I, III, and IV magnetic space groups ([Xiao et al., *Phys. Rev. X* **14**, 031037 (2024)](https://doi.org/10.1103/PhysRevX.14.031037)). Scripts verify identity, pure translation lattice, subgroup index, and closure for every embedding; the 27 embeddings unrecognized by spglib are re-identified via FindSpinGroup. Because spglib 2.6.0 duplicates operation sets for BNS `37.184` and `37.186`, `35.37.2.1.L` and `42.37.2.1.L` are reconstructed from verified embeddings before enumerating their maximal proper subgroups (recorded in `spin_space_group_collinear_catalog.csv` and `spin_space_group_recovered_embeddings.csv`).

## Local Development

To modify the web interface only, edit `atlas.template.html` or `atlas-map.js` and rebuild `index.html` from the existing `tables/*.csv` files using only the Python standard library:

```bash
python build_viewer.py
```

Refresh `index.html` in your browser. Do not edit the generated `index.html` directly.

To recompute the underlying symmetry tables (Python 3.11+):

```bash
python -m venv .venv
python -m pip install -r requirements.txt
python build_tables.py --pyxtal-database vendor/pyxtal
python build_spin_points.py
python build_spin_edges.py
python build_operation_changes.py
python build_viewer.py
```
