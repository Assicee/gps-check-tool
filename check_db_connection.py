"""Probe MySQL / TDengine connectivity and locate the databases we need.

- MySQL: find which schema contains the `path` table, and show row counts per route_network_id.
- TDengine: test the REST endpoint credentials and find which database holds `vehicle_position`.
"""
import json
import sys

sys.path.insert(0, '.')
cfg = json.load(open('config.json', encoding='utf-8-sig'))

print('=== MySQL ===')
try:
    import pymysql
    my = cfg['mysql']
    conn = pymysql.connect(host=my['host'], port=int(my['port']), user=my['user'],
                           password=my['password'], charset='utf8mb4', connect_timeout=10)
    with conn.cursor() as cur:
        cur.execute("SELECT table_schema, table_rows FROM information_schema.tables WHERE table_name = 'path'")
        rows = cur.fetchall()
        print('[mysql] schemas containing `path`:', rows)
        if rows:
            schema = rows[0][0]
            cur.execute(f"SELECT route_network_id, COUNT(*) FROM `{schema}`.`path` WHERE deleted = 0 GROUP BY route_network_id ORDER BY COUNT(*) DESC LIMIT 20")
            print(f'[mysql] {schema}.path live rows per route_network_id:', cur.fetchall())
            cur.execute(f"SELECT id, path_name, LEFT(points, 120) FROM `{schema}`.`path` WHERE deleted = 0 LIMIT 2")
            for r in cur.fetchall():
                print(f'[mysql] sample row: id={r[0]} name={r[1]!r} points[:120]={r[2]!r}')
    conn.close()
    print('[mysql] connect OK')
except Exception as e:
    print('[mysql] FAILED:', type(e).__name__, e)

print('=== TDengine (REST) ===')
try:
    import requests
    td = cfg['tdengine']
    url = f"http://{td['host']}:{int(td['port'])}/rest/sql"
    auth = (td['user'], td['password'])

    def run(q):
        r = requests.post(url, data=q.encode('utf-8'), auth=auth, timeout=15)
        p = r.json()
        if p.get('code') != 0:
            print(f'[td] {q!r} -> code={p.get("code")} message={p.get("message")!r}')
        else:
            print(f'[td] {q!r} -> rows={p.get("rows")} data={p.get("data")[:20]}')

    run('SHOW DATABASES')
    run("SELECT `database`, `name` FROM information_schema.stables WHERE `name` = 'vehicle_position'")
    print('[td] connect OK')
except Exception as e:
    print('[td] FAILED:', type(e).__name__, e)
