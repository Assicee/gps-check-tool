"""Entry point for the GPS road network tool.

Two data source modes:
1. File mode (default): paths/points read from local JSON files (original behaviour).
2. Database mode (--db or --from-cache): road network from MySQL `path` table,
   vehicle tracks from TDengine stable via the REST interface (no local client needed).
"""
import argparse
import os
from datetime import datetime, timedelta

from src.parser import parse_paths, parse_points
from src.graph_builder import build_graph, split_graph_by_pathid, nearest_distance_to_graph
from src.visualize import plot_matplotlib, make_folium_map, plot_with_points, make_folium_map_with_points

# Default path embedded here — 可根据需要修改
DEFAULT_FILE = r"D:\workSpace\gps-check-tool\src\data\Path.txt"
# Default points file path
DEFAULT_POINTS = r"D:\workSpace\gps-check-tool\src\data\point.txt"
# DB connection config: copy config.example.json to config.json and fill in credentials
DEFAULT_CONFIG = r"D:\workSpace\gps-check-tool\config.json"


def resolve_time_window(args):
    """Return (start, end) strings for the TDengine query."""
    if args.start or args.end:
        return args.start, args.end
    minutes = args.minutes or 30
    end = datetime.now()
    start = end - timedelta(minutes=minutes)
    fmt = '%Y-%m-%d %H:%M:%S'
    return start.strftime(fmt), end.strftime(fmt)


def attach_distances(G, points):
    """Attach nearest distance (meters) from each point to graph G."""
    for p in points:
        p['distance'] = nearest_distance_to_graph(G, p['lat'], p['lon'])['distance']


