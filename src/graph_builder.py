import math
from typing import List, Tuple, Dict
import networkx as nx

def haversine(a, b):
    # a,b = (lat,lon)
    R = 6371000.0
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    sa = math.sin(dlat/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
    c = 2*math.atan2(math.sqrt(sa), math.sqrt(1-sa))
    return R*c

def build_graph(paths: List, precision: int = 6):
    G = nx.Graph()
    coord_to_node: Dict[Tuple[float,float], int] = {}
    next_id = 0

    def quant(p):
        return (round(p[0], precision), round(p[1], precision))

    for path_item in paths:
        if isinstance(path_item, dict):
            path = path_item.get('points', [])
            pathid = path_item.get('pathid', path_item.get('path_id', path_item.get('id')))
        else:
            path = path_item
            pathid = None

        prev_node = None
        for pt in path:
            q = quant(pt)
            if q not in coord_to_node:
                nid = next_id
                coord_to_node[q] = nid
                G.add_node(nid, lat=q[0], lon=q[1])
                next_id += 1
            else:
                nid = coord_to_node[q]

            if prev_node is not None:
                a = (G.nodes[prev_node]['lat'], G.nodes[prev_node]['lon'])
                b = (G.nodes[nid]['lat'], G.nodes[nid]['lon'])
                dist = haversine(a, b)
                if not G.has_edge(prev_node, nid):
                    edge_data = {'weight': dist}
                    if pathid is not None:
                        edge_data['pathid'] = pathid
                    G.add_edge(prev_node, nid, **edge_data)
                else:
                    if pathid is not None:
                        existing = G[prev_node][nid].get('pathid')
                        if existing is None:
                            G[prev_node][nid]['pathid'] = pathid
                        elif existing != pathid:
                            if isinstance(existing, list):
                                if pathid not in existing:
                                    existing.append(pathid)
                            else:
                                if pathid != existing:
                                    G[prev_node][nid]['pathid'] = [existing, pathid]
            prev_node = nid

    return G


def split_graph_by_pathid(G: nx.Graph) -> Dict:
    """Split graph into subgraphs keyed by pathid values stored on edges."""
    groups = {}
    for u, v, data in G.edges(data=True):
        pathids = data.get('pathid')
        if pathids is None:
            groups.setdefault(None, []).append((u, v, data))
            continue
        if isinstance(pathids, list):
            keys = pathids
        else:
            keys = [pathids]
        for pid in keys:
            groups.setdefault(pid, []).append((u, v, data))

    subgraphs = {}
    for pid, edges in groups.items():
        H = nx.Graph()
        for u, v, data in edges:
            if u not in H:
                H.add_node(u, **G.nodes[u])
            if v not in H:
                H.add_node(v, **G.nodes[v])
            H.add_edge(u, v, **data)
        subgraphs[pid] = H

    return subgraphs


def _to_xy(lat, lon, lat0):
    """Equirectangular projection to meters using lat0 as reference latitude."""
    R = 6371000.0
    x = math.radians(lon) * R * math.cos(math.radians(lat0))
    y = math.radians(lat) * R
    return x, y


def nearest_distance_to_graph(G, point_lat, point_lon):
    """Compute nearest distance (meters) from point to graph (edges and nodes) using spherical cross-track formula.
    Returns a dict with keys: distance, nearest_node, nearest_edge, nearest_point (lat,lon).
    """
    R = 6371000.0

    def to_rad(lat, lon):
        return math.radians(lat), math.radians(lon)

    def angular_distance_rad(a_lat, a_lon, b_lat, b_lon):
        # central angle
        alat, alon = to_rad(a_lat, a_lon)
        blat, blon = to_rad(b_lat, b_lon)
        dlat = blat - alat
        dlon = blon - alon
        sa = math.sin(dlat/2)**2 + math.cos(alat)*math.cos(blat)*math.sin(dlon/2)**2
        return 2*math.asin(min(1, math.sqrt(sa)))

    def bearing_rad(a_lat, a_lon, b_lat, b_lon):
        # forward azimuth from a to b
        alat, alon = to_rad(a_lat, a_lon)
        blat, blon = to_rad(b_lat, b_lon)
        dlon = blon - alon
        y = math.sin(dlon) * math.cos(blat)
        x = math.cos(alat)*math.sin(blat) - math.sin(alat)*math.cos(blat)*math.cos(dlon)
        return math.atan2(y, x)

    best = {'distance': float('inf'), 'nearest_node': None, 'nearest_edge': None, 'nearest_point': None}

    # check nodes (use haversine)
    for n in G.nodes:
        nlat = G.nodes[n]['lat']
        nlon = G.nodes[n]['lon']
        d = haversine((point_lat, point_lon), (nlat, nlon))
        if d < best['distance']:
            best.update({'distance': d, 'nearest_node': n, 'nearest_point': (nlat, nlon)})

    # check edges using cross-track distance
    for u, v in G.edges():
        a_lat, a_lon = G.nodes[u]['lat'], G.nodes[u]['lon']
        b_lat, b_lon = G.nodes[v]['lat'], G.nodes[v]['lon']

        # angular distances
        delta13 = angular_distance_rad(a_lat, a_lon, point_lat, point_lon)
        delta12 = angular_distance_rad(a_lat, a_lon, b_lat, b_lon)

        if delta12 == 0:
            # degenerate edge, skip (node handled above)
            continue

        # bearings
        theta12 = bearing_rad(a_lat, a_lon, b_lat, b_lon)
        theta13 = bearing_rad(a_lat, a_lon, point_lat, point_lon)

        # cross-track angular distance
        d_xt = math.asin(max(-1.0, min(1.0, math.sin(delta13) * math.sin(theta13 - theta12))))
        dist_xt = abs(d_xt) * R

        # along-track distance from A to closest point
        # formula: delta_at = atan2( sin(delta13)*cos(theta13-theta12), cos(delta13) )
        delta_at = math.atan2(math.sin(delta13) * math.cos(theta13 - theta12), math.cos(delta13))

        # if projection falls outside segment [0, delta12], then nearest is one of endpoints
        if delta_at < 0:
            # nearest to A
            d = haversine((point_lat, point_lon), (a_lat, a_lon))
            if d < best['distance']:
                best.update({'distance': d, 'nearest_edge': (u, v), 'nearest_point': (a_lat, a_lon)})
            continue
        if delta_at > delta12:
            # nearest to B
            d = haversine((point_lat, point_lon), (b_lat, b_lon))
            if d < best['distance']:
                best.update({'distance': d, 'nearest_edge': (u, v), 'nearest_point': (b_lat, b_lon)})
            continue

        # closest point lies on segment: compute destination point from A along bearing theta12 by angular distance delta_at
        # destination formula
        alat, alon = to_rad(a_lat, a_lon)
        theta = theta12
        delta = delta_at
        lat2 = math.asin(math.sin(alat)*math.cos(delta) + math.cos(alat)*math.sin(delta)*math.cos(theta))
        lon2 = alon + math.atan2(math.sin(theta)*math.sin(delta)*math.cos(alat), math.cos(delta) - math.sin(alat)*math.sin(lat2))
        proj_lat = math.degrees(lat2)
        proj_lon = math.degrees(lon2)

        if dist_xt < best['distance']:
            best.update({'distance': dist_xt, 'nearest_edge': (u, v), 'nearest_point': (proj_lat, proj_lon)})

    return best
