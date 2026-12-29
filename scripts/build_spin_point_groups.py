"""Derive spin point groups and their inclusion diagram from FindSpinGroup 0.16.5."""

import argparse
import csv
import json
import sqlite3
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import product
from importlib.resources import files
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
I = tuple(np.eye(3, dtype=int).flat)
MIRROR = tuple(np.diag([1, 1, -1]).flat)


def read(name):
    with (ROOT / 'tables' / (name + '.csv')).open(encoding='utf-8-sig', newline='') as source:
        return list(csv.reader(source))[1:]


def write(name, fields, records):
    with (ROOT / 'tables' / (name + '.csv')).open('w', encoding='utf-8-sig', newline='') as target:
        writer = csv.writer(target)
        writer.writerow(fields)
        writer.writerows(records)


def integer_rotation(rotation):
    matrix = np.asarray(rotation)
    rounded = np.rint(matrix).astype(int)
    if not np.allclose(matrix, rounded, atol=1e-6, rtol=0):
        raise ValueError(f'Non-integral spatial rotation {matrix}')
    return tuple(map(int, rounded.flat))


def spin_matrix(matrix):
    return tuple(round(float(x), 6) for x in np.asarray(matrix).flat)


def database(path, name):
    return sqlite3.connect((path / 'databases' / (name + '.db')).resolve().as_uri() + '?mode=ro', uri=True)


@lru_cache(None)
def setting_key(setting):
    matrix, shift = json.loads(setting)
    return tuple(round(x, 6) for row in [*matrix, shift] for x in row)


def source_groups(root, catalog, spin, real):
    lookup = json.loads((root / 'data' / 'coplanar_222_lookup_v0924.json').read_text(encoding='utf-8'))
    special = {(v['lg'][1], v['lg'][0], v['ttk'][2], v['map_num']):
               (v['final_index'], integer_rotation(v['spin_only_matrix'])) for v in lookup['by_map_num'].values()}
    flags = defaultdict(set)
    for label in catalog:
        g, l, k, n, *suffix = label.split('.')
        flags[int(g), int(l), int(k), int(n)].add(suffix[0] if suffix else '')
    yield from ((f'{g}.{g}.1.1{suffix}', g, real[g], (), 0, (), axis)
                for g in sorted(real) for suffix, axis in [('', None), ('.P', MIRROR), ('.L', 'axis')])
    for use_222 in (False, True):
        base = root.parent / 'identify-py-222' if use_222 else root
        subgroups = {}
        with database(base, 'ssg_reduce') as db:
            for g, l, k, it, setting, gens in db.execute(
                    'SELECT G0_id,L0_id,ik,it,transformation_matrix,gen_matrix FROM ssg_reduce'):
                basis = np.array(json.loads(setting)[0])
                inverse = np.linalg.inv(basis)
                kernel = frozenset(integer_rotation(basis @ np.array(r).reshape(3, 3) @ inverse) for r in real[l])
                generators = tuple(integer_rotation(r) for r, _ in json.loads(gens))
                assert kernel <= real[g] and set(generators) <= real[g] and len(real[g]) == it * len(kernel), (g,l,k)
                subgroups[g, l, k, it, setting_key(setting)] = kernel, generators
        with database(base, 'ssg_map') as db:
            for g, l, k, it, setting, maps, n, num, old in db.execute(
                    'SELECT G0_id,L0_id,ik,it,transformation_matrix,all_maps,isonum,num,old_num FROM ssg_map'):
                kernel, generators = subgroups[g, l, k, it, setting_key(setting)]
                elements, choices = spin[n]
                generator_ids = tuple(x - 1 for x in choices[json.loads(maps)[0][0] - 1])
                assert len(generator_ids) == len(generators) and len(elements) == k * it
                if use_222:
                    label, mirror = special[g,l,k,num]
                    yield label, g, kernel, generators, n, generator_ids, mirror
                    continue
                for suffix in sorted(flags[g,l,k,int(old)]):
                    label = f'{g}.{l}.{k}.{old}' + ('.' + suffix if suffix else '')
                    if n == 14 and suffix:
                        continue
                    if suffix == 'L':
                        assert n == 1
                        mirror = 'axis'
                    elif suffix == 'P2':
                        assert n == 2
                        mirror = tuple(np.diag([-1, 1, 1]).flat)
                    elif suffix in ('P1', 'P'):
                        mirror = MIRROR
                    else:
                        assert not suffix
                        mirror = None
                    yield label, g, kernel, generators, n, generator_ids, mirror


