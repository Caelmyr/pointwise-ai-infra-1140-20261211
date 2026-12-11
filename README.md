# FilmRack 推理滤片预览台

## 本机验证

项目使用 Python 3.11 标准库。在项目目录运行：

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_*.py' -v
PYTHONPATH=src python3 -m filmrack demo
PYTHONPATH=src python3 -m filmrack bench --count 200 --runs 4
PYTHONPATH=src python3 -m filmrack fuzz --seed 39 --rounds 30
```

已安装 pytest 时另可运行 `PYTHONPATH=src pytest -q`。

端到端复核（CLI 分片/重启、两种挂接策略、双读者保护和 HTTP 拒绝，全部以 `python3 -I` 隔离运行）：

```sh
scripts/verify.sh
```

## 环仓入口

`demo` 在独立内存柜里接收滤片、签出材料、挂到物理环仓并领取实读回执。磁盘例程：

```sh
export PYTHONPATH=src
python3 -m filmrack --db /tmp/preview.sqlite begin '{"capture":"film"}'
python3 -m filmrack --db /tmp/preview.sqlite feed @fixtures/literal-feed.json
python3 -m filmrack --db /tmp/preview.sqlite seal '{"capture":"film"}'
python3 -m filmrack --db /tmp/preview.sqlite publish '{"capture":"film","start":0}'
python3 -m filmrack --db /tmp/preview.sqlite declare @fixtures/preview.json
python3 -m filmrack --db /tmp/preview.sqlite mount '{"tray":"preview","reader":"gpu","capture":"film","start":0}'
python3 -m filmrack --db /tmp/preview.sqlite pull '{"tray":"preview","reader":"gpu","request":"sample","offset":0,"length":3}'
```

`pull-receipt` 在另一个进程里返回原票。`capture-state` 和 `reader-state` 分别返回接收字节游标和实际逻辑读出范围。`docs/SPEC.md` 说明请求字段和二进制格式，`docs/DESIGN.md` 记录存储责任。

```sh
PYTHONPATH=src python3 -m filmrack --db /tmp/preview.sqlite serve --port 23253
curl -s http://127.0.0.1:23253/healthz
curl -s http://127.0.0.1:23253/routes
```

## 可选部署

`docker compose up --build` 启动独立 HTTP 服务，数据落在单一数据卷。
