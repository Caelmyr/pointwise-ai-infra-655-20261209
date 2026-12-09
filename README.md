# 雨量站交班账

自动雨量站的主备记录器上报时段和累计翻斗数。会话接受回读、接收交班请求、生成报价并登记实际入账的班次。命令与回执使用 UTF-8 JSON Lines，一行一个对象。回执随命令完成输出，调用者可以保持输入管道开启。

```sh
python3 -m rainledger < sample_data/ridge-session.jsonl
python3 -m unittest discover -v
docker compose run --build --rm -T gauge < sample_data/ridge-session.jsonl
```

需要 Python 3.11 标准库。Docker 运行可使用已经准备好的 `python:3.11-slim` 镜像。会话关闭后内存记录结束。

| 命令 `op` | 字段 | 回执 |
|---|---|---|
| `packet` | `station`, `id`, `start`, `end`, `tips` | 成功静默。有冲突的编号返 `error`。 |
| `quote` | `station`, `shift`, `start`, `end` | `quote`, `row`, `evidence` |
| `settle` | `shifts` | 每个班次各一条 `settlement`, `status` |
| `read` | `station`，可选同时指定 `start`, `end` | `station`, `rows`, `tips` |
| `status` | `station` | 该站数据范围、保存包数、入账条数和翻斗数 |
| `trace` | `shift` | 所引用的已归档原始回读及校验结果 |
| `bounds` | `station`, `start`, `end` | 恰好到达所请求两端的仪表回读所报范围 |

完整数据字典见 [接口规格](docs/SPEC.md)。
