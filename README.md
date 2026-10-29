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
# 先复制配置模板并填入真实连接信息
copy config.example.json config.json

# 默认取最近 30 分钟所有车辆的轨迹
python run.py --db --html check.html

# 指定车辆、时间窗、路网范围，并把取数结果缓存下来
python run.py --db --route-network-id 3 --vin LSGxxxxxx --vin LSGyyyyyy ^
    --start "2026-10-29 13:00:00" --end "2026-10-29 14:00:00" ^
    --cache fetch_result.json --html check.html

# 之后不连数据库，直接用缓存重跑/调图
python run.py --from-cache fetch_result.json --svg check.svg.html
```

说明：
- MySQL 只读取 `path` 表（`points` 列，可用 `--path-field` 换成 `sample_points` 等列）；
  `points` 字段解析兼容 JSON 数组、对象列表、`{"points": [...]}` 包装以及 `"lon,lat;lon,lat"` 字符串。
- TDengine 走 JDBC `TAOS-RS` 同款的 REST 接口（如 `100.90.219.15:38004`），
  `longitude/latitude` 是 NCHAR 字符串，读取时自动转 float，无法解析的行会被跳过并计数。
- 不给 `--start/--end` 时默认查询最近 `--minutes`（默认 30）分钟。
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

- `--db`：启用数据库模式（MySQL 取路网 + TDengine 取轨迹），不再读取本地路径/点文件。
- `--config`：连接配置 JSON，默认 `config.json`（模板见 `config.example.json`）。
- `--route-network-id`：按 `path.route_network_id` 过滤路网；不传则用配置里的 `query.route_network_id`，都没有则取全部未删除路径。
- `--path-field`：使用 `path` 表哪个点位列（`points`/`sample_points`/`control_points`/...）。
- `--vin`：车辆 VIN 过滤，可重复传；不传查全部车辆。
- `--start` / `--end`：TDengine 时间窗，格式 `"YYYY-MM-DD HH:MM:SS"`。
- `--minutes`：未给时间窗时，取最近 N 分钟（默认 30）。
- `--cache`：把本次取到的路网+轨迹存成 JSON；`--from-cache` 从该文件离线重跑（不连库）。

## 数据库配置

`config.json` 结构（复制 `config.example.json` 修改）：

```json
{
  "mysql":    {"host": "...", "port": 3306, "user": "...", "password": "...", "database": "..."},
  "tdengine": {"host": "100.90.219.15", "port": 38004, "user": "root", "password": "...",
               "database": "...", "stable": "vehicle_position"},
  "query":    {"route_network_id": null, "points_field": "points"}
}
```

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
