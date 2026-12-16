# tests · 测试层

独立于 `score/` 与 `model/` 的验证层：

- `*_test.py`：回归套件（`run_all.py` 登记）；
- `fixtures/`：测试输入（MusicXML / 旧谱 / 真实谱）；
- `snapshots/`：渲染视觉回归基线。

测试层不进入技能运行路径；删掉会失去“改动没破坏引擎”的证明。