class MatrixGroup:
    """Finite 3D matrix group, indexed with identity first."""

    def __init__(self, matrices):
        self.matrices = np.array(matrices, dtype=float).reshape(-1, 3, 3)
        size = self.size = len(matrices)
        self.elements = range(size)
        assert np.allclose(self.matrices[0], np.eye(3))
        self.positions = {spin_matrix(m): i for i, m in enumerate(self.matrices)}
        assert len(self.positions) == size
        # Use rounded keys only for lookup. Verify every product against the
        # original matrix before using the integer Cayley table.
        grid = lambda m: tuple(np.rint(m * 10000).astype(int).flat)
        ids = {grid(m): i for i, m in enumerate(self.matrices)}
        products = self.matrices[:, None] @ self.matrices[None, :]
        table = [[ids[grid(m)] for m in row] for row in products]
        assert np.allclose(products, self.matrices[table], atol=2e-6, rtol=0)
        self.table = tuple(map(tuple, table))
        self.character = tuple(zip(np.round(np.trace(self.matrices, axis1=1, axis2=2), 5),
                                   np.rint(np.linalg.det(self.matrices)).astype(int)))
        self.profile = Counter(self.character)
        self.generators = self.generate(range(size))
        self.words = []
        seen = {0}
        queue = [0]
        for a in queue:
            for j, g in enumerate(self.generators):
                b = table[a][g]
                self.words.append((a, j, b))
                if b not in seen:
                    seen.add(b)
                    queue.append(b)
        assert len(seen) == size

    def generate(self, subset):
        known, chosen = {0}, []
        while len(known) < len(subset):
            def extend(g):
                queue = list(known)
                result = set(queue)
                for a in queue:
                    for b in (*chosen, g):
                        z = self.table[a][b]
                        if z not in result:
                            result.add(z)
                            queue.append(z)
                return result
            g, known = max(((g, extend(g)) for g in subset if g not in known), key=lambda pair:len(pair[1]))
            chosen.append(g)
        assert set(subset) == known
        return tuple(chosen)


@lru_cache(None)
def embeddings(small, large):
    """All injective homomorphisms induced by changes of orthonormal frame.

    A finite group's real orthogonal representations are equivalent exactly
    when their characters agree on all elements. No common spin/real frame
    is imposed. The trace test is applied to every product, not just generators.
    """
    if large.size % small.size or not small.profile <= large.profile:
        return ()
    choices = [[j for j in large.elements if small.character[g] == large.character[j]]
               for g in small.generators]
    results = []
    for images in product(*choices):
        mapping = [-1] * small.size
        mapping[0] = 0
        for a, j, b in small.words:
            c = large.table[mapping[a]][images[j]]
            if mapping[b] == -1:
                if small.character[b] != large.character[c]:
                    break
                mapping[b] = c
            elif mapping[b] != c:
                break
        else:
            assert len(set(mapping)) == small.size
            results.append(tuple(mapping))
    return tuple(results)


def fibers_for(spatial, spin, kernel, gen_real, gen_spin, index):
    # Goursat decomposition: every spin element acts over one coset of the
    # spatial kernel. Dropping translations retains ALL cosets over R = I.
    operations = [None] * spin.size
    operations[0] = kernel
    queue = [0]
    for i in queue:
        for a, b in zip(gen_real, gen_spin, strict=True):
            target = spin.table[i][b]
            image = frozenset(spatial.table[r][a] for r in operations[i])
            if operations[target] is None:
                operations[target] = image
                queue.append(target)
            else:
                assert operations[target] == image, 'Inconsistent paired operation'
    assert len(queue) == spin.size
    fibers = [set() for _ in spatial.elements]
    for i, coset in enumerate(operations):
        for r in coset:
            fibers[r].add(i)
    assert all(len(fiber) == index for fiber in fibers)
    return tuple(tuple(sorted(fiber)) for fiber in fibers)


