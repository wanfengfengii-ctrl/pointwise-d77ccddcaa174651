# 分区复印样

工作坊签发冻结清样，印台持清样文件在自己的工作台登记试印纸和压印。印工把纸况见证与逐次原票分开送回。工作坊凭已收材料审核所选格并签件。两端可运行同一项目，但各用自己的数据库，交换用下载的 JSON 文件办理。印台装妥清样后，即使工作坊停机，也可登记空纸、压印和下载材料。工作坊审签和查签件时只使用本端资料。

## 网页办理

沿用 README.md 的一基坐标和 URL 编码表单。`cells` 写作 `1,1;1,2`，表示非空格集合。网页提供下列办理表单和下载链接。导入时把下载文件的完整 JSON 正文粘贴到 `document` 输入框。下载入口返回 UTF-8 JSON。办理结果及冲突回显使用 HTML。

| 办理 | 方法和路径 | 参数及成功结果 |
| --- | --- | --- |
| 印台首页 | `GET /press` | 清样装入、空纸登记、压印和取件表单。 |
| 工作坊审签首页 | `GET /reprints` | 下载清样、收件、按格审样和按签件号查回。 |
| 工作坊下载冻稿 | `GET /reprint/source` | `proof`，按原清样号下载。 |
| 印台装入冻稿 | `POST /press/sources` | `document`。 |
| 登记空纸 | `POST /press/sheets` | `sheet`、已装入的 `proof`。成功为 `201`，纸样和可涂掩膜来自该清样。 |
| 实压 | `POST /press/impressions` | `sheet`、已装入的 `proof`、`cells`。成功为 `201`，返回本次压印号和取票入口。 |
| 下载逐次原票 | `GET /press/receipt` | `sheet`、`impression`，返回原票。 |
| 下载当前纸况 | `GET /press/witness` | `sheet`，返回同一截点的见证。 |
| 工作坊收件 | `POST /reprint/inbox` | `document`。首次收件为 `201`，相同原件重投为 `200`。 |
| 按所选格审样 | `POST /reprint/reviews` | `sheet`、`cells`，返回所选格的审样页。 |
| 签出分区 | `POST /reprint/sign` | 审样页的 `review`。签出为 `201`，返回签件号。 |
| 查回分区签件 | `GET /reprint/sign` | `signature`，领回冻结签件。 |

每次成功压印都形成一份原票。顺序从每张纸的第 1 笔起连续计，空纸的见证截点为 0。只有装入的同纸样、同掩膜清样所载的有色格可压。一次申请有任何格不合要求时整笔退回，没有新票。纸号在这一对工作台间唯一，清样和签件分别沿用各自的原号。原清样入口及其内容保持原约定。

## 交回的材料

JSON 坐标写作 `[行,列]`。`source` 材料含 `kind` 取值 `source`、`proof`、`paper`、`paintable` 和 `cells`。`paintable` 是完整可涂格数组。`cells` 只含清样上有色的格，每项有 `cell`、`colour`、`origin`。`origin` 含该格末色在冻结清样中所用的 `sample` 和实涂 `receipt`。清样仍按原应用序决定末色出处。例如样例的 `Q-1` 在 `1,1` 上是 `blue`，`origin` 为 `{"sample":"S-1","receipt":"R-000001"}`。

`receipt` 材料含 `kind` 取值 `receipt`、`sheet`、`paper`、`impression`、`sequence`、`proof` 和 `cells`。`cells` 使用同样的逐格字段，只列本次实际压过的格。`impression` 是这张纸的压印原号。`witness` 材料含 `kind` 取值 `witness`、`sheet`、`paper`、`paintable`、整数 `cutoff` 和 JSON 值 `evidence`。见证应能核清截点内各可涂格的实际印层及其对应原票，含可证为空的格。见证的内部表示由实现决定。原票可携带与该表示配套的附加证据。

