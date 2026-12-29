# Data and methods

[Project overview](../README.md) · [Rebuild the tables](../scripts/README.md)

The atlas separates a **group type** from an **embedding**, which specifies how a subgroup sits inside a parent. An edge may summarize several embeddings. In an edge table, `parent` is the supergroup G, `child` is the subgroup H, and `index` is [G:H], the number of cosets of H in G.

The CSVs use UTF-8 with a byte order mark. Import BNS numbers, magnetic point group IDs and FindSpinGroup labels as text to preserve their punctuation and trailing digits.

| Layer | Catalog | Relations | Lookup key |
| --- | ---: | ---: | --- |
| Point groups | [32](point_groups.csv) | [80](point_group_edges.csv) | Hermann–Mauguin symbol |
| Space groups | [230](space_groups.csv) | [2,058](space_group_edges.csv) | ITA number |
| Magnetic point groups | [122](magnetic_point_groups.csv) | [459](magnetic_point_group_edges.csv) | Magnetic point group ID |
| Magnetic space groups | [1,651](magnetic_space_groups.csv) | [10,109](magnetic_space_group_edges.csv) | BNS number |
| Spin point groups | [4,508](spin_point_groups.csv) | [28,996](spin_point_group_edges.csv) | Local SPG number |
| Spin space groups | [130,065](spin_space_group_catalog.csv) | [8,436](spin_space_group_edges.csv) | FindSpinGroup label |

## Operation labels

[Operation changes](operation_changes.csv) contains 21,142 rows keyed by layer, parent, child, index and subgroup kind. Spin point group edges carry their own `removed_pairs`. The viewer assigns the sign relative to the selected group. Multiple descriptions separated by `/` correspond to distinct changes for the same relation.

| Symbol | Meaning |
| --- | --- |
| E, i, σ | Identity, inversion, mirror reflection |
| Cₙ, iCₙ | Rotation of order n, or that rotation combined with inversion |
| C̃ₙ, σ̃ | Screw rotation, glide reflection, counted modulo lattice translations |
| ′, Θ | An operation combined with time reversal, or time reversal alone |
| {E ∣ τ} | Fractional translation |
| Tᴳ ∖ Tᴴ | Parent translations lost in a k-type subgroup |
| U ∥ R | Spin transformation U paired with spatial operation R |

Coefficients count operations. For example, the change from `6/mmm` to `6/m` is `−{6C₂, 6σ}`. It removes six twofold rotations and six mirror reflections.

## Ordinary groups

Point group relations follow from closure of rotation matrices and enumeration of maximal proper subgroups. The viewer numbers the 32 crystallographic classes in Bilbao SPGENPOS order.

Space group relations group [8,867 embeddings](space_group_embeddings.csv) by parent, child, kind and index. A **t** relation preserves the translation subgroup. A **k** relation preserves the crystal class. Cell enlargement can give a proper subgroup with the same ITA number. The final twelve embedding fields encode the three rows of the basis and origin transformation [P ∣ p]. The included PyXtal snapshot sets the range of supercells.

## Magnetic groups

Point group identification checks the spatial point group, unprimed subgroup and group order. Equivalent axis settings share an ID.

For magnetic space groups the calculation holds the unprimed translation lattice fixed. It enumerates maximal subgroups in the finite quotient by pure unprimed translations. The kernel of the spatial rotation map has order one or two. The search includes preimages of maximal spatial subgroups and index-two subgroups avoiding a nontrivial kernel.

The [11,893 identified embeddings](magnetic_space_group_embeddings.csv) refer to operations by **one-based** index in the default setting returned by spglib 2.6.0 for the parent UNI number. The [27 unresolved embeddings](magnetic_space_group_unresolved.csv) retain their parent and operation indices without a child assignment.

## Spin point groups

![A local spin point group diagram with SPG 1306 selected and the paired operation inspector open](../viewer/spin-preview.png)

