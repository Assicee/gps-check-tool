"""Entry point for the GPS road network tool."""
import argparse
import os
from src.parser import parse_paths
from src.graph_builder import build_graph, split_graph_by_pathid
from src.visualize import plot_matplotlib, make_folium_map, plot_with_points, make_folium_map_with_points

# Default path embedded here — 可根据需要修改
DEFAULT_FILE = r"D:\workSpace\gps-check-tool\src\data\Path.txt"
# Default points file path
DEFAULT_POINTS = r"D:\workSpace\gps-check-tool\src\data\point.txt"

def main():
    p = argparse.ArgumentParser(description='Build and display road network from path file')
    p.add_argument('file', nargs='?', default=DEFAULT_FILE, help='Input path file (JSON). If omitted, uses embedded default path')
    p.add_argument('--precision', type=int, default=6, help='Coordinate rounding precision')
    p.add_argument('--html', help='Write interactive folium map to HTML file')
    p.add_argument('--svg', help='Write standalone SVG-only HTML (network + points) to file')
    p.add_argument('--points', default=DEFAULT_POINTS, help='Optional points JSON file to overlay (defaults to embedded path)')
    p.add_argument('--split-by-pathid', action='store_true', help='Split network into subgraphs by pathid values')
    p.add_argument('--save', help='Save matplotlib image to file')
    p.add_argument('--show', action='store_true', help='Display matplotlib window')
    args = p.parse_args()

    if args.html is None and args.svg is None:
        args.svg = 'out_network_only.html'

    if not os.path.exists(args.file):
        print(f'Input file not found: {args.file}')
        return

    paths = parse_paths(args.file)
    G = build_graph(paths, precision=args.precision)

    points = None
    if args.points:
        from src.parser import parse_points
        from src.graph_builder import nearest_distance_to_graph
        points = parse_points(args.points)
        # compute nearest distances
        for p in points:
            res = nearest_distance_to_graph(G, p['lat'], p['lon'])
            # distance in meters
            p['distance'] = res['distance']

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
            out = make_folium_map_with_points(G, points, out_html=args.html)
        else:
            out = make_folium_map(G, out_html=args.html)
        print('Saved folium map to', out)

    if args.svg and not args.split_by_pathid:
        from src.svg_renderer import make_svg_map
        out = make_svg_map(G, points or [], out_html=args.svg)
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