同纸的不同截点见证在重叠历史内须相容。截点内的原票须与见证相符，核对两种到达先后。见证只确认实际发生的压印事实，只有单独提交原票才记原票实收。尚在最新见证以后的原票可先收，等对应纸况见证后再用于审签。同纸号的印号和实印顺序必须一致。对于相同身份的异文材料或彼此矛盾的材料返回 `409` 且保持已收事实和签出资格。迟到的相容旧见证不改变审样所用的最新截点。

## 所选格的审样和签件

没有见证时显示待见证。已有见证时，按其截点核对所选格，按原实印顺序逐格显示已收层及欠的原票号。区外欠票不妨碍本区签出。只有见证确定没有压过的格才显示留白。齐证的审样页提供签出表单。签出时同一次办理核对最新已收见证与所审格的实际印层身份，签件使用签出时核对的截点。区外变化可继续签。所选格新增实印，即使颜色相同也要返回 `409`，回显同一选区的最新审样结论且不生成签件。

供网页联测读取的结果沿用现有 `data-*` 标记。压印成功页在 `press-result` 元素上给出 `data-impression` 和 `data-sequence`。审样、重审和签件页使用 `region-result` 元素，给出 `data-sheet`、有见证时的 `data-cutoff`，以及 `data-state`，取 `no-witness`、`missing`、`ready` 或 `signed`。签件页另给 `data-signature`。各格有一个 `data-cell` 项，留白标 `data-blank`。格项内的欠票用 `data-missing` 标原号。各实收层标 `data-impression`、`data-sequence`、`data-colour`、`data-proof`、`data-origin` 和 `data-origin-receipt`。可签表单用 `region-sign` 标识，提交 `review`。页面同时显示操作人员可读的结论与出处。签件按号查回时，所选格、截点、印层和出处均按签出时的内容展示。

## 三格来件样例

`samples/press-session.json` 给出一行四格纸 R 的登记、隔线和两笔试色。第 4 格遮挡。用普通入口自左至右分别确认靛蓝、朱红后签清样。第 3 格留白。启动两份服务时可分别执行 `python3 -B press_fixture.py serve --db workshop.sqlite3 --port 8000` 和 `python3 -B press_fixture.py serve --db press.sqlite3 --port 8001`。自动核验可用 `press_fixture.py` 的 `running_desk` 与 `seed_workshop` 准备独立数据库、环回服务和同一份 V1 样件。

把清样装入印台，停止工作坊。按样例登记 T-1，顺次完成前三笔，保存相应材料。下文 I1 至 I5 表示按办理顺序取得的原票，W2 至 W5 表示相应截点下载的见证。

1. 重开工作坊，先收 W3 和 I3。第 1 格应报欠 I1。补交 I1 后，第 1 格按 I1、I3 列两层靛蓝，可独立签出。第 2 格仍欠 I2，第 3 格可以证为留白。
2. 在两个窗口各取一份仍已齐证的第 1 格审样。印台续压第 2 格，交 W4 而暂留 I4。第一张旧页照常签，并固定截点 4。再续压第 1 格，交 W5 而暂留 I5。第二张旧页须返回 `409` 并显示第 1 格的新欠票。首次送回早先保存的 W2，仍按截点 5 审样。
3. 重投相同的原票或见证。再用同号改票，或交来与已收见证相矛盾的票，例如在 I3 的正文多列出一个原清样中合法、I3 实际未压的格。确认退回前后实收和签出结论一致。也可在见证之前先交票，随后核对冲突见证的退回。
4. 两端重开后按签件号查回第 1 格原先签出的两个层次和原出处，按 `Q` 号复领普通清样。

`.pointwise-runtime.json` 使用版本 1 的 Web 运行清单。`setup` 是准备命令列表，每项为 argv。`start`、`verify` 和 `demo` 各为一条 argv，`readiness_path` 指向就绪页。启动命令中的 `${POINTWISE_HOST}` 和 `${POINTWISE_PORT}` 由启动端填入。交付时将分区业务的真实断言和来件演示接入该清单，核验继续执行 `python3 -B check_project.py` 的完整原回归并保留失败退出码。当前 `python3 -B press_fixture.py smoke` 核对双端隔离及样例所需的普通清样。
