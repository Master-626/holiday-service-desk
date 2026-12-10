# Holiday Service Desk · 节日班表核对台

[![工作台实际截图封面](docs/media/cover.png)](https://master-626.github.io/holiday-service-desk/)

[English](README.md) · [观看带中文字幕的操作实录](https://master-626.github.io/holiday-service-desk/) · [下载 v1.0.0](https://github.com/Master-626/holiday-service-desk/releases/tag/v1.0.0) · [公开测试](https://github.com/Master-626/holiday-service-desk/actions/workflows/verify.yml)

**节日公告写着「按周日班表」，GTFS 里的每条线路都改对了吗？** 运营方录入公告出处、指定日期与线路范围；工作台对本地静态班表逐线路、方向、运营日检查，保留支持或反驳公告的文件行，再由人决定该找谁核实。它不是公交出行应用、实时服务预测，也不替代 GTFS 合规校验器。

## 五步做完一次复核

1. 准备 **Python 3.10 或更高版本**和现代浏览器。下载 Release 的 `holiday-service-desk-1.0.0.pyz`，用 `Get-FileHash` 或 `sha256sum` 与同页 `SHA256SUMS.txt` 比对。运行 `python holiday-service-desk-1.0.0.pyz serve --open`。端口冲突时加 `--port 0`。运行不需要联网或安装依赖。
2. 首次打开看到的是**虚构示例**。在 **Workspace → Choose feed ZIP** 打开自己的文件。新工作区不会沿用示例公告。原始 ZIP 不会被解压写回或修改。
3. 在 **Notice register → Add notice** 输入公告编号、出处、日期、线路和预期：停运、参照具体日期或限定首站发车窗口。不会按节日名称猜日期或规则。
4. 在 **Review board** 选择一行。**Inspect full source evidence** 能看到每个适用服务 ID 的周历和日期例外、班次与时刻来源行。**Record review decision** 记录复核人、意见及后续处置，不会把「不一致」改写为「一致」。
5. **Export report** 导出全部行的 HTML、CSV 或 JSON。要继续工作则点 **Workspace → Save session**：文件内含原始 feed 和复核记录，请按内部资料保管。下次 **Open session** 会重跑核对，并拒绝继承不匹配的决策。关闭页面前务必保存。

也可直接从源码运行 `python -m holidaydesk serve --open`；或用 `python -m pip install --no-index holiday_service_desk-1.0.0-py3-none-any.whl` 离线安装，再执行 `holidaydesk serve --open`。界面为英语，本页提供中文操作对照。

## 看懂八行结果

原创 Wickwater 示例有四条线路、五份公告，得到三行一致、两行不一致、一行证据不足、两行超出覆盖期：

- **H1** 的 12 月 25 日停运公告对两个方向都不一致；工作日班次仍在生效。发现的是两份发布信息有差异，不代表已经知道哪份错。
- **A2** 撤销工作日服务并加开周日服务，与公告明确指定的 12 月 20 日比较；不只比总班数，也比发车时刻、停站顺序及相对时刻。
- **N7** 写作 25:10 的班次仍属于前一运营日。窗口指包含上下界的**首站发车范围**，不承诺边界时刻一定发车。
- **Q4** 缺方向且只给近似班距，不能得出逐方向的具体时刻。超出 feed 覆盖期的 H1 公告也不能据此判为停运。

[查看已导出的 HTML 实例](https://master-626.github.io/holiday-service-desk/example-ledger.html) · [逐项复算、标准样例与真实快照核验](docs/examples.md) · [需求原始研究与竞品区别](docs/research.md)。

## 接入本地流程

```sh
python -m holidaydesk demo winter-case
python -m holidaydesk inspect winter-case/demo.zip
python -m holidaydesk audit winter-case/demo.zip winter-case/demo-notices.json --format html --out review.html
python -m holidaydesk audit winter-case/demo.zip winter-case/demo-notices.json --format csv --out ledger.csv
python -m holidaydesk audit winter-case/demo.zip winter-case/demo-notices.json --summary --out review.json
python -m holidaydesk audit winter-case/demo.zip winter-case/demo-notices.json --summary --fail-on-findings
```

默认输出 JSON；传入 `--fail-on-findings` 时，完成且包含非一致行返回 **3**，完整报告仍先写出。正常完成为 **0**，输入、路径或调用错误为 **2**。输出文件必须是新文件。参见[接口、覆盖边界和限制](docs/architecture.md)。

新增 **`--summary`**：导出成功后向 **stderr** 输出总行数和四种状态的计数，零计数也保留，不会混入 stdout 上的 JSON、CSV 或 HTML。它可与 `--out`、`--fail-on-findings` 配合使用；输入无效或输出文件已存在时，不打印成功摘要。随附示例的摘要为：

```text
Summary: 8 rows; match=3; mismatch=2; insufficient=1; outside=2
```

公告 ID 按原文精确区分，`"WIN-02"` 与 `" WIN-02 "` 是两个不同 ID；整理公告或关联导出表时应保持一致。线路范围使用 GTFS 的 route_id，而非显示名称；参照班表须指定不同于目标日的具体运营日期。

## 开发验证与打包

在仓库根目录执行。Python 要求 3.10+；浏览器检查另需 Node 22 和 Chrome。先安装固定版本的开发工具：

```sh
python -m pip install -r requirements-dev.txt
npm ci --ignore-scripts
```

再运行：

```sh
python -m ruff check .
python -m pytest
python -m unittest discover -s tests -v
npm test
python tools/package_smoke.py
python tools/build.py
```

`npm test` 调用原有 `npm run test:browser`，启动临时本机服务并验证工作台。需要时设置 `CHROME_PATH` 或 `PYTHON`；例如 Linux 使用 Chromium 可运行 `CHROME_PATH=/usr/bin/chromium npm test`。仓库根目录直接执行 `pytest` 也可正常导入包，原有 unittest 发现方式继续支持。CI 在推送到 `main` 和 pull request 时执行 Linux/Windows Python 检查，并在 Linux 执行浏览器检查。

应用、测试和构建过程均不下载 feed、不访问外部服务；安装开发依赖可能需要包索引，离线开发机须预先备好固定版本的 Python 包、锁定的 npm 包和浏览器。真实运营数据测试仅在设置 `HOLIDAYDESK_UP_EXPRESS_ZIP` 时读取本地快照并核验哈希，默认跳过。

从相同标签运行 `python tools/build.py` 可复现 wheel、单文件应用及 SHA-256；修改后的源码会产生不同摘要。`python tools/package_smoke.py` 校验同一源码两次构建字节一致，并在源码目录外运行打包版本。构建不需要第三方构建后端，Python 应用仍仅依赖标准库。

软件、原创建模数据及实录使用 MIT；随附标准小样例为独立的 Apache-2.0 许可，真实运营数据未再分发。详见[数据来源和许可](holidaydesk/data/DATA-NOTICES.md)。开发使用了 AI 辅助；图片和影片均来自实际运行，不是运营机构的背书。
