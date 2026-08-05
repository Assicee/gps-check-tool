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

```bashpy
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

## 参数说明

- `file`：输入路径文件，支持 JSON 数组格式，每个对象包含 `points`。
- `--points`：可选点文件；默认点文件路径可在 `run.py` 中修改。
- `--html`：输出 Folium 交互 HTML 文件。
- `--svg`：输出独立 SVG-only HTML 文件，仅显示路网与点，支持滚轮缩放与拖拽平移。
- `--split-by-pathid`：如果 `Path.txt` 中每条路径对象包含 `pathid`，则按 `pathid` 拆分生成多个子图。
- `--save`：保存 Matplotlib 图像到文件。
- `--no-show`：不弹出 Matplotlib 窗口。
- `--precision`：经纬度坐标四舍五入精度，默认为 `6`。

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
