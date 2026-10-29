# GPS Road Network Tool

工具：从路径文件构建路网并展示，支持 Matplotlib 静态图、Folium 交互地图、以及 SVG-only 路网可视化。

## 安装

确保已激活 Python 虚拟环境并安装依赖：

```bash
python -m pip install -r requirements.txt
```

## 运行示例

### 1. 生成 Matplotlib 图并显示

```bash
python run.py data/Path.txt --show
```

### 2. 生成交互 Folium HTML 地图

```bash
python run.py data/Path.txt --html map.html
```

### 3. 生成 SVG-only 路网页面（无地图底图）

```bash
python run.py data/Path.txt --svg out_network_only.html
```

### 4. 默认行为：直接生成无底图 SVG 交互 HTML

如果不指定 `--html` 或 `--svg`，默认会生成 `out_network_only.html`：

```bash
python run.py data/Path.txt
```

### 5. 使用 point 文件并显示点到路网最近距离

```bash
python run.py data/Path.txt --points data/point.txt --svg out_network_only.html
```

### 5. 按 `pathid` 划分路网并输出多个 SVG 子图

```bash
python run.py data/Path.txt --svg out_network_only.html --split-by-pathid
```

### 6. 数据库模式：MySQL 路网 + TDengine 车辆轨迹

从 MySQL `path` 表读取路网（按 `route_network_id` 过滤，自动跳过 `deleted=1`），
从 TDengine 超级表（REST 接口，无需安装客户端）读取车辆定位轨迹，
同图渲染并计算每个定位点到路网的最近距离：

```bash
# 先复制配置模板并填入真实连接信息与查询条件（见下方“数据库配置”）
copy config.example.json config.json

# 查询条件（路网 id / VIN / 时间窗）和输出文件名都写在 config.json 里，直接裸跑即可
python run.py

# 想临时换条件才用命令行参数覆盖，不传就用配置文件里的
python run.py --route-network-id 3 --vin LSGxxxxxx --vin LSGyyyyyy ^
    --start "2026-10-29 13:00:00" --end "2026-10-29 14:00:00" ^
    --html check.html

# 用本地文件跑旧模式（即使 config.json 存在）
python run.py --file-mode data/Path.txt --svg out.html

# 之后不连数据库，直接用缓存重跑/调图
python run.py --from-cache fetch_result.json --svg check.svg.html
```

说明：
- MySQL 只读取 `path` 表（`points` 列，可配置 `query.points_field` 换成 `sample_points` 等列）；
  `points` 字段解析兼容 JSON 数组、对象列表、`{"points": [...]}` 包装以及 `"lon,lat;lon,lat"` 字符串。
- TDengine 走 JDBC `TAOS-RS` 同款的 REST 接口（如 `100.90.219.15:38004`），
  `longitude/latitude` 是 NCHAR 字符串，读取时自动转 float，无法解析的行会被跳过并计数。
- 时间写法不带时区标记（如 `2026-10-29 13:30:00`）按**本机时区（北京时间）**解析并自动换算成 UTC 查询；
  带 `Z` 或 `+08:00` 后缀则按字面时区使用——直接写 `13:30Z` 会查晚上 9 点半，容易踩坑。
- 配置和命令行都没给 `start/end` 时，查询最近 `minutes`（默认 30）分钟。
- 输出图里包含可开关的 “Vehicle tracks” 图层；悬停点位可看到 最近距离 / VIN / 时间。

## 参数说明

- `file`：输入路径文件，支持 JSON 数组格式，每个对象包含 `points`。
- `--points`：可选点文件；默认点文件路径可在 `run.py` 中修改。
- `--html`：输出 Folium 交互 HTML 文件。
- `--svg`：输出独立 SVG-only HTML 文件，仅显示路网与点，支持滚轮缩放与拖拽平移。
- `--split-by-pathid`：如果 `Path.txt` 中每条路径对象包含 `pathid`，则按 `pathid` 拆分生成多个子图。
- `--save`：保存 Matplotlib 图像到文件。
- `--no-show`：不弹出 Matplotlib 窗口。
- `--precision`：经纬度坐标四舍五入精度，默认为 `6`。

### 数据库模式参数

筛选条件（路网 id、VIN、时间窗）**推荐写在 `config.json` 的 `query` 段**，命令行参数仅作临时覆盖：

- `--db`：显式使用数据库模式（MySQL 取路网 + TDengine 取轨迹）。`config.json` 里 `mode` 为 `db` 时可不传。
- `--file-mode`：强制走本地文件模式（即使存在 `config.json`）；显式传入路径文件位置参数也等价于走文件模式。
- `--config`：连接配置 JSON，默认 `config.json`（模板见 `config.example.json`）。
- `--route-network-id`：临时覆盖配置里的 `query.route_network_id`；都没有则取全部未删除路径。
- `--path-field`：临时覆盖 `query.points_field`（`points`/`sample_points`/`control_points`/...）。
- `--vin`：临时覆盖 `query.vins`，可重复传；两处都没给则查全部车辆。
- `--start` / `--end`：临时覆盖 `query.start` / `query.end`，格式 `"YYYY-MM-DD HH:MM:SS"` 或 ISO（如 `"2026-10-23T05:20:00.000Z"`）。
- `--minutes`：临时覆盖 `query.minutes`；仅当两处都没给时间窗时，取最近 N 分钟（默认 30）。
- `--cache`：把本次取到的路网+轨迹存成 JSON；`--from-cache` 从该文件离线重跑（不连库）。

## 数据库配置

`config.json` 结构（复制 `config.example.json` 修改）：

```json
{
  "mode": "db",                          // 裸跑 `python run.py` 的默认模式：db 或 file
  "mysql":    {"host": "...", "port": 3306, "user": "...", "password": "...", "database": "..."},
  "tdengine": {"host": "100.90.219.15", "port": 38004, "user": "root", "password": "...",
               "database": "...", "stable": "vehicle_position"},
  "query": {
    "route_network_id": 459,             // 按 path.route_network_id 过滤路网
    "points_field": "points",            // 使用哪个点位列
    "vins": ["LFCDKG7P7S1004066"],      // 车辆 VIN 列表；[] 表示全部车辆
    "start": "2026-10-29 13:30:00",     // 时间窗起点（不带时区=北京时间，自动转UTC）；null=不限
    "end":   "2026-10-29 14:00:00",     // 时间窗终点；null=不限
    "minutes": 30                        // 无 start/end 时取最近 N 分钟
  },
  "output": {
    "html": "live_check.html",          // 裸跑时输出的 Folium 交互地图
    "svg": "live_svg.html",             // 裸跑时输出的独立 SVG 地图
    "cache": "live_test.json"           // 取数结果缓存，供 --from-cache 复用
  }
}
```

（示例中的 `//` 注释仅为说明，实际 `config.json` 里不能写注释。）

`CHANGE_ME` 是占位符，程序遇到占位符会直接报错提醒，不会拿假值去连库。

## 数据格式

### 路径文件示例

```json
[
  {
    "pathId": 11770,
    "points": [[118.86286226518529, 32.168708834055764], [118.86285995618105, 32.1687118005453]]
  },
  {
    "pathId": 11771,
    "points": [[118.8627260339236, 32.16888385694758], [118.86272422423168, 32.168886190182725]]
  }
]
```

> 支持 `pathid`、`pathId`、`path_id` 等字段名。

### 点文件示例

```json
[
  {"longitude": 100.05, "latitude": 0.02},
  {"lon": 100.08, "lat": 0.01}
]
```
