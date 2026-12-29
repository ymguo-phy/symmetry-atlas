import argparse
import csv
import json
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from importlib.resources import files
from pathlib import Path

import numpy as np
import spglib
from findspingroup.data.MSGMPG_DB import BNS_TO_OG_NUM, MSG_INT_TO_BNS, OG_NUM_TO_MPG


DENOMINATOR = 24
IDENTITY = tuple(np.eye(3, dtype=int).flat)


def write_table(out, name, headers, rows):
    with (out / (name + '.csv')).open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        writer.writerows(rows)


def generated(table, generators):
    included = {0}
    pending = [0]
    for left in pending:
        for right in generators:
            product = table[left][right]
            if product not in included:
                pending.append(product)
                included.add(product)
    return frozenset(included)


def maximal_subgroups(table):
    known = {frozenset({0}): ()}
    queue = list(known)
    for subgroup in queue:
        for element in range(len(table)):
            if element not in subgroup:
                generators = (*known[subgroup], element)
                larger = generated(table, generators)
                if larger not in known:
                    known[larger] = generators
                    queue.append(larger)
    maxima = []
    proper = (item for item in known if len(item) < len(table))
    for subgroup in sorted(proper, key=lambda item: -len(item)):
        if not any(subgroup <= larger for larger in maxima):
            maxima.append(subgroup)
    return maxima


def index_two_subgroups(table):
    generators = []
    masks = [None] * len(table)
    masks[0] = 0
    pending = [0]
    relations = set()
    while len(pending) < len(table):
        generator = masks.index(None)
        generators.append(generator)
        for left in pending:
            for bit, right in enumerate(generators):
                product = table[left][right]
                mask = masks[left] ^ (1 << bit)
                if masks[product] is None:
                    masks[product] = mask
                    pending.append(product)
                else:
                    relations.add(mask ^ masks[product])
    for character in range(1, 1 << len(generators)):
        if all((character & relation).bit_count() % 2 == 0 for relation in relations):
            kernel = frozenset(index for index, mask in enumerate(masks) if (character & mask).bit_count() % 2 == 0)
            assert len(kernel) * 2 == len(table)
            yield kernel


@lru_cache(maxsize=None)
def maximal_rotations(rotation_keys):
    index_by_rotation = {rotation: index for index, rotation in enumerate(rotation_keys)}
    rotations = np.array(rotation_keys).reshape(-1, 3, 3)
    products = (rotations[:, None] @ rotations[None, :]).reshape(len(rotations), len(rotations), 9)
    table = [[index_by_rotation[tuple(product)] for product in row] for row in products]
    return [frozenset(rotation_keys[index] for index in subset) for subset in maximal_subgroups(table)]


def rotation_keyset(rotations):
    matrices = set(map(tuple, np.asarray(rotations).reshape(-1, 9)))
    return (IDENTITY, *sorted(matrices - {IDENTITY}))


