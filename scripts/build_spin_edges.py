"""Build verified, translation-preserving edges between collinear FindSpinGroup entries."""

import argparse
import csv
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import spglib
from findspingroup import get_spin_space_group_from_operations

from build_tables import DENOMINATOR, IDENTITY, maximal_subgroups, write_table


def read_table(tables, name):
    with (tables / f'{name}.csv').open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))


def identify_operations(rotations, shifts, signs):
    identity = np.eye(3, dtype=int)
    # Quotient by the common spin-only group O(2): the remaining spin action is
    # its sign on the magnetic axis. Represent negative sign by spin inversion.
    spins = np.where(signs[:, None, None], -identity, identity)
    operations = list(zip(spins, rotations, shifts, strict=True))
    return get_spin_space_group_from_operations(
        operations, spin_configuration='collinear',
        spin_only_direction=[0, 0, 1], spin_frame='oriented',
    )


def identify_collinear(unit):
    db = spglib.get_magnetic_symmetry_from_database(unit)
    try:
        group = identify_operations(db['rotations'], db['translations'], db['time_reversals'])
        return unit, group.index, str(group.G0_num), str(group.L0_num), None
    except (ValueError, RuntimeError, IndexError, KeyError) as error:
        return unit, '', '', '', f'{type(error).__name__}: {error}'


def verify_parent(task):
    unit, embeddings = task
    data = spglib.get_magnetic_symmetry_from_database(unit)
    rotations = np.asarray(data['rotations'])
    signs = np.asarray(data['time_reversals'], dtype=int)
    scaled = data['translations'] * DENOMINATOR
    rounded = np.rint(scaled).astype(int)
    assert np.allclose(scaled, rounded)
    shifts = rounded % DENOMINATOR
    rotation_keys = rotations.reshape(-1, 9)
    translations = set(np.flatnonzero(np.all(rotation_keys == IDENTITY, axis=1) & (signs == 0)))
    keys = {(tuple(rotation), tuple(shift), sign): i
            for i, (rotation, shift, sign) in enumerate(zip(rotation_keys, shifts, signs, strict=True))}
    assert len(keys) == len(rotations)
    identity = keys[IDENTITY, (0, 0, 0), 0]
    inverse_lattice = np.einsum('nia,nib->ab', rotations, rotations)
    lattice = np.linalg.cholesky(inverse_lattice)

    recovered = []
    for row in embeddings:
        indices = [int(n) - 1 for n in row['spglib_default_setting_operation_indices_1_based'].split()]
        index = int(row['index'])
        assert len(indices) == len(set(indices))
        assert all(0 <= i < len(rotations) for i in indices)
        assert identity in indices and translations.issubset(indices)
        assert 1 < index and len(rotations) == index * len(indices)

        selected_rotations, selected_shifts, selected_signs = rotations[indices], shifts[indices], signs[indices]
        products = (selected_rotations[:, None] @ selected_rotations[None, :]).reshape(len(indices), len(indices), 9)
        offsets = (np.einsum('acd,bd->abc', selected_rotations, selected_shifts) +
                   selected_shifts[:, None]) % DENOMINATOR
        products_signs = selected_signs[:, None] ^ selected_signs
        subset = {(tuple(r), tuple(t), s) for r, t, s in
                  zip(selected_rotations.reshape(-1, 9), selected_shifts, selected_signs, strict=True)}
        assert all((tuple(r), tuple(t), s) in subset for r, t, s in
                   zip(products.reshape(-1, 9), offsets.reshape(-1, 3), products_signs.flat, strict=True))
        if 'child_BNS' in row:
            identified = spglib.get_magnetic_spacegroup_type_from_symmetry(
                selected_rotations, selected_shifts / DENOMINATOR, selected_signs != 0, lattice=lattice,
            )
            assert identified is not None and identified.bns_number == row['child_BNS'], row
        else:
            group = identify_operations(selected_rotations, selected_shifts / DENOMINATOR, selected_signs)
            recovered.append((row['parent_BNS'], group.index, index, tuple(indices)))
    return len(embeddings), recovered


def recovered_subgroups(unit, indices):
    """Enumerate maximal subgroups of a recovered source embedding."""
    data = spglib.get_magnetic_symmetry_from_database(unit)
    indices = np.array(indices)
    rotations = data['rotations'][indices]
    signs = data['time_reversals'][indices]
    shifts = np.rint(data['translations'][indices] * DENOMINATOR).astype(int) % DENOMINATOR
    rot_keys = rotations.reshape(-1, 9)
    translations = shifts[np.all(rot_keys == IDENTITY, axis=1) & (signs == 0)]

    def key(rotation, shift, sign):
        return tuple(rotation.flat), min(map(tuple, (shift - translations) % DENOMINATOR)), int(sign)

    cosets = defaultdict(list)
    for i, (r, t, s) in enumerate(zip(rotations, shifts, signs, strict=True)):
        cosets[key(r, t, s)].append(i)
    identity = (IDENTITY, (0, 0, 0), 0)
    reps = [cosets[member][0] for member in (identity, *sorted(cosets.keys() - {identity}))]
    number = {key(rotations[i], shifts[i], signs[i]): n for n, i in enumerate(reps)}
    table = [[number[key(rotations[i] @ rotations[j], rotations[i] @ shifts[j] + shifts[i], signs[i] ^ signs[j])]
              for j in reps] for i in reps]
    coset_indices = [cosets[key(rotations[i], shifts[i], signs[i])] for i in reps]
    for subgroup in maximal_subgroups(table):
        subset = sorted(i for n in subgroup for i in coset_indices[n])
        group = identify_operations(rotations[subset], shifts[subset] / DENOMINATOR, signs[subset])
        index, remainder = divmod(len(table), len(subgroup))
        assert not remainder and index > 1
        yield group.index, index, tuple(indices[subset])