def read_catalog(package):
    catalog = {row[0] for row in read('spin_space_group_catalog')}
    root = package / 'core' / 'identify_index'
    with database(root, 'space_groups') as db:
        real = {g: frozenset(integer_rotation(r) for r, _ in json.loads(ops))
                for g, ops in db.execute('SELECT id, all_matrices FROM space_groups')}
    with database(root, 'point_groups') as db:
        spin = {n: (json.loads(ops), json.loads(generators))
                for n, ops, generators in db.execute('SELECT id, all_matrices, generator_numbers FROM point_groups')}
    spin[0] = ([np.eye(3).tolist()], [[]])
    pg = {int(n): symbol for n, _, symbol in read('space_groups')}
    spaces, settings = {}, {}
    for g, rotations in real.items():
        key = (I, *sorted(rotations - {I}))
        if key not in spaces:
            spaces[key] = MatrixGroup(key)
        settings[g] = spaces[key]
    unique, mapped = {}, {}

    @lru_cache(None)
    def spin_group(num, mirror):
        matrices = np.asarray(spin[num][0])
        if mirror and mirror != 'axis':
            reflection = np.asarray(mirror).reshape(3, 3)
            assert np.allclose(matrices @ reflection, reflection @ matrices)
            matrices = np.concatenate((matrices, matrices @ reflection))
        return MatrixGroup(matrices)

    for label, g, kernel, generators, num, choices, mirror in source_groups(root, catalog, spin, real):
        assert label in catalog and label not in mapped
        spatial = settings[g]
        rotation_ids = tuple(spatial.positions[r] for r in generators)
        kernel_ids = frozenset(spatial.positions[r] for r in kernel)
        b = spin_group(num, mirror)
        key = spatial, kernel_ids, rotation_ids, b, choices
        if key not in unique:
            divisor, remainder = divmod(b.size * len(kernel_ids), spatial.size)
            assert remainder == 0 and divisor > 0
            spin_gens = choices
            if mirror and mirror != 'axis':
                rotation_ids += (0,)
                spin_gens += (b.size // 2,)
            fibers = fibers_for(spatial, b, kernel_ids, rotation_ids, spin_gens, divisor)
            unique[key] = spatial, b, fibers
        mapped[label] = (*unique[key], mirror == 'axis', pg[g])
    print('Grouped settings',len(unique),len(set(mapped.values())),flush=True)
    assert catalog - mapped.keys() == {'2.1.6.5', '2.1.6.6', '2.1.8.5', '2.1.8.6', '2.1.8.6.P'}
    return mapped


class SpinPoint:
    """Fibers of P <= O(3) x O(3), or of its axial-sign quotient for collinear order."""

    def __init__(self, raw, symbol, example):
        self.real, self.spin, self.fibers, self.axial, self.pg = raw
        self.symbol, self.example = symbol, example
        self.kernel = self.fibers[0]
        self.size = len(self.kernel) * self.real.size
        self.rank = (self.axial, self.size)
        self.images = tuple(self.fibers[r][0] for r in self.real.generators)
        self.spatial_kernel = tuple(r for r in self.real.elements if 0 in self.fibers[r])
        self.quotient = quotient_map(self.spin, self.kernel)
        self.spatial_map = tuple(self.quotient[fiber[0]] for fiber in self.fibers)
        self.labels = []


@lru_cache(None)
def quotient_map(group, kernel):
    return tuple(min(group.table[s][k] for k in kernel) for s in group.elements)


@lru_cache(None)
def axis_characters(spin):
    """All choices of an invariant spin axis, including possible sign reversals."""
    result = []
    for signs in product((1, -1), repeat=len(spin.generators)):
        constraints = [spin.matrices[g] - sign * np.eye(3) for g, sign in zip(spin.generators, signs)]
        if constraints and np.linalg.matrix_rank(np.vstack(constraints), tol=1e-5) == 3:
            continue
        # The axis character on all products, in the order used by the map DB.
        code = [0] * spin.size
        for a, j, b in spin.words:
            code[b] = code[a] ^ int(signs[j] < 0)
        result.append(tuple(code))
    return tuple(result)


@lru_cache(None)
def spin_signatures(small, kernel, images, large, quotient, axial):
    # Each permitted spin change of basis must take the entire identity fiber
    # into the target kernel. It then suffices to compare one lift per generator.
    maps = axis_characters(small) if axial else embeddings(small, large)
    return {tuple(quotient[op[g]] for g in images): op
            for op in maps if max(op) < large.size and all(quotient[op[k]] == 0 for k in kernel)}


def embedding(child, parent):
    if child.axial and not parent.axial:
        return None
    if len(child.spatial_kernel) > len(parent.spatial_kernel):
        return None
    spatial_maps = embeddings(child.real, parent.real)
    if not spatial_maps:
        return None
    into_axis = parent.axial and not child.axial
    if not into_axis and (parent.spin.size % child.spin.size or len(parent.kernel) % len(child.kernel)):
        return None
    choices = spin_signatures(child.spin, child.kernel, child.images, parent.spin, parent.quotient, into_axis)
    if not choices:
        return None
    for mapping in spatial_maps:
        signature = tuple(parent.spatial_map[mapping[g]] for g in child.real.generators)
        if signature in choices:
            return mapping, choices[signature]
    return None


def classify(mapped):
    buckets = defaultdict(list)
    classes, resolved = [], {}
    # The spin-side catalog supplies display names only, never group equivalence or inclusion.
    symbols = dict(read('spin_point_projections'))
    for label in sorted(mapped):
        raw = mapped[label]
        if raw not in resolved:
            candidate = SpinPoint(raw, symbols[label], label)
            signature = tuple(sorted(Counter((candidate.real.character[r], candidate.spin.character[u])
                                             for r, fiber in enumerate(candidate.fibers) for u in fiber).items()))
            bucket = buckets[candidate.pg, candidate.axial, signature]
            match = next((p for p in bucket if embedding(candidate, p) is not None), None)
            if match is None:
                match = candidate
                bucket.append(candidate)
                classes.append(candidate)
            resolved[raw] = match
        group = resolved[raw]
        assert group.symbol == symbols[label], (label, group.example, group.symbol, symbols[label])
        group.labels.append(label)
    pg_order = {name: n for n, (name, _) in enumerate(read('point_groups'))}
    classes.sort(key=lambda p: (pg_order[p.pg], p.rank, p.symbol, p.example))
    for i, group in enumerate(classes, 1):
        group.id = str(i)
    print('Classes:', len(classes), Counter((p.axial, len(p.kernel) == 1) for p in classes),flush=True)
    return classes


def inclusion_diagram(classes):
    """Transitive reduction of proper inclusions up to independent frame changes."""
    ordered = sorted(classes, key=lambda p: p.rank)
    for i, parent in enumerate(ordered):
        parent.descendants = set()
        for j in reversed(range(i)):
            child = ordered[j]
            if child in parent.descendants or child.rank == parent.rank:
                continue
            infinite = parent.axial and not child.axial
            if not infinite and parent.size % child.size:
                continue
            witness = embedding(child, parent)
            if witness is None:
                continue
            parent.descendants.add(child)
            parent.descendants.update(child.descendants)
            index = '∞' if infinite else str(parent.size // child.size)
            yield parent, child, index, witness
        if i % 250 == 0:
            print('Processed', i, 'of', len(ordered), flush=True)


def op_names(group):
    result = []
    for i in group.elements:
        _, det = group.character[i]
        proper = group.matrices[i] * det
        power = proper
        for n in range(1, 193):
            if np.allclose(power, np.eye(3), atol=1e-4, rtol=0):
                break
            power = power @ proper
        else:
            raise ValueError('Unexpected rotation order')
        if det == -1 and n <= 2:
            result.append('i' if n == 1 else 'σ')
        elif n == 1:
            result.append('E')
        else:
            result.append(('i' if det < 0 else '') + 'C' + str(n).translate(str.maketrans('0123456789', '₀₁₂₃₄₅₆₇₈₉')))
    return result


def paired_operations(group):
    return {(r, u) for r, fiber in enumerate(group.fibers) for u in fiber}


def verify_representative(group):
    """Reconstruct every pair from independent generators in the two factors."""
    generators = list(zip(group.real.generators, group.images, strict=True))
    generators.extend((0, u) for u in group.spin.generate(group.kernel))
    seen = {(0, 0)}
    queue = list(seen)
    for r, u in queue:
        for a, b in generators:
            pair = group.real.table[r][a], group.spin.table[u][b]
            if pair not in seen:
                queue.append(pair)
                seen.add(pair)
    assert seen == paired_operations(group)
    assert group.size == len(seen)


def verify_edge(parent, child, index, witness, names):
    real_map, spin_map = witness
    image = {(real_map[r], spin_map[s]) for r, s in paired_operations(child)}
    operations = paired_operations(parent)
    assert image <= operations
    real_names = names[parent.real]
    spin_names = ('U₊', 'U₋') if parent.axial else names[parent.spin]
    if index == '∞':
        assert parent.axial and not child.axial
        # Even over an occupied sign and spatial rotation, only finitely
        # many elements of the continuous O(2) fiber belong to the child.
        delta = Counter((spin_names[s], real_names[r]) for r, s in operations)
    else:
        assert image < operations and len(image) * int(index) == len(operations)
        delta = Counter((spin_names[s], real_names[r]) for r, s in operations - image)
        assert sum(delta.values()) == parent.size - child.size
    return ', '.join((str(n) if n > 1 else '') + u + '∥' + r for (u, r), n in sorted(delta.items()))


def group_matrices(group):
    return [[round(float(v), 8) for v in matrix.flat] for matrix in group.matrices]


def export(classes, edges, mapped):
    matrices, ids, metadata, labels, relations = [], {}, [], {}, []
    names = {m: op_names(m) for g in classes for m in (g.real, g.spin) if m.size}
    def setting(group, role):
        key = role, group
        if key not in ids:
            ids[key] = str(len(ids) + 1)
            matrices.append([ids[key], role, json.dumps(group_matrices(group), separators=(',', ':')),
                             ' '.join(names[group])])
        return ids[key]

    for p in classes:
        verify_representative(p)
        labels.update(dict.fromkeys(p.labels, p.id))
        real_id = setting(p.real, 'R')
        spin_id = 'axis' if p.axial else setting(p.spin, 'U')
        metadata.append((p.id, p.symbol, p.pg, len(p.labels), '∞' if p.axial else p.size,
                         '∞' if p.axial else len(p.kernel), len(p.spatial_kernel), p.example,
                         real_id, spin_id, json.dumps(p.fibers, separators=(',', ':'))))
    assert len(labels) == len(mapped)
    assert len(classes) == len(set((p.id for p in classes)))
    for parent, child, index, witness in edges:
        removed = verify_edge(parent, child, index, witness, names)
        real_map, spin_map = witness
        relations.append((parent.id, child.id, index, removed,
                          ' '.join(map(str, real_map)), ' '.join(map(str, spin_map))))
    # Independent checks against the 598 nontrivial types and 122 axial
    # point groups. A collinear SSG must agree with its BNS spatial/sign image.
    assert sum(not p.axial and len(p.kernel) == 1 for p in classes) == 598
    assert sum(p.axial for p in classes) == 122
    bns = {b: m for _, b, _, _, m, *_ in read('magnetic_space_groups')}
    by_mpg = defaultdict(set)
    for label, number, *_ in read('spin_space_group_collinear_catalog'):
        if number:
            by_mpg[bns[number]].add(labels[label])
    assert len(by_mpg) == 122 and all(len(v) == 1 for v in by_mpg.values())
    assert len(set.union(*by_mpg.values())) == 122
    assert labels['10.2.1.1.L'] != labels['10.3.1.1.L']
    assert len(set((e[0], e[1]) for e in relations)) == len(relations)
    write('spin_point_groups', ['id','spin_symbol','spatial_point_group','ssg_count','order','spin_kernel_order',
                                'spatial_kernel_order','representative','real_setting','spin_setting','spin_fibers'], metadata)
    write('spin_point_matrices', ['setting','role','matrices','operation_types'], matrices)
    write('spin_point_group_edges', ['parent','child','index','removed_pairs','real_image','spin_image'], relations)
    write('spin_point_assignments', ['FSG_label','spin_point_id'],
          ((label, labels.get(label, '')) for label, *_ in read('spin_space_group_catalog')))
    print('Pairing examples:',labels['10.2.1.1.L'],labels['10.3.1.1.L'])
    print('Index counts:', Counter(edge[2] for edge in relations))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--package', type=Path, help='Path of the pinned findspingroup package')
    args = parser.parse_args()
    mapped = read_catalog(args.package or Path(str(files('findspingroup.data').parent)))
    classes = classify(mapped)
    edges = list(inclusion_diagram(classes))
    print('Covers:',len(edges))
    export(classes, edges, mapped)
