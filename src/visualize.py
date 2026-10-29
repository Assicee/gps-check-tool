import matplotlib.pyplot as plt
import networkx as nx
import folium
from folium import features
from folium.plugins import MarkerCluster
from typing import Optional

def plot_matplotlib(G: nx.Graph, show: bool = True, save: Optional[str]=None):
    pos = {n: (G.nodes[n]['lon'], G.nodes[n]['lat']) for n in G.nodes}
    plt.figure(figsize=(8,8))
    # draw edges
    for u,v in G.edges():
        x = [pos[u][0], pos[v][0]]
        y = [pos[u][1], pos[v][1]]
        plt.plot(x, y, color='gray', linewidth=0.8)
    xs = [pos[n][0] for n in G.nodes]
    ys = [pos[n][1] for n in G.nodes]
    plt.scatter(xs, ys, s=6, c='red')
    plt.xlabel('Longitude')
    plt.ylabel('Latitude')
    plt.axis('equal')
    if save:
        plt.savefig(save, dpi=150)
    if show:
        plt.show()


def plot_with_points(G: nx.Graph, points: list, show: bool = True, save: Optional[str]=None):
    """Plot graph and overlay points. `points` is list of dicts with `lat`,`lon`,`distance` (meters)."""
    pos = {n: (G.nodes[n]['lon'], G.nodes[n]['lat']) for n in G.nodes}
    plt.figure(figsize=(8,8))
    for u,v in G.edges():
        x = [pos[u][0], pos[v][0]]
        y = [pos[u][1], pos[v][1]]
        plt.plot(x, y, color='gray', linewidth=0.8)
    xs = [pos[n][0] for n in G.nodes]
    ys = [pos[n][1] for n in G.nodes]
    plt.scatter(xs, ys, s=6, c='red')

    # plot points
    for p in points:
        plt.scatter(p['lon'], p['lat'], c='green', s=30, marker='x')
        if 'distance' in p:
            plt.text(p['lon'], p['lat'], f"{p['distance']:.1f}m", fontsize=8, color='blue')

    plt.xlabel('Longitude')
    plt.ylabel('Latitude')
    plt.axis('equal')
    if save:
        plt.savefig(save, dpi=150)
    if show:
        plt.show()

def make_folium_map(G: nx.Graph, out_html: str = 'map.html'):
    # center map
    lats = [G.nodes[n]['lat'] for n in G.nodes]
    lons = [G.nodes[n]['lon'] for n in G.nodes]
    if not lats:
        m = folium.Map(location=[0,0], zoom_start=2, max_zoom=100)
    else:
        center = (sum(lats)/len(lats), sum(lons)/len(lons))
        m = folium.Map(location=center, zoom_start=18, max_zoom=100)

    for u,v in G.edges():
        path = [
            (G.nodes[u]['lat'], G.nodes[u]['lon']),
            (G.nodes[v]['lat'], G.nodes[v]['lon'])
        ]
        folium.PolyLine(path, color='blue', weight=2, opacity=0.8).add_to(m)

    m.save(out_html)
    return out_html


def make_folium_map_with_points(G: nx.Graph, points: list, out_html: str = 'map.html', tracks=None):
    """Render network + check points + optional vehicle tracks.

    `tracks`: list of {'name': str, 'coords': [(lat, lon), ...]}.
    """
    lats = [G.nodes[n]['lat'] for n in G.nodes]
    lons = [G.nodes[n]['lon'] for n in G.nodes]
    if not lats:
        for t in (tracks or []):
            lats.extend(lat for lat, lon in t['coords'])
            lons.extend(lon for lat, lon in t['coords'])
    if not lats:
        m = folium.Map(location=[0,0], zoom_start=2)
    else:
        center = (sum(lats)/len(lats), sum(lons)/len(lons))
        m = folium.Map(location=center, zoom_start=18)

    for u,v in G.edges():
        path = [
            (G.nodes[u]['lat'], G.nodes[u]['lon']),
            (G.nodes[v]['lat'], G.nodes[v]['lon'])
        ]
        folium.PolyLine(path, color='blue', weight=2, opacity=0.8).add_to(m)

    # Build GeoJSON FeatureCollection for points to enable highlight and tooltip on hover
    features_list = []
    for p in points:
        props = {k: v for k, v in p.items() if k not in ('lat', 'lon')}
        if 'distance' in props:
            props['distance'] = float(props['distance'])
        feat = {
            'type': 'Feature',
            'geometry': {'type': 'Point', 'coordinates': [p['lon'], p['lat']]},
            'properties': props
        }
        features_list.append(feat)

    geojson = {'type': 'FeatureCollection', 'features': features_list}

    # Tooltip shows whichever fields actually exist on the points (distance, vin, ts, ...)
    present = set()
    for feat in features_list:
        present.update(feat['properties'].keys())
    tooltip_fields = [f for f in ('distance', 'vin', 'ts', 'speed', 'heading') if f in present]
    gj_kwargs = {
        'name': 'GeoJSON Points',
        'highlight_function': lambda f: {'weight':3, 'color':'yellow', 'fillColor':'yellow'},
    }
    if tooltip_fields:
        gj_kwargs['tooltip'] = folium.GeoJsonTooltip(
            fields=tooltip_fields,
            aliases=[f + ': ' for f in tooltip_fields],
            localize=True, labels=True, sticky=True)
    gj = folium.GeoJson(geojson, **gj_kwargs)
    gj.add_to(m)

    # Vehicle track polylines (toggleable layer)
    if tracks:
        track_palette = ['#e41a1c', '#ff7f00', '#a6761d', '#6a3d9a', '#b15928', '#cab2d6']
        tracks_fg = folium.FeatureGroup(name='Vehicle tracks', show=True)
        for ti, t in enumerate(tracks):
            coords = [(lat, lon) for (lat, lon) in t['coords']]
            if len(coords) >= 2:
                pl = folium.PolyLine(coords, color=track_palette[ti % len(track_palette)],
                                     weight=3, opacity=0.85)
                pl.add_to(tracks_fg)
        tracks_fg.add_to(m)

    # Visible circle markers (pixel radius) so points remain clear when zooming
    markers_fg = folium.FeatureGroup(name='Markers', show=True)
    for p in points:
        tip_lines = [f"Distance: {p.get('distance', 0):.2f} m"]
        if p.get('vin'):
            tip_lines.append(f"VIN: {p['vin']}")
        if p.get('ts'):
            tip_lines.append(f"Time: {p['ts']}")
        tooltip_text = ' | '.join(tip_lines)
        # radius in pixels; keep small so it's not thicker than road lines (polyline weight ~2)
        cm = folium.CircleMarker(location=(p['lat'], p['lon']), radius=1, color='green', weight=1, fill=True, fillOpacity=0.9)
        cm.add_child(folium.Tooltip(tooltip_text, sticky=True))
        markers_fg.add_child(cm)
    markers_fg.add_to(m)

    # Connect points layer (hidden by default)
    coords = [(p['lat'], p['lon']) for p in points]
    connect_fg = folium.FeatureGroup(name='Connect points', show=False)
    if coords:
        folium.PolyLine(coords, color='red', weight=2, opacity=0.9).add_to(connect_fg)
    connect_fg.add_to(m)

    # Layer control for toggles
    folium.LayerControl().add_to(m)

    m.save(out_html)
    return out_html