def operation_numbers(indices):
    return ' '.join(str(i + 1) for i in indices)


def build(tables, jobs):
    mag = {row['BNS']: row for row in read_table(tables, 'magnetic_space_groups') if row['type'] != '2'}
    coll = {row['FSG_label']: row for row in read_table(tables, 'spin_space_group_catalog')
            if row['FSG_label'].endswith('.L')}
    by_unit = {int(row['UNI']): bns for bns, row in mag.items()}
    assert len(by_unit) == len(mag) == len(coll) == 1421
    mappings, used, failures = {}, set(), []
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for done, (unit, label, g0, l0, error) in enumerate(pool.map(identify_collinear, by_unit, chunksize=4), 1):
            bns = by_unit[unit]
            if not error and label in coll and label not in used and (
                coll[label]['G0_ITA'], coll[label]['L0_ITA']
            ) == (g0, l0) and g0 == mag[bns]['family_space_group_ITA']:
                mappings[bns] = label
                used.add(label)
            else:
                failures.append((bns, label, error or f'Unexpected label, duplicate or component mismatch: G0={g0}, L0={l0}'))
            if done % 100 == 0 or done == len(by_unit):
                print(f'Identified {done}/{len(by_unit)} conventional settings ({len(failures)} unmatched)', flush=True)
        if failures:
            for failure in failures:
                print(*failure, sep=' | ', flush=True)
        # spglib 2.6.0 returns the #36 operation sets for these two #37 BNS
        # settings (including their alternate Hall settings). Keep the verified
        # #36 matches and exclude the duplicated source settings.
        assert {row[0] for row in failures} == {'37.184', '37.186'} or not failures, failures

        embeddings = defaultdict(list)
        edges = defaultdict(int)
        for row in read_table(tables, 'magnetic_space_group_embeddings'):
            parent, child = row['parent_BNS'], row['child_BNS']
            if parent in mappings and child in mappings:
                embeddings[int(mag[parent]['UNI'])].append(row)
                edges[mappings[parent], mappings[child], int(row['index'])] += 1
        expected = {(mappings[row['parent_BNS']], mappings[row['child_BNS']], int(row['index']))
                    for row in read_table(tables, 'magnetic_space_group_edges')
                    if row['parent_BNS'] in mappings and row['child_BNS'] in mappings}
        assert edges.keys() == expected
        for row in read_table(tables, 'magnetic_space_group_unresolved'):
            if row['parent_BNS'] in mappings:
                embeddings[int(mag[row['parent_BNS']]['UNI'])].append(row)
        checked = 0
        recovered = []
        for done, (count, extras) in enumerate(pool.map(verify_parent, embeddings.items(), chunksize=4), 1):
            checked += count
            recovered.extend(extras)
            if done % 100 == 0 or done == len(embeddings):
                print(f'Checked {done}/{len(embeddings)} parent settings ({checked} embeddings)', flush=True)

    assert checked == sum(edges.values()) + len(recovered)
    representatives = {}
    evidence = []
    for source, child, index, child_indices in recovered:
        assert child in coll
        parent = mappings[source]
        edges[parent, child, index] += 1
        evidence.append((parent, child, index, source, '', operation_numbers(child_indices)))
        if child not in used:
            representatives.setdefault(child, (source, child_indices))
    assert representatives.keys() == coll.keys() - used
    for parent, (source, parent_indices) in representatives.items():
        for child, index, child_indices in recovered_subgroups(int(mag[source]['UNI']), parent_indices):
            assert child in coll
            edges[parent, child, index] += 1
            evidence.append((parent, child, index, source, operation_numbers(parent_indices), operation_numbers(child_indices)))

    assert mappings['2.6'] == '2.1.1.1.L' and mappings['2.4'] == '2.2.1.1.L'
    assert ('2.1.1.1.L', '1.1.1.1.L', 2) in edges and ('2.2.1.1.L', '1.1.1.1.L', 2) in edges
    by_label = {label: bns for bns, label in mappings.items()}
    source_rows = [(label, bns, mag[bns]['UNI'], bns, '') for label, bns in by_label.items()]
    source_rows.extend((label, '', '', bns, operation_numbers(indices))
                       for label, (bns, indices) in representatives.items())
    write_table(tables, 'spin_space_group_collinear_catalog',
                ('FSG_label', 'BNS', 'UNI', 'source_BNS', 'source_operation_indices_1_based'), sorted(source_rows))
    write_table(tables, 'spin_space_group_edges',
                ('parent', 'child', 'index', 'embedding_count', 'parent_BNS', 'child_BNS'),
                sorted((parent, child, index, count, by_label.get(parent, ''), by_label.get(child, ''))
                       for (parent, child, index), count in edges.items()))
    write_table(tables, 'spin_space_group_recovered_embeddings',
                ('parent', 'child', 'index', 'source_BNS', 'parent_operation_indices_1_based',
                 'child_operation_indices_1_based'), sorted(evidence))
    print(f'Collinear catalog: {len(source_rows)} labels, {len(edges)} edges, {sum(edges.values())} embeddings '
          f'({len(evidence)} using recovered operation sets)', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tables', type=Path, default=Path(__file__).resolve().parents[1] / 'tables')
    parser.add_argument('--jobs', type=int, default=6)
    args = parser.parse_args()
    build(args.tables, args.jobs)