def crystal_tables(pyxtal, out):
    types = {}
    point_representatives = {}
    for hall in range(1, 531):
        info = spglib.get_spacegroup_type(hall)
        types.setdefault(info.number, info)
        if info.pointgroup_international not in point_representatives:
            point_representatives[info.pointgroup_international] = rotation_keyset(spglib.get_symmetry_from_database(hall)['rotations'])
    point_edges = set()
    for parent, rotations in point_representatives.items():
        for child in maximal_rotations(rotations):
            symbol = spglib.get_pointgroup(np.array(sorted(child)).reshape(-1, 3, 3))[0].strip()
            point_edges.add((parent, symbol, len(rotations) // len(child)))
    assert len(types) == 230 and len(point_representatives) == 32 and len(point_edges) == 80
    write_table(out, 'point_groups', ('point_group', 'order'), ((key, len(value)) for key, value in point_representatives.items()))
    write_table(out, 'point_group_edges', ('parent', 'child', 'index'), sorted(point_edges))
    write_table(out, 'space_groups', ('ITA', 'symbol', 'point_group'), ((key, info.international_short, info.pointgroup_international) for key, info in types.items()))
    edges = []
    for kind in ('t', 'k'):
        data = json.loads((pyxtal / f'{kind}_subgroup.json').read_text())
        assert len(data) == 230
        for parent, entry in data.items():
            for child, index, transform in zip(entry['subgroup'], entry['index'], entry['transformation'], strict=True):
                matrix = transform['data']
                assert len(matrix) == 3 and all(len(row) == 4 for row in matrix)
                edges.append((int(parent), child, kind, index, *(value for row in matrix for value in row)))
    assert len(edges) == len(set(edges))
    headers = ('parent', 'child', 'kind', 'index', 'p11', 'p12', 'p13', 'origin_x', 'p21', 'p22', 'p23', 'origin_y', 'p31', 'p32', 'p33', 'origin_z')
    write_table(out, 'space_group_embeddings', headers, sorted(edges))
    edge_keys = {edge[:4] for edge in edges}
    write_table(out, 'space_group_edges', ('parent', 'child', 'kind', 'index'), sorted(edge_keys))
    return len(edges), len(edge_keys)


def magnetic_catalog(unit):
    bns, symbol = MSG_INT_TO_BNS[unit]
    info = spglib.get_magnetic_spacegroup_type(unit)
    assert bns == info.bns_number
    mpg = OG_NUM_TO_MPG[BNS_TO_OG_NUM[bns]]
    return bns, symbol, info.type, mpg['pointgroup_no'], mpg['pointgroup_label']


def magnetic_subgroups(unit):
    data = spglib.get_magnetic_symmetry_from_database(unit)
    rotations = np.asarray(data['rotations'])
    floats = np.asarray(data['translations']) * DENOMINATOR
    shifts = np.rint(floats).astype(int) % DENOMINATOR
    assert np.allclose(floats, np.rint(floats))
    time = np.asarray(data['time_reversals'], dtype=int)
    translation_mask = np.all(rotations.reshape(-1, 9) == IDENTITY, axis=1) & (time == 0)
    translations = shifts[translation_mask]
    def canonical(vector):
        return min(map(tuple, (vector - translations) % DENOMINATOR))

    blocks = defaultdict(list)
    for index, (rotation, shift, sign) in enumerate(zip(rotations, shifts, time, strict=True)):
        blocks[tuple(rotation.flat), canonical(shift), int(sign)].append(index)
    identity = (IDENTITY, (0, 0, 0), 0)
    representatives = (identity, *sorted(blocks.keys() - {identity}))
    assert len(data['rotations']) == len(representatives) * len(translations)
    rotation_keys = rotation_keyset(rotations)
    rotation_subgroups = maximal_rotations(rotation_keys)
    subsets = {frozenset(index for index, item in enumerate(representatives) if item[0] in subgroup) for subgroup in rotation_subgroups}
    kernel_size = len(representatives) // len(rotation_keys)
    assert kernel_size in (1, 2)
    if kernel_size == 2:
        indexes = {item: index for index, item in enumerate(representatives)}
        rep_rotations = np.array([item[0] for item in representatives]).reshape(-1, 3, 3)
        rep_shifts = np.array([item[1] for item in representatives])
        rep_signs = np.array([item[2] for item in representatives])
        rot_products = (rep_rotations[:, None] @ rep_rotations[None, :]).reshape(len(representatives), len(representatives), 9)
        shift_products = np.einsum('acd,bd->abc', rep_rotations, rep_shifts) + rep_shifts[:, None]
        canonical_products = {}
        for shift in set(map(tuple, (shift_products % DENOMINATOR).reshape(-1, 3))):
            canonical_products[shift] = canonical(shift)
        table = [[indexes[tuple(rotation), canonical_products[tuple(shift % DENOMINATOR)], int(rep_signs[left] ^ rep_signs[right])] for right, (rotation, shift) in enumerate(zip(rot_row, shift_row, strict=True))] for left, (rot_row, shift_row) in enumerate(zip(rot_products, shift_products, strict=True))]
        subsets.update(index_two_subgroups(table))
    rows, embeddings, unresolved = set(), [], []
    parent = MSG_INT_TO_BNS[unit][0]
    union_rotations = np.array(rotation_keys).reshape(-1, 3, 3)
    metric = np.einsum('nia,nib->ab', union_rotations, union_rotations)
    lattice = np.linalg.cholesky(metric)
    for subset in subsets:
        indices = sorted(index for key in subset for index in blocks[representatives[key]])
        child = spglib.get_magnetic_spacegroup_type_from_symmetry(rotations[indices], shifts[indices] / DENOMINATOR, time[indices] != 0, lattice=lattice)
        index = len(representatives) // len(subset)
        op_indices = ' '.join(str(operation + 1) for operation in indices)
        if child is None:
            unresolved.append((parent, index, op_indices))
            continue
        edge = (parent, child.bns_number, index)
        rows.add(edge)
        embeddings.append((*edge, op_indices))
    projected = spglib.get_pointgroup(union_rotations)[0].strip()
    family_ops = np.unique(np.column_stack((rotations.reshape(-1, 9), shifts)), axis=0)
    family = spglib.get_spacegroup_type_from_symmetry(family_ops[:, :9].reshape(-1, 3, 3), family_ops[:, 9:] / DENOMINATOR, lattice=lattice)
    assert family is not None and family.pointgroup_international == projected
    mpg = (*magnetic_catalog(unit), family.number)
    return unit, mpg, projected, sorted(rows), sorted(embeddings), sorted(unresolved)


def magnetic_tables(out, jobs):
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        results = list(pool.map(magnetic_subgroups, range(1, 1652), chunksize=8))
    mpgs = {}
    for _, mpg, point, _, _, _ in results:
        mpgs.setdefault(mpg[3], (mpg[4], point))
    assert len(mpgs) == 122
    assert all(mpgs[mpg[3]][1] == point for _, mpg, point, _, _, _ in results)
    edges = [edge for _, _, _, edges, _, _ in results for edge in edges]
    assert ('194.264', '194.263', 2) in edges
    assert ('194.263', '63.457', 3) in edges
    write_table(out, 'magnetic_space_group_edges', ('parent_BNS', 'child_BNS', 'index'), edges)
    write_table(out, 'magnetic_space_group_embeddings', ('parent_BNS', 'child_BNS', 'index', 'spglib_default_setting_operation_indices_1_based'), (item for _, _, _, _, rows, _ in results for item in rows))
    unidentified = [item for _, _, _, _, _, rows in results for item in rows]
    write_table(out, 'magnetic_space_group_unresolved', ('parent_BNS', 'index', 'spglib_default_setting_operation_indices_1_based'), unidentified)
    write_table(out, 'magnetic_space_groups', ('UNI', 'BNS', 'symbol', 'type', 'magnetic_point_group_id', 'magnetic_point_group', 'family_space_group_ITA'), ((unit, *mpg) for unit, mpg, _, _, _, _ in results))
    write_table(out, 'magnetic_point_groups', ('id', 'symbol', 'ordinary_point_group'), ((key, *value) for key, value in sorted(mpgs.items(), key=lambda item: int(item[0].split('.')[-1]))))
    mp_reps = {}
    for unit, mpg, _, _, _, _ in results:
        if mpg[3] in mp_reps:
            continue
        data = spglib.get_magnetic_symmetry_from_database(unit)
        ops = set((tuple(rot.flat), int(time)) for rot, time in zip(data['rotations'], data['time_reversals'], strict=True))
        mp_reps[mpg[3]] = ((IDENTITY, 0), *sorted(ops - {(IDENTITY, 0)}))
    mpg_signatures = {}

    def signature(ops):
        rotations = {op[0] for op in ops}
        unprimed = {op[0] for op in ops if op[1] == 0}
        parent = spglib.get_pointgroup(np.array(sorted(rotations)).reshape(-1, 3, 3))[0].strip()
        kernel = spglib.get_pointgroup(np.array(sorted(unprimed)).reshape(-1, 3, 3))[0].strip()
        return parent, kernel, len(ops)

    for key, ops in mp_reps.items():
        marker = signature(ops)
        assert marker not in mpg_signatures, (marker, key, mpg_signatures.get(marker))
        mpg_signatures[marker] = key
    mpg_edges = set()
    for key, ops in mp_reps.items():
        rotations = rotation_keyset([rotation for rotation, _ in ops])
        for subset in maximal_rotations(rotations):
            child = [item for item in ops if item[0] in subset]
            mpg_edges.add((key, mpg_signatures[signature(child)], len(ops) // len(child)))
        if (IDENTITY, 1) in ops:
            index = {item: i for i, item in enumerate(ops)}
            matrices = [np.array(rotation).reshape(3, 3) for rotation, _ in ops]
            table = [[index[tuple((left @ right).flat), ops[left_i][1] ^ ops[right_i][1]] for right_i, right in enumerate(matrices)] for left_i, left in enumerate(matrices)]
            for subset in index_two_subgroups(table):
                child = [ops[i] for i in subset]
                mpg_edges.add((key, mpg_signatures[signature(child)], 2))
    write_table(out, 'magnetic_point_group_edges', ('parent_id', 'child_id', 'index'), sorted(mpg_edges))
    return len(edges), len(unidentified), len(mpg_edges)


def spin_table(out):
    file = files('findspingroup.data').joinpath('ssg_label_acc_kpoint_wave_index_20260604.json')
    data = json.loads(file.read_text(encoding='utf-8'))
    labels = data['ssg_label_records']
    rows = []
    for label, record in labels.items():
        parts = label.split('.')
        parent, kernel = map(int, parts[:2])
        acc = record[0].split(':', 1)[1]
        rows.append((label, parent, kernel, acc, data['wave_spin_config_by_id'][record[3]]['wave_type']))
    assert len(rows) == 130065 and '194.164.1.1.L' in labels
    write_table(out, 'spin_space_group_catalog', ('FSG_label', 'G0_ITA', 'L0_ITA', 'ACC', 'reference_wave_type'), sorted(rows, key=lambda row: [int(part) if part.isdigit() else part for part in row[0].split('.')[:4]] + ['.'.join(row[0].split('.')[4:])]))
    return len(rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--pyxtal-database', type=Path, required=True)
    parser.add_argument('--out', type=Path, default=Path(__file__).resolve().parents[1] / 'tables')
    parser.add_argument('--jobs', type=int, default=6)
    options = parser.parse_args()
    options.out.mkdir(parents=True, exist_ok=True)
    print('Space embeddings and type edges:', crystal_tables(options.pyxtal_database, options.out), flush=True)
    print('Spin labels:', spin_table(options.out), flush=True)
    print('Magnetic space edges, unidentified embeddings, and point edges:', magnetic_tables(options.out, options.jobs), flush=True)
