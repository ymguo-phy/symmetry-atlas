"""Index the spin-side point groups of the pinned FindSpinGroup release."""

import argparse
import csv
import json
import sqlite3
from importlib.resources import files
from pathlib import Path


def spin_point_symbols(package, labels):
    from runpy import run_path

    symbols = run_path(str(package / 'data' / 'PG_SYMBOL.py'))['PG_SCH_TO_ID_INDEX']
    by_number = {}
    for symbol, number in symbols.items():
        by_number.setdefault(number, symbol.split('=')[0])
    by_number.update({3: 'Cs', 10: 'C3i', 38: 'C5i', 43: 'C7i', 78: 'C15i', 81: 'C21i'})
    index = package / 'core' / 'identify_index'
    maps = {}
    with sqlite3.connect((index / 'databases' / 'ssg_map.db').as_uri() + '?mode=ro', uri=True) as db:
        for g0, l0, ik, old_num, group in db.execute(
            'SELECT G0_id, L0_id, ik, old_num, isonum FROM ssg_map'
        ):
            key = g0, l0, ik, int(old_num)
            assert maps.setdefault(key, group) == group
    lookup = json.loads((index / 'data' / 'coplanar_222_lookup_v0924.json').read_text(encoding='utf-8'))
    coplanar_222 = {row['final_index'] for row in lookup['by_map_num'].values()}

    for label in labels:
        g0, l0, ik, number, *suffix = label.split('.')
        key = tuple(map(int, (g0, l0, ik, number)))
        group = maps.get(key, 0 if g0 == l0 and ik == number == '1' else None)
        configuration = suffix[0] if suffix else ''
        if label in coplanar_222:
            yield label, 'D2h'
        elif group is None:
            # A few legacy labels are absent from the identify-index map table.
            yield label, ''
        elif configuration == 'L':
            assert group in (0, 1)
            yield label, 'C∞v' if group == 0 else 'D∞h'
        elif configuration == 'P1':
            assert group == 2
            yield label, 'C2h'
        elif configuration == 'P2':
            assert group == 2
            yield label, 'C2v'
        elif configuration == 'P':
            symbol = by_number[group]
            assert symbol[0] in 'CD' and symbol[1:].isdigit()
            yield label, 'Cs' if group == 0 else symbol + 'h'
        else:
            assert not configuration
            yield label, by_number[group]


def build(tables, package):
    with (tables / 'spin_space_group_catalog.csv').open(encoding='utf-8-sig', newline='') as handle:
        labels = [row['FSG_label'] for row in csv.DictReader(handle)]
    # Rows sharing the same FSG label order are generated from the same pinned release.
    with (tables / 'spin_point_projections.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(('FSG_label', 'spin_point_symbol'))
        writer.writerows(spin_point_symbols(package.resolve(), labels))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--tables', type=Path, default=Path(__file__).resolve().parents[1] / 'tables')
    parser.add_argument('--package', type=Path, help='Path to the extracted findspingroup package')
    args = parser.parse_args()
    build(args.tables, args.package or Path(str(files('findspingroup.data').parent)))
