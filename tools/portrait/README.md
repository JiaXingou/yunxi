# 云息 · 角色制作工具

游玩只需打开仓库根目录的 [云息.html](../../云息.html)。检查现有游戏或导出工程，可在准备环境后直接跳到最后一节。重建时，`pack.cjs`、`pack-visibility.cjs` 和 `stills.cjs --pack` 会改写这个 HTML，建议先保存本地修改。

## 准备环境

在仓库根目录用 Bash 或 Zsh 运行，保持同一个终端会话。使用 Python 3 和 NumPy、本地 Node.js 24，以及支持 C++17 的编译器。将下方 Chrome 路径换成本机可执行文件路径。若已安装 Playwright 配套的 Chromium，可省去 `CHROME_BIN`。

```sh
build="$(mktemp -d)"
python3 -m venv "$build/venv"
source "$build/venv/bin/activate"
python3 -m pip install numpy
npm install --prefix "$build" playwright@1.62.1 sharp@0.35.6
export NODE_PATH="$build/node_modules"
export CHROME_BIN="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
```

## 重建头颈、眼睑和双手

`sculpt.py` 和 `hands.py` 从 [R5 归档](../../art/characters/v7-r5/) 的 `rebuild.zip` 读取两份基础网格数据和 MakeHuman 拓扑。默认复用游戏内嵌的肤色 UV 贴图。

```sh
python3 -B tools/portrait/sculpt.py "$build/head.json"
node tools/portrait/pack.cjs "$build" --reuse-maps
```

如需重烘肤色，保留上一步的 `head.json`，改用下面两条命令。输入是另行生成的两张 1254 × 1254 中性肤色素材 `m.png`、`f.png`。这两张素材和原始三视图均未入仓。

```sh
node tools/portrait/complexion.cjs /path/to/贴图源 "$build"
node tools/portrait/pack.cjs "$build"
```

## 更新环境遮蔽与离线静帧

更改网格后，先从游戏抓取各套衣装和姿势。月白的 7 组网格按 1536 个方向采样，含月华清的垂袖站姿。其余 12 组按 1024 个方向采样。打包后重新拍摄 32 张 WebP，供无法启用 WebGL 时显示。

```sh
node tools/portrait/capture.cjs "$build/ao"
c++ -std=c++17 -O3 -pthread tools/portrait/visibility.cpp -o "$build/visibility"
"$build/visibility" 1536 "$build"/ao/{m,f}-ivory-{studio,porter,monk} "$build/ao/f-ivory-drape"
"$build/visibility" 1024 "$build"/ao/{m-red,m-ink,f-jade,f-ink}-{studio,porter,monk}
node tools/portrait/pack-visibility.cjs "$build/ao"
node tools/portrait/stills.cjs "$build/stills"
node tools/portrait/stills.cjs "$build/stills" --pack
```

## 检查和导出

`verify.cjs` 在离线浏览器会话中执行检查，也可在命令后指定 `views`、`geometry`、`mobile` 或 `fallback`。其中 `mobile` 只在桌面浏览器模拟触控和横竖屏。

```sh
node tools/portrait/verify.cjs
node tools/portrait/controls.cjs "$build/rig"
python3 -B tools/portrait/proportions.py m "$build/rig/m.glb"
python3 -B tools/portrait/proportions.py f "$build/rig/f.glb"
blender -b -P tools/portrait/blender.py -- "$build/rig" "$build/editor"
```

`controls.cjs` 输出月白男修、月华清合手和垂袖的 GLB，以及两份五官控制数据。`proportions.py` 仅适用于游戏直接导出的月白正面站姿，女修使用合手。它按身高对齐网格，比较男修 23 行、女修 30 行的衣装半宽与目测参考值，包含薄纱边缘。这些取样参与过调形，无法衡量认脸效果或整体还原度。

最后一条命令需要 Blender 4.5 LTS 和 glTF 导入器。可在末尾加 `--preview` 渲染预览。打开 `$build/editor` 中的工程后，选中“照形 · 青白男修”或“照形 · 月华清”，在对象自定义属性调节五官，播放时间轴查看眨眼。女修另有“垂袖”开关。工程未绑定全身骨骼，游戏内风动、呼吸和专用光照未导出。
