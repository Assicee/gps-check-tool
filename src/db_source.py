"""Database data sources.

- Road network: MySQL table `path` (columns: id, route_network_id, points / sample_points, deleted flag).
- Vehicle tracks: TDengine stable `vehicle_position` (ts, longitude NCHAR, latitude NCHAR, ... TAGS vin),
  queried via the REST interface (TAOS-RS), no local TDengine client required.

All functions return coordinates in the project-internal convention: (lat, lon) tuples.
"""
import base64
import json
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

# Point fields allowed in the `path` table (whitelist to keep the column name injection-safe).
PATH_FIELDS = {'points', 'sample_points', 'control_points', 'extend_points', 'extend_points_reverse'}

_IDENT_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')


def load_config(path: str) -> dict:
    with open(path, 'r', encoding='utf-8-sig') as f:
        return json.load(f)


def parse_points_field(text) -> List[Tuple[float, float]]:
    """Parse a point-set field from MySQL into [(lat, lon), ...].

    Tolerates several common encodings:
    - JSON list of [lon, lat, ...] arrays
    - JSON list of objects with lon/longitude/x, lat/latitude/y keys
    - JSON object wrapping the list under a "points" key
    - Plain string "lon,lat;lon,lat;..." or "lon,lat lon,lat ..."
    """
    if text is None:
        return []
    if isinstance(text, (bytes, bytearray)):
        text = text.decode('utf-8', errors='replace')
    if isinstance(text, str):
        text = text.strip().lstrip('\ufeff')

    data = text
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except (ValueError, TypeError):
            # fall back to "lon,lat;lon,lat" style strings
            parts = re.split(r'[;\n]+', data)
            out = []
            for part in parts:
                nums = re.split(r'[\s,]+', part.strip())
                if len(nums) >= 2:
                    try:
                        lon, lat = float(nums[0]), float(nums[1])
                    except ValueError:
                        continue
                    out.append((lat, lon))
            return out

    def one(item):
        if isinstance(item, (list, tuple)):
            if len(item) >= 2:
                try:
                    return float(item[1]), float(item[0])  # [lon, lat, ...] -> (lat, lon)
                except (TypeError, ValueError):
                    return None
            return None
        if isinstance(item, dict):
            lon = next((item[k] for k in ('lon', 'longitude', 'x') if k in item), None)
            lat = next((item[k] for k in ('lat', 'latitude', 'y') if k in item), None)
            try:
                return float(lat), float(lon)
            except (TypeError, ValueError):
                return None
        return None

    if isinstance(data, dict):
        for key in ('points', 'track', 'coords', 'coordinates'):
            if key in data:
                data = data[key]
                break
        else:
            return []

    pts = []
    if isinstance(data, list):
        for item in data:
            p = one(item)
            if p is not None:
                pts.append(p)
    return pts


def fetch_paths_from_mysql(cfg: dict, route_network_id=None, points_field: str = 'points',
                          limit: Optional[int] = None) -> List[dict]:
    """Fetch road-network paths from the MySQL `path` table.

    Returns list of dicts: {'pathid': id, 'name': path_name, 'points': [(lat, lon), ...]}.
    """
    try:
        import pymysql
    except ImportError:
        raise SystemExit('pymysql not installed. Run: .venv\\Scripts\\python.exe -m pip install pymysql')

    if points_field not in PATH_FIELDS:
        raise ValueError(f'points_field must be one of {sorted(PATH_FIELDS)}')

    conn = pymysql.connect(
        host=cfg.get('host', '127.0.0.1'),
        port=int(cfg.get('port', 3306)),
        user=cfg.get('user'),
        password=config_secret(cfg.get('password')),
        database=cfg.get('database'),
        charset=cfg.get('charset', 'utf8mb4'),
        connect_timeout=int(cfg.get('connect_timeout', 10)),
        autocommit=True,
    )
    try:
        sql = f"SELECT id, path_name, `{points_field}` AS pts FROM path WHERE deleted = 0"
        params = []
        if route_network_id is not None:
            sql += " AND route_network_id = %s"
            params.append(int(route_network_id))
        sql += " ORDER BY id"
        if limit:
            sql += f" LIMIT {int(limit)}"

        paths = []
        skipped = 0
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(sql, params or None)
            for row in cur:
                pts = parse_points_field(row.get('pts'))
                if len(pts) < 2:
                    skipped += 1
                    continue
                paths.append({'pathid': row['id'], 'name': row.get('path_name'), 'points': pts})
        if skipped:
            print(f'[mysql] skipped {skipped} rows with empty/unparsable point field')
        print(f'[mysql] fetched {len(paths)} paths from table `path` (field={points_field})')
        return paths
    finally:
        conn.close()


def config_secret(value):
    """Placeholder values from the example config mean 'not configured yet'."""
    if value in (None, 'CHANGE_ME', ''):
        raise SystemExit('Database credentials are placeholders. Copy config.example.json to config.json '
                         'and fill in real host/user/password values.')
    return value


def _td_rest_url(cfg: dict) -> str:
    host = cfg.get('host', '127.0.0.1')
    port = int(cfg.get('port', 6041))
    db = cfg.get('database')
    url = f"http://{host}:{port}/rest/sql"
    if db:
        url += f"/{db}"
    return url