def main():
    p = argparse.ArgumentParser(description='Build and display road network from path files or MySQL/TDengine')
    p.add_argument('file', nargs='?', default=DEFAULT_FILE, help='Input path file (JSON). If omitted, uses embedded default path')
    p.add_argument('--precision', type=int, default=6, help='Coordinate rounding precision')
    p.add_argument('--html', help='Write interactive folium map to HTML file')
    p.add_argument('--svg', help='Write standalone SVG-only HTML (network + points) to file')
    p.add_argument('--points', default=None, help='Optional points JSON file to overlay (file mode defaults to embedded path)')
    p.add_argument('--split-by-pathid', action='store_true', help='Split network into subgraphs by pathid values')
    p.add_argument('--save', help='Save matplotlib image to file')
    p.add_argument('--show', action='store_true', help='Display matplotlib window')

    # --- database mode options ---
    p.add_argument('--db', action='store_true',
                   help='Fetch road network from MySQL `path` table and vehicle tracks from TDengine (REST)')
    p.add_argument('--config', default=DEFAULT_CONFIG, help='DB connection config JSON (default: config.json)')
    p.add_argument('--route-network-id', type=int, help='Filter the MySQL path table by route_network_id')
    p.add_argument('--path-field',
                   choices=['points', 'sample_points', 'control_points', 'extend_points', 'extend_points_reverse'],
                   help='Which point column of the MySQL path table to use (default: config value or "points")')
    p.add_argument('--vin', action='append', help='Vehicle VIN filter for TDengine (repeatable; omit for all vehicles)')
    p.add_argument('--start', help='TDengine time window start, e.g. "2026-10-29 13:00:00"')
    p.add_argument('--end', help='TDengine time window end')
    p.add_argument('--minutes', type=int,
                   help='Time window length in minutes ending at now (default 30 when --start/--end are not given)')
    p.add_argument('--cache', help='In --db mode, save the fetched network+tracks to this JSON file for offline reruns')
    p.add_argument('--from-cache', help='Load network+tracks from a previously saved --cache file instead of querying the DB')

    args = p.parse_args()

    if args.html is None and args.svg is None:
        args.svg = 'out_network_only.html'

    network_paths = None
    tracks_map = None       # {vin: [{'ts','lat','lon','speed','heading'}, ...]} (db mode)
    points = None           # check points with 'lat','lon','distance', plus vin/ts in db mode
    tracks_for_render = []  # [{'name','coords':[(lat,lon)...]}] overlay for renderers

    if args.from_cache:
        from src.db_source import load_cache
        network_paths, tracks_map = load_cache(args.from_cache)
    elif args.db:
        from src.db_source import load_config, fetch_paths_from_mysql, fetch_track_from_tdengine, save_cache
        if not os.path.exists(args.config):
            print(f'Config file not found: {args.config}')
            print('Copy config.example.json to config.json and fill in real connection values.')
            return
        cfg = load_config(args.config)
        q = cfg.get('query', {})
        rni = args.route_network_id if args.route_network_id is not None else q.get('route_network_id')
        pfield = args.path_field or q.get('points_field', 'points')
        network_paths = fetch_paths_from_mysql(cfg.get('mysql', {}), route_network_id=rni, points_field=pfield)
        start, end = resolve_time_window(args)
        print(f'[td] time window: {start or "(open)"} .. {end or "(open)"}')
        tracks_map = fetch_track_from_tdengine(cfg.get('tdengine', {}), vins=args.vin, start=start, end=end)
        if args.cache:
            save_cache(args.cache, network_paths, tracks_map)
    else:
        # ---- file mode (original behaviour) ----
        if not os.path.exists(args.file):
            print(f'Input file not found: {args.file}')
            return
        network_paths = parse_paths(args.file)
        points_file = args.points or DEFAULT_POINTS
        if os.path.exists(points_file):
            points = parse_points(points_file)

    if not network_paths:
        print('Warning: road network is empty; nearest distances will be inf.')
    G = build_graph(network_paths, precision=args.precision)

    if tracks_map is not None:
        # db/cache mode: vehicle positions become check points + track overlays
        points = []
        for vin, pos_list in tracks_map.items():
            coords = []
            for pt in pos_list:
                entry = {'lat': pt['lat'], 'lon': pt['lon'], 'vin': vin, 'ts': pt.get('ts', '')}
                if pt.get('speed') is not None:
                    entry['speed'] = pt['speed']
                if pt.get('heading') is not None:
                    entry['heading'] = pt['heading']
                points.append(entry)
                coords.append((pt['lat'], pt['lon']))
            tracks_for_render.append({'name': vin, 'coords': coords})

    if points is not None:
        attach_distances(G, points)

    if args.split_by_pathid:
        groups = split_graph_by_pathid(G)
        print('Detected pathid groups:', ', '.join(str(k) for k in groups.keys()))
        if args.svg:
            from src.svg_renderer import make_svg_map
            base, ext = os.path.splitext(args.svg)
            for pid, subgraph in groups.items():
                safe_id = 'none' if pid is None else str(pid).replace(' ', '_')
                out_name = f"{base}_pathid_{safe_id}{ext}"
                make_svg_map(subgraph, points or [], out_html=out_name)
                print('Saved SVG-only pathid subgraph to', out_name)

    if args.html:
        if points:
            out = make_folium_map_with_points(G, points, out_html=args.html, tracks=tracks_for_render)
        else:
            out = make_folium_map(G, out_html=args.html)
        print('Saved folium map to', out)

    if args.svg and not args.split_by_pathid:
        from src.svg_renderer import make_svg_map
        out = make_svg_map(G, points or [], out_html=args.svg, tracks=tracks_for_render)
        print('Saved SVG-only map to', out)

    if not args.html and not args.svg:
        if points:
            plot_with_points(G, points, show=args.show, save=args.save)
        else:
            plot_matplotlib(G, show=args.show, save=args.save)
    else:
        if args.show:
            if points:
                plot_with_points(G, points, show=True, save=args.save)
            else:
                plot_matplotlib(G, show=True, save=args.save)
        elif args.save:
            if points:
                plot_with_points(G, points, show=False, save=args.save)
            else:
                plot_matplotlib(G, show=False, save=args.save)


if __name__ == '__main__':
    main()
