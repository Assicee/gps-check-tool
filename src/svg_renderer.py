import networkx as nx


def make_svg_map(G: nx.Graph, points: list, out_html: str = 'out_network_only.html', tracks=None):
    """
    Create a standalone HTML file containing an SVG-only rendering of the road network
    and points. Includes simple zoom controls, layer toggles, hover tooltips and a
    "Connect points" toggle that draws a polyline between points in given order.

    Optional `tracks`: list of {'name': str, 'coords': [(lat, lon), ...]} vehicle track
    polylines rendered as an extra toggleable layer.
    """
    # collect coordinates from graph, points and tracks
    lons = [G.nodes[n]['lon'] for n in G.nodes]
    lats = [G.nodes[n]['lat'] for n in G.nodes]
    for p in points:
        lons.append(p['lon'])
        lats.append(p['lat'])
    for t in (tracks or []):
        for lat, lon in t['coords']:
            lons.append(lon)
            lats.append(lat)

    if not lons or not lats:
        min_lon = min_lat = 0.0
        max_lon = max_lat = 1.0
    else:
        min_lon = min(lons)
        max_lon = max(lons)
        min_lat = min(lats)
        max_lat = max(lats)

    width_deg = max_lon - min_lon if max_lon > min_lon else 1.0
    height_deg = max_lat - min_lat if max_lat > min_lat else 1.0

    canvas_w = 2000
    scale = canvas_w / width_deg
    canvas_h = int(scale * height_deg)
    if canvas_h < 200:
        canvas_h = 200

    def to_px(lon, lat):
        x = (lon - min_lon) * scale
        y = (max_lat - lat) * scale
        return x, y

    # build SVG elements
    point_elems = []
    for i, p in enumerate(points):
        x, y = to_px(p['lon'], p['lat'])
        dist = p.get('distance', None)
        dist_text = f"{dist:.3f} m" if dist is not None else ''
        point_elems.append({'id': f'p{i}', 'x': x, 'y': y, 'dist': dist_text,
                            'vin': p.get('vin', ''), 'ts': p.get('ts', '')})

    # vehicle track polylines (distinct palette from road pathids)
    track_elems = []
    track_palette = ['#e41a1c', '#ff7f00', '#a6761d', '#6a3d9a', '#b15928', '#cab2d6']
    for ti, t in enumerate(tracks or []):
        coords_px = [to_px(lon, lat) for (lat, lon) in t['coords']]
        if not coords_px:
            continue
        pts_str = ' '.join(f'{x:.2f},{y:.2f}' for x, y in coords_px)
        track_elems.append({'name': str(t.get('name', f'track{ti}')),
                            'points': pts_str,
                            'color': track_palette[ti % len(track_palette)]})

    connect_coords = "".join([f"{pe['x']:.2f},{pe['y']:.2f} " for pe in point_elems]).strip()

    # build road items with pathid labels
    road_items = []
    color_palette = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b', '#e377c2', '#7f7f7f']
    pathid_to_color = {}
    def get_pathid_color(pid):
        if pid is None:
            return '#6699cc'
        if pid not in pathid_to_color:
            pathid_to_color[pid] = color_palette[len(pathid_to_color) % len(color_palette)]
        return pathid_to_color[pid]

    pathid_centers = {}
    for u, v, data in G.edges(data=True):
        x1, y1 = to_px(G.nodes[u]['lon'], G.nodes[u]['lat'])
        x2, y2 = to_px(G.nodes[v]['lon'], G.nodes[v]['lat'])
        pathid = data.get('pathid')
        if isinstance(pathid, list):
            pathid = ','.join(str(x) for x in pathid)
        color = get_pathid_color(pathid)
        mx = (x1 + x2) / 2
        my = (y1 + y2) / 2
        if pathid is not None:
            entry = pathid_centers.setdefault(pathid, {'sum_x': 0.0, 'sum_y': 0.0, 'count': 0})
            entry['sum_x'] += mx
            entry['sum_y'] += my
            entry['count'] += 1
        road_items.append({'points': f'{x1:.2f},{y1:.2f} {x2:.2f},{y2:.2f}', 'color': color, 'pathid': pathid, 'mx': mx, 'my': my})

    pathid_labels = []
    for pathid, center in pathid_centers.items():
        if center['count'] > 0:
            cx = center['sum_x'] / center['count']
            cy = center['sum_y'] / center['count']
            pathid_labels.append({'pathid': pathid, 'x': cx, 'y': cy})

    # start html
    html = f'''<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Network SVG</title>
<style>
  body {{ margin:0; font-family: Arial, sans-serif; }}
  #tools {{ position: absolute; top: 8px; left: 8px; background: rgba(255,255,255,0.9); padding:6px; border-radius:4px; box-shadow:0 1px 4px rgba(0,0,0,0.3); z-index:100; }}
  #tooltip {{ position:absolute; pointer-events:none; background: rgba(0,0,0,0.8); color:#fff; padding:4px 6px; border-radius:3px; font-size:12px; display:none; z-index:200; }}
  svg {{ width:100vw; height:100vh; display:block; background:#f5f0f8; cursor: grab; }}
  .road {{ stroke-width: 2; fill: none; stroke-linecap: round; stroke-linejoin: round; }}
  .road-label {{ font-size: 9px; fill: #222; pointer-events: none; text-anchor: middle; }}
  .point {{ fill: green; stroke: #004400; stroke-width: 0.5; }}
  .point.highlight {{ fill: yellow; stroke: orange; r: 4; }}
  .track {{ stroke-width: 2.5; fill: none; opacity: 0.85; stroke-linecap: round; stroke-linejoin: round; }}
  .connect {{ stroke: red; stroke-width: 2; fill:none; stroke-dasharray: 4 2 }}
</style>
</head>
<body>
<div id="tools">
  <button id="zoom_in">+</button>
  <button id="zoom_out">-</button>
  <label><input type="checkbox" id="show_roads" checked> Roads</label><br>
  <label><input type="checkbox" id="show_tracks" checked> Vehicle tracks</label><br>
  <label><input type="checkbox" id="show_points" checked> Points</label><br>
  <label><input type="checkbox" id="show_connect"> Connect points</label>
</div>
<div id="tooltip"></div>
<svg id="svgcanvas" viewBox="0 0 {canvas_w} {canvas_h}" preserveAspectRatio="xMidYMid meet">
  <g id="rootg">
    <g id="roads">
'''

    # add roads
    for item in road_items:
        html += f"      <polyline class='road' points='{item['points']}' stroke='{item['color']}' />\n"

    # add pathid labels at averaged positions (one label per unique pathid)
    for label in pathid_labels:
        html += f"      <text class='road-label' x='{label['x']:.2f}' y='{label['y']:.2f}'>{label['pathid']}</text>\n"

    html += '    </g>\n'
    if track_elems:
        html += '    <g id="tracks">\n'
        for te in track_elems:
            html += f"      <polyline class='track' points='{te['points']}' stroke='{te['color']}'><title>{te['name']}</title></polyline>\n"
        html += '    </g>\n'
    html += '    <g id="points">\n'
    for pe in point_elems:
        html += (f'      <circle id="{pe['id']}" class="point" cx="{pe['x']:.2f}" cy="{pe['y']:.2f}" r="1" '
                 f'data-dist="{pe['dist']}" data-vin="{pe['vin']}" data-ts="{pe['ts']}" />\n')
    html += '    </g>\n'
    html += f'    <g id="connect" style="display:none">\n      <polyline class="connect" points="{connect_coords}" />\n    </g>\n'
    html += '  </g>\n</svg>\n'

    html += '''<script>
(function(){
  var svg = document.getElementById('svgcanvas');
  var rootg = document.getElementById('rootg');
  var tooltip = document.getElementById('tooltip');
  var showRoads = document.getElementById('show_roads');
  var showTracks = document.getElementById('show_tracks');
  var showPoints = document.getElementById('show_points');
  var showConnect = document.getElementById('show_connect');
  var zoomInBtn = document.getElementById('zoom_in');
  var zoomOutBtn = document.getElementById('zoom_out');

  var scale = 1;
  var viewBoxW = svg.viewBox.baseVal.width;
  var viewBoxH = svg.viewBox.baseVal.height;
  var viewBoxX = 0;
  var viewBoxY = 0;

  function updateViewBox(newScale){
    scale = newScale;
    var w = viewBoxW / scale;
    var h = viewBoxH / scale;
    svg.setAttribute('viewBox', viewBoxX + ' ' + viewBoxY + ' ' + w + ' ' + h);
  }

  // Mouse drag to pan
  var isDragging = false;
  var startX, startY;
  var startViewX, startViewY;

  svg.addEventListener('mousedown', function(e){
    isDragging = true;
    startX = e.clientX;
    startY = e.clientY;
    startViewX = viewBoxX;
    startViewY = viewBoxY;
    svg.style.cursor = 'grabbing';
  });

  svg.addEventListener('mousemove', function(e){
    if (!isDragging) return;
    var dx = (e.clientX - startX) / scale;
    var dy = (e.clientY - startY) / scale;
    viewBoxX = startViewX - dx;
    viewBoxY = startViewY - dy;
    var w = viewBoxW / scale;
    var h = viewBoxH / scale;
    svg.setAttribute('viewBox', viewBoxX + ' ' + viewBoxY + ' ' + w + ' ' + h);
  });

  svg.addEventListener('mouseup', function(){
    isDragging = false;
    svg.style.cursor = 'grab';
  });

  svg.addEventListener('mouseleave', function(){
    isDragging = false;
    svg.style.cursor = 'grab';
  });

  zoomInBtn.addEventListener('click', function(){ updateViewBox(scale * 1.2); });
  zoomOutBtn.addEventListener('click', function(){ updateViewBox(scale / 1.2); });

  // Mouse wheel zoom
  svg.addEventListener('wheel', function(e){
    e.preventDefault();
    var delta = e.deltaY > 0 ? 0.9 : 1.1;
    updateViewBox(scale * delta);
  });

  showRoads.addEventListener('change', function(){
    document.getElementById('roads').style.display = showRoads.checked ? '' : 'none';
  });
  showTracks.addEventListener('change', function(){
    var g = document.getElementById('tracks');
    if (g) g.style.display = showTracks.checked ? '' : 'none';
  });
  showPoints.addEventListener('change', function(){
    document.getElementById('points').style.display = showPoints.checked ? '' : 'none';
  });
  showConnect.addEventListener('change', function(){
    document.getElementById('connect').style.display = showConnect.checked ? '' : 'none';
  });

  // hover tooltips for points
  var circles = document.querySelectorAll('.point');
  circles.forEach(function(c){
    c.addEventListener('mouseenter', function(e){
      var dist = c.getAttribute('data-dist');
      var vin = c.getAttribute('data-vin');
      var ts = c.getAttribute('data-ts');
      var lines = [];
      if (dist) lines.push('Distance: ' + dist);
      if (vin) lines.push('VIN: ' + vin);
      if (ts) lines.push('Time: ' + ts);
      tooltip.textContent = lines.join('  |  ');
      tooltip.style.display = 'block';
      tooltip.style.left = (e.pageX + 10) + 'px';
      tooltip.style.top = (e.pageY + 10) + 'px';
      c.classList.add('highlight');
    });
    c.addEventListener('mousemove', function(e){
      tooltip.style.left = (e.pageX + 10) + 'px';
      tooltip.style.top = (e.pageY + 10) + 'px';
    });
    c.addEventListener('mouseleave', function(){
      tooltip.style.display = 'none';
      c.classList.remove('highlight');
    });
  });
})();
</script>
</body>
</html>
'''

    # write file
    if out_html:
        with open(out_html, 'w', encoding='utf-8') as f:
            f.write(html)
    return out_html
