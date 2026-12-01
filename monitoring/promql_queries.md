# PromQL hạ tầng — đã kiểm thử bằng HTTP API và Prometheus UI

Instance: `host.docker.internal:9100`, job: `node`. Số liệu là snapshot thật,
không phải ngưỡng/hằng số cấu hình. Kết quả JSON: [`docs/promql-results.txt`](../docs/promql-results.txt).
Chạy lại trên guest: `python3 /home/deploy/ss13-bai-03/scripts/query-metrics.py`.

## CPU sử dụng (%)

```promql
100 * (
  1 - avg by (instance) (
    rate(node_cpu_seconds_total{job="node",mode="idle"}[5m])
  )
)
```

Snapshot: **2.4807%**. Hai CPU `0,1`; `count_over_time(...[5m])` = **20** cho
mỗi CPU ở lần ghi cuối. Giữ nguyên window **5m**, không cần rút ngắn. Query chạy
khi đã có nhiều lần scrape thật; không tạo CPU stress. Các giá trị sẽ thay đổi.

## RAM sử dụng (%)

```promql
100 * (
  1 -
  node_memory_MemAvailable_bytes{job="node"}
  /
  node_memory_MemTotal_bytes{job="node"}
)
```

Snapshot: **31.7479%**. Dùng MemAvailable, không nhầm cache với bộ nhớ đã hết.

## Root filesystem sử dụng (%)

```promql
100 * (
  1 -
  node_filesystem_avail_bytes{job="node",mountpoint="/"}
  /
  node_filesystem_size_bytes{job="node",mountpoint="/"}
)
```

Snapshot: **18.9251%** trên `/dev/vda1`, `ext4`. `avail` là dung lượng khả dụng
cho non-root, nên phép tính có tính đến reserved blocks. Không nhất thiết bằng
`Used / Size` của df; đối chiếu đúng cột Available.

## System load

```promql
node_load1{job="node"}
```

Snapshot: **0.02** (load average một phút, không phải phần trăm CPU).

## Network receive / transmit (bytes mỗi giây)

```promql
rate(node_network_receive_bytes_total{job="node",device!="lo"}[5m])
```

```promql
rate(node_network_transmit_bytes_total{job="node",device!="lo"}[5m])
```

Snapshot `enp1s0`: RX **406.0912 B/s**, TX **16576.1965 B/s**. Bridge/veth cũng
được trả về; không cộng tất cả interface để tránh đếm trùng lưu lượng forwarding.
`docker0` không có lưu lượng có thể trả 0 — không phải lỗi collector.

## Tình trạng scrape

```promql
up{job="node"}
up{job="backend"}
scrape_samples_scraped{job="node"}
node_scrape_collector_success{job="node"}
```

`up` của cả hai job = **1**, node samples = **633**. `up=1` chứng minh scrape
HTTP thành công nhưng không tự động chứng minh mọi optional collector có dữ liệu;
cần xem thêm `node_scrape_collector_success` và giới hạn trong host validation.
