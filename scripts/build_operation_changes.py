"""Generate operation changes from the same spglib settings as the relation tables."""

import csv
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations
from math import gcd
from pathlib import Path

import numpy as np
import spglib


TABLES = Path(__file__).resolve().parents[1] / 'tables'
IDENTITY = tuple(np.eye(3, dtype=int).flat)
DENOMINATOR = 24
SUBSCRIPT = str.maketrans('2346', '₂₃₄₆')
ORDER_BY_TRACE = {3: 1, -1: 2, 0: 3, 1: 4, 2: 6}


def records(name):
    with (TABLES / (name + '.csv')).open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))


@lru_cache(maxsize=None)
def rotation_info(key):
    matrix = np.asarray(key).reshape(3, 3)
    determinant = round(np.linalg.det(matrix))
    order = ORDER_BY_TRACE[int(np.trace(matrix)) * determinant]
    if determinant == 1:
        return ('E' if order == 1 else 'C' + str(order).translate(SUBSCRIPT)), order
    return {1: ('i', 2), 2: ('σ', 2)}.get(order, ('iC' + str(order).translate(SUBSCRIPT), np.lcm(2, order)))


def describe(counts):
    return ', '.join((str(count) if count > 1 else '') + symbol for symbol, count in sorted(counts.items()))


def difference(parent, child, index):
    assert child <= parent and sum(parent.values()) == index * sum(child.values())
    return parent - child


def point_changes():
    crystal, magnetic = {}, {}
    for hall in range(1, 531):
        group = spglib.get_spacegroup_type(hall)
        if group.pointgroup_international not in crystal:
            rotations = spglib.get_symmetry_from_database(hall)['rotations']
            crystal[group.pointgroup_international] = Counter(rotation_info(key)[0] for key in {tuple(r.flat) for r in rotations})
    for row in records('magnetic_space_groups'):
        group = row['magnetic_point_group_id']
        if group not in magnetic:
            operations = magnetic_ops(int(row['UNI']))
            magnetic[group] = Counter(
                ('Θ' if key == IDENTITY else rotation_info(key)[0] + '′') if sign else rotation_info(key)[0]
                for key, sign in {(key, sign) for key, _, sign in operations}
            )
    for mode, table, groups, parent_key, child_key in (
        ('point', 'point_group_edges', crystal, 'parent', 'child'),
        ('mpoint', 'magnetic_point_group_edges', magnetic, 'parent_id', 'child_id'),
    ):
        for row in records(table):
            parent, child, index = row[parent_key], row[child_key], int(row['index'])
            yield mode, parent, child, index, '', '', describe(difference(groups[parent], groups[child], index))


@lru_cache(maxsize=None)
def magnetic_ops(unit):
    data = spglib.get_magnetic_symmetry_from_database(unit)
    scaled = data['translations'] * DENOMINATOR
    shifts = np.rint(scaled).astype(int)
    assert np.allclose(scaled, shifts)
    return tuple((tuple(matrix.flat), tuple(shift % DENOMINATOR), int(sign))
                 for matrix, shift, sign in zip(data['rotations'], shifts, data['time_reversals'], strict=True))


def minor(a, b):
    return int(a[0] * b[1] - a[1] * b[0])


@lru_cache(maxsize=None)
def fixed_point_test(key, shift):
    """Does an integer lattice translation of this operation have a fixed point?"""
    _, order = rotation_info(key)
    matrix = np.asarray(key).reshape(3, 3)
    norm = sum(np.linalg.matrix_power(matrix, power) for power in range(order))
    # Solve norm @ n = -norm @ (shift / 24) over integer n.
    target = -(norm @ shift)
    if np.any(target % DENOMINATOR):
        return False
    target //= DENOMINATOR
    for first, second in combinations(range(3), 2):
        columns = list(norm[[first, second]].T)
        divisor = gcd(*(minor(a, b) for a, b in combinations(columns, 2)))
        if divisor:
            return all(minor(column, target[[first, second]]) % divisor == 0 for column in columns)
    for row, component in zip(norm, target, strict=True):
        divisor = gcd(*map(int, row))
        if divisor:
            return component % divisor == 0
    return True


@lru_cache(maxsize=None)
def crystal_setting(hall):
    data = spglib.get_symmetry_from_database(hall)
    rotations, shifts = data['rotations'], data['translations']
    keys = [tuple(rotation.flat) for rotation in rotations]
    translations = shifts[[key == IDENTITY for key in keys]]
    cosets = set(map(tuple, np.rint(DENOMINATOR * translations).astype(int) % DENOMINATOR))
    generators = np.vstack((np.eye(3), translations))
    operations = tuple((key, tuple(shift), 0) for key, shift in
                       zip(keys, np.rint(DENOMINATOR * shifts).astype(int) % DENOMINATOR, strict=True))
    return rotations, shifts, generators, cosets, operations


def translations_belong(vectors, cosets):
    scaled = DENOMINATOR * vectors
    integer = np.rint(scaled).astype(int)
    return np.allclose(scaled, integer) and all(tuple(shift % DENOMINATOR) in cosets for shift in integer)


