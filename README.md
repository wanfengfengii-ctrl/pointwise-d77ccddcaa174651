# 社区拓印工作坊校样台

设计员登记纸样，助教调整隔线，学员在浏览器预览并确认试色。带班人把已成立的实涂签成清样，印台凭清样号领取格色和逐笔出处。

分区复印样（印台与工作坊分开送回原票和纸况见证、按格审样并签出）见 `PRESS-PROOFS.md`；`press_fixture.py` 提供双端演示设施，`demo.py` 同时重放普通试色和分区来件。

## 打开工作台

需要 Python 3.11 和标准库，无需安装依赖。从项目目录运行以下命令。

```sh
python3 -B -m desk.runtime --db workshop.sqlite3 init
python3 -B -m desk.runtime --db workshop.sqlite3 load samples/four-cells.json
python3 -B -m desk.runtime --db workshop.sqlite3 load samples/masked-cells.json
python3 -B -m desk.runtime --db workshop.sqlite3 serve --port 8000
```

在浏览器打开 `http://127.0.0.1:8000/`，按纸样号 `P` 或 `M` 打开工作台。`P` 是中央有隔线的四格纸。`M` 是右下角被遮挡的二维纸样。`load` 文件提供 `paper`、`rows`、`columns`、`paintable` 和 `guides`。坐标是 `[行,列]`，每条隔线由两个坐标组成。重复装载同号纸样会返回错误。重复启动或执行 `init` 会保留纸样、修订、实涂和清样。

开两个窗口从 `P` 的第 1 格预览靛蓝。在一个窗口确认并签出清样。撤掉 `(1,2)` 与 `(1,3)` 之间的隔线后，原实涂仍然是左两格。从另一个窗口提交旧预览，会看到四格待确认。再确认一次才试涂整行。增回中线后从第 4 格确认朱红，签出的下一份清样为左蓝右红，首份清样可按原号查回。

带班人办完后可以结样。

```sh
python3 -B -m desk.runtime --db workshop.sqlite3 close P
```

结样后停止增撤隔线及新试色。工作台、旧实涂和清样仍可查回。清样签出与结样各自独立，纸样已有实涂时可以签出清样。

## 本地 HTTP 接口

成功及业务错误均返回 UTF-8 HTML。POST 以 `application/x-www-form-urlencoded` 提交。格坐标从 1 开始，写作 `行,列`。多个可涂格以分号分隔，留空登记空掩膜。隔线两端必须同为可涂格且共享一条边，交换端点仍表示同一条线。`blue`、`red`、`yellow` 分别为靛蓝、朱红、姜黄。

| 操作 | 方法及入口 | 字段 | 已有行为 |
| --- | --- | --- | --- |
| 登记纸样 | `POST /papers` | `paper`、`rows`、`columns`、`paintable` | `201` 返回开放工作台。重复号返回 `409`，非法尺寸和坐标返回 `400`。 |
| 编辑隔线 | `POST /guides` | `paper`、`first`、`second`、`action=add` 或 `remove` | `200` 返回工作台及修订，实际变化才推进修订。非法公共边返回 `400`。 |
| 打开工作台 | `GET /workspace` | `paper` | `200` 返回纸面、隔线、当前可用动作及已成立实涂。 |
| 预览试色 | `POST /previews` | `paper`、`start`、`colour` | `200` 返回待确认格。不可涂起格或未知色号返回 `400`。 |
| 确认试色 | `POST /confirm` | 待确认表单中的 `preview` | `201` 返回已成立实涂及回执。范围变化返回 `409` 和再次确认表单，首次提交不落色。已成功使用的表单结束办理。 |
| 查回实涂 | `GET /samples` | `sample`，如 `S-1` | `200` 返回原覆盖、色号、起格及回执。 |
| 签出清样 | `POST /proofs` | `paper` | `201` 返回清样号和印台视图。无实涂返回 `409`。 |
| 复领清样 | `GET /proofs` | `proof`，如 `Q-1` | `200` 返回该号签出时保存的格色、留白和出处。 |

未知纸样、实涂、清样及待确认编号返回 `404`。关闭纸样的编辑、预览和确认返回 `409`。无效办理不会生成成功回执。给预览的范围按行列排列，由起格沿未被隔断的四邻公共边计算。确认比较格集合，无关修订变化仍可直接办理。实涂范围在成立时保存，清样按应用顺序覆盖，同一格采用最后覆盖色。撤线、后来试色及重开均保持既有的实涂和已签清样。

Python 调用可使用 `paper.catalog.register_paper`、`paper.lifecycle.close_paper`、`guides.edit.edit_guide`、`guides.view.current_guide_view`、`guides.view.guide_view_at`、`desk.preview_page.create_preview`、`desk.confirmation.handle_confirmation`、`colour.ledger.read_sample`、`proof.issue.issue_proof` 和 `proof.archive.read_issued_proof`。数据库连接和建表由 `desk.runtime` 提供。历史隔线修订从 `0` 起，未发生过的修订会报找不到。

## 正常回归和演示

```sh
python3 -B check_project.py
python3 -B -m tests.test_day
```

完整回归通过物化后的标准检查入口运行。演示在临时 SQLite 库及环回 HTTP 服务上重放一整天的工作。它从实际网页读取待确认表单，断言格集合、回执及两份清样，再输出试色和签样结果。浏览器与回归均使用正常业务入口。