def _exec_td_query(cfg: dict, sql: str) -> Tuple[List[str], List[list]]:
    import requests

    url = _td_rest_url(cfg)
    resp = requests.post(
        url,
        data=sql.encode('utf-8'),
        auth=(cfg.get('user', 'root'), config_secret(cfg.get('password'))),
        headers={'Content-Type': 'text/plain; charset=utf-8'},
        timeout=int(cfg.get('timeout', 30)),
    )
    resp.raise_for_status()
    payload = resp.json()

    # TDengine 3.x: {"code":0, "column_meta":[[name,type,len],...], "data":[...]}
    # TDengine 2.x: {"status":"passed"/"ok", "head":[names...], "data":[...]}
    code = payload.get('code', payload.get('status'))
    if code not in (0, 'passed', 'ok', 'finished'):
        raise RuntimeError(f'TDengine query failed: {payload.get("code") or payload.get("status")} '
                           f'{payload.get("message") or payload.get("error")}')

    head = payload.get('head')
    if not head:
        head = [c[0] for c in payload.get('column_meta', [])]
    return head, payload.get('data') or []


def fetch_track_from_tdengine(cfg: dict, vins: Optional[List[str]] = None,
                              start: Optional[str] = None, end: Optional[str] = None,
                              limit_per_query: Optional[int] = None) -> Dict[str, List[dict]]:
    """Fetch vehicle positions from the TDengine stable.

    Returns {vin: [{'ts': str, 'lat': float, 'lon': float, 'speed': float|None, 'heading': float|None}, ...]}
    sorted by timestamp. longitude/latitude are NCHAR strings in the schema, so they are
    converted to float here; unparsable rows are skipped.
    """
    stable = cfg.get('stable', 'vehicle_position')
    if not _IDENT_RE.match(stable):
        raise ValueError(f'invalid stable name: {stable!r}')

    def esc(v: str) -> str:
        return str(v).replace("'", "''")

    def _to_utc(ts: str) -> str:
        """Timestamps without a timezone marker (e.g. '2026-10-29 13:30:00') are read as
        *local* time and converted to UTC ISO with a Z suffix, so config files can be
        written in Beijing time. Strings already carrying Z / +hh:mm / -hh:mm pass through."""
        s = str(ts).strip().replace('/', '-')
        if s.endswith('Z') or re.search(r'[+-]\d{2}:?\d{2}$', s):
            return s
        for fmt in ('%Y-%m-%dT%H:%M:%S.%f', '%Y-%m-%dT%H:%M:%S', '%Y-%m-%d %H:%M:%S.%f',
                    '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d'):
            try:
                dt = datetime.strptime(s, fmt)
            except ValueError:
                continue
            dt = dt.astimezone().astimezone(timezone.utc)  # attach local tz, then convert
            return dt.strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'
        return s

    where = []
    if vins:
        where.append("vin IN (%s)" % ",".join("'%s'" % esc(v) for v in vins))
    if start:
        where.append(f"ts >= '{esc(_to_utc(start))}'")
    if end:
        where.append(f"ts <= '{esc(_to_utc(end))}'")

    sql = ("SELECT ts, longitude, latitude, vin, speed, heading FROM %s" % stable)
    if where:
        sql += " WHERE " + " AND ".join(where)
    if limit_per_query:
        sql += f" LIMIT {int(limit_per_query)}"
    print(f'[td] SQL: {sql}')

    head, rows = _exec_td_query(cfg, sql)
    idx = {name.lower(): i for i, name in enumerate(head)}
    required = ('ts', 'longitude', 'latitude', 'vin')
    missing = [c for c in required if c not in idx]
    if missing:
        raise RuntimeError(f'TDengine result missing columns: {missing}. Got: {head}')

    tracks: Dict[str, List[dict]] = {}
    skipped = 0
    for row in rows:
        vin = row[idx['vin']]
        try:
            lon = float(row[idx['longitude']])
            lat = float(row[idx['latitude']])
        except (TypeError, ValueError):
            skipped += 1
            continue
        speed = row[idx['speed']] if 'speed' in idx else None
        heading = row[idx['heading']] if 'heading' in idx else None
        tracks.setdefault(str(vin), []).append({
            'ts': str(row[idx['ts']]),
            'lat': lat,
            'lon': lon,
            'speed': speed,
            'heading': heading,
        })
    for vin in tracks:
        tracks[vin].sort(key=lambda p: p['ts'])
    if skipped:
        print(f'[td] skipped {skipped} rows with unparsable coordinates')
    print(f'[td] fetched {sum(len(v) for v in tracks.values())} positions for '
          f'{len(tracks)} vehicle(s): {", ".join(list(tracks)[:10])}{" ..." if len(tracks) > 10 else ""}')
    return tracks


def save_cache(path: str, network_paths: List[dict], tracks: Dict[str, List[dict]]):
    payload = {
        'network_paths': [
            {'pathid': p['pathid'], 'name': p.get('name'),
             'points': [[lat, lon] for (lat, lon) in p['points']]}
            for p in network_paths
        ],
        'tracks': tracks,
    }
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False)
    print(f'[cache] saved to {path}')


def load_cache(path: str):
    with open(path, 'r', encoding='utf-8-sig') as f:
        payload = json.load(f)
    network_paths = [
        {'pathid': p['pathid'], 'name': p.get('name'),
         'points': [(lat, lon) for (lat, lon) in p['points']]}
        for p in payload.get('network_paths', [])
    ]
    tracks = payload.get('tracks', {})
    print(f'[cache] loaded {len(network_paths)} network paths and {len(tracks)} track(s) from {path}')
    return network_paths, tracks