def space_changes():
    halls = defaultdict(list)
    for hall in range(1, 531):
        halls[str(spglib.get_spacegroup_type(hall).number)].append(hall)
    changes = defaultdict(set)
    for row in records('space_group_embeddings'):
        parent, child, kind, index = row['parent'], row['child'], row['kind'], int(row['index'])
        if kind == 'k':
            continue
        basis = np.array([[float(row[f'p{i}{j}']) for j in range(1, 4)] for i in range(1, 4)])
        origin = np.array([float(row[f'origin_{axis}']) for axis in 'xyz'])
        inverse = np.linalg.inv(basis)
        # Check both translation lattices and every transformed child operation.
        # Database entries may use different Hall settings of the same ITA type.
        descriptions = set()
        for parent_hall in halls[parent]:
            _, _, parent_generators, parent_cosets, operations = crystal_setting(parent_hall)
            for child_hall in halls[child]:
                rotations, shifts, child_generators, child_cosets, _ = crystal_setting(child_hall)
                if not translations_belong(child_generators @ basis.T, parent_cosets) or not translations_belong(
                    parent_generators @ inverse.T, child_cosets
                ):
                    continue
                transformed = basis @ rotations @ inverse
                translated = shifts @ basis.T + origin - transformed @ origin
                rounded = np.rint(transformed).astype(int)
                scaled_shifts = np.rint(DENOMINATOR * translated).astype(int)
                if not np.allclose(transformed, rounded) or not np.allclose(DENOMINATOR * translated, scaled_shifts):
                    continue
                child_operations = {(tuple(rotation.flat), tuple(shift % DENOMINATOR), 0)
                                    for rotation, shift in zip(rounded, scaled_shifts, strict=True)}
                if not child_operations <= set(operations):
                    continue
                child_rotations = {key for key, _, _ in child_operations}
                full = frozenset(range(len(operations)))
                kept = frozenset(n for n, (key, _, _) in enumerate(operations) if key in child_rotations)
                descriptions.add(affine_loss(operations, full, kept, index))
        assert descriptions, row
        changes[parent, child, index].update(descriptions)
    for row in records('space_group_edges'):
        parent, child, kind, index = row['parent'], row['child'], row['kind'], int(row['index'])
        if kind == 't':
            yield 'space', parent, child, index, kind, '', ' / '.join(sorted(changes[parent, child, index]))
        else:
            yield 'space', parent, child, index, kind, 'T', 'Tᴳ ∖ Tᴴ'


def affine_loss(operations, parent_indices, child_indices, index, spin=False):
    assert child_indices < parent_indices and len(parent_indices) == len(child_indices) * index
    child_keys = {(operations[n][0], operations[n][2]) for n in child_indices}
    lost = defaultdict(list)
    for operation in sorted(parent_indices - child_indices):
        key, shift, sign = operations[operation]
        assert (key, sign) not in child_keys, 'The embedding must preserve the pure translation lattice.'
        lost[key, sign].append(shift)
    assert len(lost) == (index - 1) * len(child_keys)
    counts = Counter()
    for (key, sign), shifts in lost.items():
        symbol, _ = rotation_info(key)
        if key == IDENTITY:
            assert sign
            translated = (0, 0, 0) not in shifts
            symbol = ('{E|τ}' if translated else '') + ('U₋' if spin else 'Θ')
        else:
            if (symbol.startswith('C') or symbol == 'σ') and not any(fixed_point_test(key, shift) for shift in shifts):
                symbol = symbol[0] + '̃' + symbol[1:]
            if sign:
                symbol += '·U₋' if spin else '′'
        counts[symbol] += 1
    return describe(counts)


def operation_indices(text):
    return frozenset(int(number) - 1 for number in text.split())


def affine_changes():
    units = {row['BNS']: int(row['UNI']) for row in records('magnetic_space_groups')}
    magnetic = defaultdict(set)
    spin = defaultdict(set)
    spin_edges = records('spin_space_group_edges')
    spin_keys = {(row['parent_BNS'], row['child_BNS'], int(row['index'])): (row['parent'], row['child'], int(row['index']))
                 for row in spin_edges if row['parent_BNS'] and row['child_BNS']}
    for row in records('magnetic_space_group_embeddings'):
        parent, child, index = row['parent_BNS'], row['child_BNS'], int(row['index'])
        operations = magnetic_ops(units[parent])
        full = frozenset(range(len(operations)))
        kept = operation_indices(row['spglib_default_setting_operation_indices_1_based'])
        edge = parent, child, index
        magnetic[edge].add(affine_loss(operations, full, kept, index))
        if edge in spin_keys:
            spin[spin_keys[edge]].add(affine_loss(operations, full, kept, index, spin=True))
    for row in records('spin_space_group_recovered_embeddings'):
        parent, child, index = row['parent'], row['child'], int(row['index'])
        operations = magnetic_ops(units[row['source_BNS']])
        full = operation_indices(row['parent_operation_indices_1_based']) or frozenset(range(len(operations)))
        kept = operation_indices(row['child_operation_indices_1_based'])
        spin[parent, child, index].add(affine_loss(operations, full, kept, index, spin=True))
    assert len(magnetic) == len(records('magnetic_space_group_edges'))
    assert spin.keys() == {(row['parent'], row['child'], int(row['index'])) for row in spin_edges}
    for mode, changes in [('mag', magnetic), ('spin', spin)]:
        for (parent, child, index), descriptions in sorted(changes.items()):
            yield mode, parent, child, index, '', '', ' / '.join(sorted(descriptions))


if __name__ == '__main__':
    assert spglib.__version__ == '2.6.0', 'Operation indices require spglib 2.6.0.'
    changes = [*point_changes(), *space_changes(), *affine_changes()]
    with (TABLES / 'operation_changes.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(('mode', 'parent', 'child', 'index', 'kind', 'scope', 'operations'))
        writer.writerows(changes)
    print(f'Operation changes for {len(changes):,} relation records')
