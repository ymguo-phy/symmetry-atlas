import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def rows(name, *columns):
    with (ROOT / 'tables' / (name + '.csv')).open(encoding='utf-8-sig', newline='') as handle:
        return [[row[field] for field in columns] for row in csv.DictReader(handle)]


def pack(data):
    return json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')


def build():
    changes = {(mode, parent, child, index, kind): [scope, operations]
               for mode, parent, child, index, kind, scope, operations in
               rows('operation_changes', 'mode', 'parent', 'child', 'index', 'kind', 'scope', 'operations')}
    atlas = {
        'point': {
            'nodes': rows('point_groups', 'point_group', 'order'),
            'edges': rows('point_group_edges', 'parent', 'child', 'index'),
        },
        'space': {
            'nodes': rows('space_groups', 'ITA', 'symbol', 'point_group'),
            'edges': rows('space_group_edges', 'parent', 'child', 'index', 'kind'),
        },
        'mpoint': {
            'nodes': rows('magnetic_point_groups', 'id', 'symbol', 'ordinary_point_group'),
            'edges': rows('magnetic_point_group_edges', 'parent_id', 'child_id', 'index'),
        },
        'mag': {
            'nodes': rows('magnetic_space_groups', 'BNS', 'symbol', 'type', 'magnetic_point_group_id', 'family_space_group_ITA'),
            'edges': rows('magnetic_space_group_edges', 'parent_BNS', 'child_BNS', 'index'),
        },
    }
    expected_counts = {'point': 32, 'space': 230, 'mpoint': 122, 'mag': 1651}
    ids = {key: {item[0] for item in value['nodes']} for key, value in atlas.items()}
    for key, count in expected_counts.items():
        assert len(atlas[key]['nodes']) == len(ids[key]) == count
        assert all(edge[0] in ids[key] and edge[1] in ids[key] and int(edge[2]) > 1 for edge in atlas[key]['edges'])
        for edge in atlas[key]['edges']:
            if key != 'space':
                edge.append('')
            edge.append(changes.pop((key, *edge)))
    assert all(row[2] in ids['point'] for key in ('space', 'mpoint') for row in atlas[key]['nodes'])
    assert all(row[3] in ids['mpoint'] and row[4] in ids['space'] for row in atlas['mag']['nodes'])
    spin = rows('spin_space_group_catalog', 'FSG_label', 'G0_ITA', 'L0_ITA', 'ACC', 'reference_wave_type')
    spin_ids = {row[0] for row in spin}
    assert len(spin) == len(spin_ids) == 130065
    spin_edges = rows('spin_space_group_edges', 'parent', 'child', 'index', 'embedding_count')
    assert spin_edges and len(spin_edges) == len({tuple(edge[:3]) for edge in spin_edges})
    local_edges = defaultdict(list)
    cluster_edges = Counter()
    for edge in spin_edges:
        parent, child, index, count = edge
        change = changes.pop(('spin', parent, child, index, ''))
        edge.append(change)
        assert parent in spin_ids and child in spin_ids and parent != child
        assert parent.endswith('.L') and child.endswith('.L') and int(index) > 1 and int(count) > 0
        first, second = parent.split('.', 1)[0], child.split('.', 1)[0]
        if first == second:
            local_edges[first].append([parent, child, index, '', change])
        else:
            cluster_edges[first, second] += 1
    atlas['spin'] = {'edges': spin_edges, 'within': local_edges,
                     'clusters': [[parent, child, count] for (parent, child), count in sorted(cluster_edges.items())]}
    assert not changes
    point_types = rows('spin_point_groups', 'id', 'spin_symbol', 'spatial_point_group', 'ssg_count',
                       'order', 'spin_kernel_order', 'spatial_kernel_order', 'representative',
                       'real_setting', 'spin_setting', 'spin_fibers')
    paired = {row[0]: row for row in point_types}
    assignments = dict(rows('spin_point_assignments', 'FSG_label', 'spin_point_id'))
    assert assignments.keys() == spin_ids and len(paired) == len(point_types)
    assert set(assignments.values()) - {''} == paired.keys()
    settings = {key: [role, json.loads(matrices), names.split()] for key, role, matrices, names in
                rows('spin_point_matrices', 'setting', 'role', 'matrices', 'operation_types')}
    for row in point_types:
        row[3] = int(row[3])
        row[10] = json.loads(row[10])
        assert assignments[row[7]] == row[0] and len(row[10]) == len(settings[row[8]][1])
        spin_size = 2 if row[9] == 'axis' else len(settings[row[9]][1])
        assert all(fiber and all(0 <= u < spin_size for u in fiber) for fiber in row[10])
    inclusions = []
    for parent, child, index, removed in rows('spin_point_group_edges', 'parent', 'child', 'index', 'removed_pairs'):
        assert parent in paired and child in paired and parent != child and removed
        assert index == '∞' or int(index) > 1
        inclusions.append([parent, child, index, '', ['U∥R', removed]])
    assert inclusions and len({tuple(edge[:2]) for edge in inclusions}) == len(inclusions)
    spatial_points = {row[0]: row[2] for row in atlas['space']['nodes']}
    point_families = defaultdict(Counter)
    spin_families = defaultdict(list)
    for label, parent, kernel, acc, wave in spin:
        assert label.startswith(f'{parent}.{kernel}.') and parent in ids['space'] and kernel in ids['space']
        point_id = assignments[label]
        if point_id:
            assert paired[point_id][2] == spatial_points[parent]
            point_families[point_id][parent] += 1
        suffix = label.removeprefix(f'{parent}.{kernel}.')
        spin_families[parent].append([kernel, suffix, acc, wave, point_id])
    assert all(sum(point_families[key].values()) == row[3] for key, row in paired.items())
    atlas['spoint'] = {'nodes': point_types, 'edges': inclusions, 'settings': settings}
    atlas['spinPointFamilies'] = point_families
    atlas['spinFamilies'] = {
        parent: [len(group), Counter(row[0] for row in group), Counter(row[4] for row in group if row[4])]
        for parent, group in spin_families.items()
    }
    template = (ROOT / 'viewer' / 'atlas.template.html').read_text(encoding='utf-8')
    assert all(template.count(marker) == 1 for marker in ('__ATLAS_DATA__', '__ATLAS_SPIN__', '__ATLAS_MAP__'))
    spin_scripts = '\n'.join(
        f'<script id="spin-{parent}" type="application/json">{pack(group)}</script>'
        for parent, group in spin_families.items()
    )
    map_script = (ROOT / 'viewer' / 'atlas-map.js').read_text(encoding='utf-8')
    page = template.replace('__ATLAS_DATA__', pack(atlas)).replace('__ATLAS_SPIN__', spin_scripts)
    page = page.replace('__ATLAS_MAP__', map_script)
    output = ROOT / 'index.html'
    pending = output.with_suffix('.html.tmp')
    encoded = page.encode('utf-8')
    pending.write_bytes(encoded)
    if pending.stat().st_size != len(encoded):
        raise IOError('Incomplete HTML export')
    pending.replace(output)


if __name__ == '__main__':
    build()
