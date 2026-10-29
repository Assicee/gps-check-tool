"""Offline smoke test for the --db pipeline (no live MySQL/TDengine needed).

Builds a cache file from the sample data files, exercises the MySQL point-field
parser on several encodings, then the caller runs:

    python run.py --from-cache test_cache.json --svg out_dbtest.html --html map_dbtest.html
"""
import sys
sys.path.insert(0, '.')

from src.parser import parse_paths, parse_points
from src.db_source import save_cache, parse_points_field

# 1) point-field parser: every format must yield >=2 (lat, lon) tuples
cases = [
    '[[118.86286,32.16870],[118.86285,32.16871],[118.86284,32.16872]]',
    '[{"lon":118.86,"lat":32.16},{"longitude":118.87,"latitude":32.17}]',
    '{"points":[[118.86,32.16,0],[118.87,32.17,0]]}',
    '118.86,32.16;118.87,32.17;118.88,32.18',
]
for c in cases:
    out = parse_points_field(c)
    assert len(out) >= 2, f'parse failed for: {c!r} -> {out!r}'
    assert all(isinstance(p, tuple) and 2 == len(p) for p in out)
print('parse_points_field: ok')

# 2) build a fake cache from sample files to emulate a DB fetch
paths = parse_paths('src/data/Path.txt')
network = []
for i, item in enumerate(paths):
    if isinstance(item, dict):
        network.append({'pathid': item.get('pathid'), 'name': None, 'points': item['points']})
    else:
        network.append({'pathid': f'p{i}', 'name': None, 'points': item})
print(f'network paths: {len(network)}')
assert network, 'no sample paths found'

pts = parse_points('src/data/point.txt')
track = [{'ts': f'2026-10-29T14:00:{i % 60:02d}+08:00', 'lat': p['lat'], 'lon': p['lon'],
          'speed': float(i), 'heading': None} for i, p in enumerate(pts)]
save_cache('test_cache.json', network, {'TESTVIN000001': track, 'TESTVIN000002': track[::2]})
print('smoke-prep done')
