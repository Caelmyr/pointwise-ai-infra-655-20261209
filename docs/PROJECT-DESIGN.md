# 工程模块

## 功能模块

| 编号 | 模块 | 独立责任 | 核心文件 | 单元测试 |
|---|---|---|---|---|
| M1 | 流协议 | 读取字节与验证命令对象 | `rainledger/transport/commands.py` `rainledger/transport/frames.py` `rainledger/transport/json_record.py` | `tests/test_transport.py` |
| M2 | 回读计量 | 保存仪表事实和确定交班证据 | `rainledger/telemetry/packets.py` `rainledger/telemetry/coverage.py` `rainledger/telemetry/totals.py` | `tests/test_telemetry.py` |
| M3 | 交班单 | 开单、查询待处理单和核档案证据 | `rainledger/handover/tickets.py` `rainledger/handover/service.py` `rainledger/handover/audit.py` | `tests/test_handover.py` |
| M4 | 账本 | 登记、查找与汇总已发生的交班 | `rainledger/archive/book.py` `rainledger/archive/records.py` | `tests/test_archive.py` |

会话调度器通过各模块的公开入口传递命令和回执。模块可从独立数据或测试替身启动。

## 边界用例

| 编号 | 场景 | 处理位置 | 脚本 |
|---|---|---|---|
| TRAP-55 | 令牌分块不改变回执 | `rainledger/transport/frames.py` | `tests/test_session.py::TestSessionTests::test_interface_read_block_option_preserves_byte_identical_results` |
| TRAP-56 | 流首 BOM 与中文按字节抵达 | `rainledger/transport/frames.py` | `tests/test_transport.py::TestFramingTests::test_bom_and_unicode_arrive_one_byte_at_a_time` |
| TRAP-57 | 同一成功请求跨操作重试 | `rainledger/session.py` | `tests/test_session.py::TestSessionTests::test_replay_and_trace_keep_archive_immutable` |
| TRAP-58 | 满帧、超长帧与后继正常帧 | `rainledger/transport/frames.py` | `tests/test_transport.py::TestFramingTests::test_exact_body_length_and_overflow_use_same_resync` |
| TRAP-23 | 相接班次单独记账及范围读回 | `rainledger/archive/book.py` | `tests/test_archive.py::TestArchiveTests::test_touching_windows_filter_independently` |
