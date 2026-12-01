# 社区广播剧排练播控

录音组登记录段及其修订。编排员用具名拍区发行排练单，控台把发行内容安排成独立任次。现场设备按固定拍位步进，交班员以有序实播和未播覆盖核对整场排练。

## 本地运行

使用 Python 3.11 标准库，在项目根目录执行以下命令。交付环境提供 `check_project.py`。

```sh
python3 -B check_project.py
python3 -B -m desk.demo
python3 -B -m desk.service --database rehearsal.sqlite --port 8765
```

服务监听 `127.0.0.1`。服务也会启动一个环回监听口，用于控台与现场之间的办理和原号核回。两端在同一 SQLite 文件上使用独立连接和各自的提交。首次启动从 `samples/rehearsal.json` 登记修订并提交初始化标记。后续打开同一路径会保留用户记录、发行和场记。演示使用临时目录，并在实际 HTTP 请求和场记核对结束后清理。

## 编排和播放

拍从 1 起算，拍区含首尾。各区按提交列序编成任次拍位，区间可跳过源拍，也可再次选择同一源拍。例如 A 的 `[1,5]` 和 `[7,8]` 有七个拍位，第六个拍位是源拍 7。发行后的布局保留录段、修订、区名及拍位与源拍之间的对应。

`program.clips.register_clip` 和 `program.revisions.save_revision` 提供编排员的 Python 写入入口。用 `storage.connection(path)` 打开已初始化的库，在 `storage.write(db)` 中登记或保存。重复保存完全相同的资料会读回原件，已存在键的内容不同返回 `Problem` 409。

```python
from desk.service import initialize_rehearsal
from program.clips import register_clip
from program.revisions import save_revision
from storage import connection, write

initialize_rehearsal('rehearsal.sqlite')
with connection('rehearsal.sqlite') as db, write(db):
    register_clip(db, 'D', '列车过桥')
    save_revision(db, 'D', 'd1', 4)
```

HTTP 请求和响应采用 JSON。下表中各 POST 字段都位于顶层 JSON 对象，GET 字段为查询参数。`scene`、`request`、`clip`、`revision` 和 `handoff` 用非空字符串，`issue` 和 `occurrence` 用正整数。同一个录段可重复候播。场次内的任次号对应一次安排。

| 请求 | 字段 | 成功结果 |
| --- | --- | --- |
| `POST /publish` | `title`, `clips` | 201，发行号 `issue` 及各录段的 `length` 和具名 `spans` |
| `POST /queue` | `scene`, `issue`, `clip` | 201，独立任次 `occurrence`、固定 `layout` 和 `queued` 状态 |
| `POST /command` | `scene`, `request`, `action`, `occurrence` | 200 已确认的原结果，或 202 `pending` |
| `POST /tick` | `scene`, `beats` | 200，本次新增 `events` 及结束时设备 `output` |
| `GET /order` | `scene`, `request` | 200 已确认的原结果，或 202 `pending` |
| `POST /close` | `scene`, `request` | 200，`handoff`、`receipt`、`book` |
| `GET /book` | `handoff` | 200，原关场结果 |

发行对象示例如下。拍区长度等于 `last - first + 1`。区间为空、倒置、越界、端点非整数或所选修订为零拍时返回 422，整张发行不会部分生效。未知录段、修订、发行、发行内录段、原单或交班号返回 404。

```json
{"title":"过桥","clips":[{"clip":"D","revision":"d1","ranges":[{"name":"桥头","first":2,"last":4}]}]}
```

`start` 开播空闲出口上的候播任次。`interrupt` 用候播任次接管正在播放的出口，暂停原任次并保存下一未播拍位。`end` 可结束当前任次，也可结束暂停任次。结束暂停任次时，顶层保持播放。顶层退场按原暂停关系接回最近仍有资格的祖先，祖先已全部结束时切为静音。回执中的 `ended`、`resumed`、`first_position`、`first_beat` 分别是实际结束任次、恢复任次、恢复首拍位、恢复源拍，无对应值时为 `null`。恢复绑定本身不产生新的实播。

`tick` 的 `beats` 为正整数。推进按实际输出消耗步数，任次自然用尽时办理退场。有祖先接回则可在同次步进中继续，静音则停止。`events` 按场次实际序号排列。非法步长返回 422，进度不动。`output` 给出当前任次、下一拍位、下一源拍及 `muted` 状态。

原单号在场次内绑定动作与任次。同号同参复办或领回原结果，换参返回 409。现场非法任次状态返回固定的 409，查询这类已确认原单也返回该 409。`order` 只核回，原单未出现场结果时保持待查。待查仅表示控台尚无现场确认。现场可能已办理，查询或复领没有额外实播。

关场将待查、现场活动或暂停任次、设备绑定列入 `blockers`。存在未结事项时返回 409，`handoff` 为空。仍候播的任次计入未播覆盖。允许签发无实播且已结清的场次。签发后同号关场重领原件，另号关场、新候播、新命令及步进返回 409，之前的命令和场记仍可按原号读取。场记以任次拍位核对覆盖，未播部分以各具名区内的闭合拍位和源拍范围表示。
