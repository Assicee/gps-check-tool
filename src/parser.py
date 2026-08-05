import json
from typing import List, Tuple

def parse_paths(file_path: str) -> List:
    """Parse input path file.

    Supports JSON array of objects with `points` in [[lon,lat],...] format.
    If objects also contain `pathid` / `path_id`, this is preserved on the returned item.
    """
    with open(file_path, 'r', encoding='utf-8-sig') as f:
        data = json.load(f)

    paths = []
    for item in data:
        if isinstance(item, dict):
            pts = item.get('points')
            if pts is None:
                continue
            path = []
            for lon, lat in pts:
                path.append((float(lat), float(lon)))
            if not path:
                continue
            pathid = None
            for key, value in item.items():
                key_lower = key.lower()
                if key_lower in ('pathid', 'path_id', 'id'):
                    pathid = value
                    break
            if pathid is not None:
                paths.append({'pathid': pathid, 'points': path})
            else:
                paths.append(path)
        elif isinstance(item, list):
            path = []
            for lon, lat in item:
                path.append((float(lat), float(lon)))
            if path:
                paths.append(path)
    return paths


def parse_points(file_path: str):
    """Parse point file. Expect JSON array of objects with `longitude` and `latitude` keys.
    Returns list of dicts with at least `lat` and `lon`.
    """
    import json
    with open(file_path, 'r', encoding='utf-8-sig') as f:
        data = json.load(f)

    points = []
    for obj in data:
        try:
            lon = float(obj.get('longitude') if 'longitude' in obj else obj.get('lon'))
            lat = float(obj.get('latitude') if 'latitude' in obj else obj.get('lat'))
        except Exception:
            continue
        entry = dict(obj)
        entry['lat'] = lat
        entry['lon'] = lon
        points.append(entry)
    return points