The builder removes the translation from each spin space operation and keeps its [U ∥ R] pair. A spin translation can therefore supply a nonidentity U over the spatial identity. The construction includes the pure spin mirror for coplanar order and the continuous spin symmetry of collinear order. [Spin point group definition, §2.3](https://journals.iucr.org/a/issues/2025/04/00/cam5007/index.html)

The 4,508 types comprise **4,386 finite groups**, including 598 with trivial pure spin kernel, and **122 continuous collinear groups**. These counts describe the present catalog. The atlas assigns local IDs after grouping equivalent operation sets under independent changes of spin and spatial frame.

### Recover the paired operations

1. Look up an SSG label in [the assignment table](spin_point_assignments.csv). The returned `spin_point_id` identifies a row of [representatives](spin_point_groups.csv).
2. Join `real_setting` and `spin_setting` to `setting` in [the matrix table](spin_point_matrices.csv). The 3 × 3 matrices are flattened in row-major order. R uses the representative lattice basis. U uses an independent Cartesian spin frame.
3. Read the JSON field `spin_fibers[r]` for the spin indices paired with spatial operation r. These indices are **zero-based**, with identity first. For `spin_setting = axis`, indices 0 and 1 denote U₊ and U₋. Each stands for every matrix diag(Q, ±1) with Q ∈ O(2).

The [spin-side symbols](spin_point_projections.csv) supply display names. Two groups can share both projected symbols and still have different fibers. For instance, the inversion fiber of SPG 478 is `[0]`, while that of SPG 479 is `[1]`.

Of 130,065 labels, 130,060 have a verified assignment. Five legacy labels lack generator maps in the pinned index and have blank IDs — `2.1.6.5`, `2.1.6.6`, `2.1.8.5`, `2.1.8.6` and `2.1.8.6.P`.

### Check an inclusion

For finite groups, the builder searches injective homomorphisms preserving trace and determinant on every element of each factor. It checks the pure spin kernel and compatible spin images over generators of the spatial group, then verifies the image of the paired operation set. An edge is direct when the catalog contains no intermediate type. Additional types outside this catalog could refine that relation.

[Each edge](spin_point_group_edges.csv) stores one embedding. The space-separated `real_image` and `spin_image` map child operation indices into the parent. For a finite subgroup of a continuous parent, the builder checks for a common invariant axis. The spin image records axis signs, so multiple operations may map to the same sign. The index is infinite, and the labels describe continuous sets that lose infinitely many operations. Between two collinear groups the common continuous kernel cancels in the index.

## Spin space groups

The catalog groups labels by the spatial group G₀ and records the spin-invariant spatial subgroup L₀. Identifying a corresponding magnetic space group generally also requires fixing spin orientation relative to the lattice.

The subgroup search covers the [1,421 collinear labels](spin_space_group_collinear_catalog.csv) ending in `.L` and preserves the pure translation lattice. After factoring out the shared continuous pure spin subgroup, each operation combines an affine spatial operation with an axis sign. The calculation checks closure, identity, translation lattice and index. It combines 9,836 embeddings into 8,436 relations. Other spin configurations have catalog entries only.

For BNS `37.184` and `37.186`, spglib 2.6.0 returns duplicate operation sets. The collinear builder reconstructs `35.37.2.1.L` and `42.37.2.1.L` from verified embeddings. The [recovery table](spin_space_group_recovered_embeddings.csv) records 41 embeddings with source settings and one-based operation indices. The magnetic layer retains its original unresolved records.

## Sources and attribution

- The rotation, space group and magnetic operation data use [spglib 2.6.0](https://spglib.readthedocs.io/en/v2.6.0/api/python-api.html). [License](../licenses/spglib-LICENSE.txt)
- The [vendored PyXtal tables](../vendor/pyxtal/) are `t_subgroup.json` and `k_subgroup.json` from [commit 653fcfd](https://github.com/qzhu2017/PyXtal/tree/653fcfd049c2e4c06004cee70885b2d9e6b13faf/pyxtal/database). [License](../licenses/PyXtal-LICENSE.txt)
- [FindSpinGroup 0.16.5](https://pypi.org/project/findspingroup/0.16.5/) supplies the magnetic mappings, spin generators and catalog `ssg_label_acc_kpoint_wave_index_20260604.json`. [License](../licenses/FindSpinGroup-LICENSE.txt)
- For spin space group theory, see [Chen et al., Phys. Rev. X 14, 031038 (2024)](https://doi.org/10.1103/PhysRevX.14.031038) and [Xiao et al., Phys. Rev. X 14, 031037 (2024)](https://doi.org/10.1103/PhysRevX.14.031037).
- For nomenclature and reference tables, see the [IUCr symmetry report](https://www.iucr.org/who-we-are/commissions/commission-on-crystallographic-nomenclature/published-reports/symsym), [International Tables Symmetry Database](https://symmdb.iucr.org/) and [Litvin's Magnetic Group Tables](https://www.iucr.org/what-we-do/publications/books/Magnetic-Group-Tables).
- The interface layout review drew on [Unslop by Damir Sokolovsky](https://heydamir.design/unslop) (CC BY 4.0).
