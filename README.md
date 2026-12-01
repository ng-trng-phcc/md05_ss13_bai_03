# MD05 · SS13 · Bài 03 — Giám sát Linux bằng Node Exporter

**PASS:** metrics Ubuntu host thật đã đối chiếu; Prometheus giữ job `backend` và
thêm job `node`, cả hai **UP**. Exporter chỉ listen private Docker gateway,
không truy cập được qua guest external IP. Bằng chứng và log là kết quả runtime.

## 1. Mục tiêu và hạ tầng tái sử dụng

Application monitoring (Spring Boot/Micrometer) theo dõi JVM, request và nghiệp
vụ. Infrastructure monitoring (Node Exporter) theo dõi CPU, RAM, filesystem,
network, load và boot của hệ điều hành.

**Host được giám sát là Ubuntu VM**, không phải máy openSUSE vật lý:

| Thành phần | Đã xác minh |
|---|---|
| Workstation | openSUSE Tumbleweed + Hyprland; chỉ SSH, browser, VS Code, Kitty, grim |
| VM có sẵn | `rikkei-staging`, running; `staging-server`, Ubuntu 22.04.5 LTS |
| Guest external | `192.168.122.187`, interface `enp1s0` |
| CPU / RAM | 2 vCPU; MemTotal 2058944512 bytes (~1.918 GiB khả dụng cho kernel) |
| Root | `/dev/vda1`, ext4, 20617822208 bytes |
| Docker / Compose | 29.10.1 / v5.8.1 |
| Backend Bài 01 | Java native PID 3674, port 8080, health UP |
| Prometheus có sẵn | `prom/prometheus:v3.16.0`, `ss13-bai01-prometheus` |
| Compose / data cũ | `ss13-bai-01`; volume `ss13-bai-01_prometheus-data` giữ nguyên |

Không dùng source Java mới, không chạy Bài 02/Banking/QuickBite/database. Không
cài Grafana, Alertmanager, cAdvisor hay Node Exporter lên workstation.

## 2. Kiến trúc, phiên bản và cấu hình Docker

```
workstation → SSH tunnel localhost:9090 → guest 127.0.0.1:9090 → Prometheus
  external curl :9100 → TIMEOUT                            bridge 172.18.0.0/16
                                                                  │
                       UFW allow đúng bridge/subnet/destination TCP 9100
                                                                  ↓
                   host.docker.internal = docker0 gateway 172.17.0.1:9100
                                   Node Exporter (host PID/net/UTS)
                                   /host-proc, /host-sys, /host (read-only)
```

Official image: **`quay.io/prometheus/node-exporter:v1.13.1`** (stable release
19-11-2026, không prerelease). Digest đã pull:

```
sha256:011e2d12c5bff759b90804bda642664775d7b4b127bf5148539bb82d3f590bb7
```

Project độc lập **`ss13-node-monitoring`**, container **`ss13-node-exporter`**,
workspace guest `/home/deploy/ss13-bai-03/`. `.env.example` chứa version pinned
và IP private thực tế (không phải credentials):

```dotenv
NODE_EXPORTER_VERSION=v1.13.1
NODE_EXPORTER_BIND_IP=172.17.0.1
```

Các flag procfs/sysfs/rootfs/listen được kiểm chứng qua `--help` của đúng image.
[`docker-compose.yml`](docker-compose.yml):

```yaml
name: ss13-node-monitoring
services:
  node-exporter:
    image: quay.io/prometheus/node-exporter:${NODE_EXPORTER_VERSION:?Set verified version in .env}
    container_name: ss13-node-exporter
    network_mode: host
    pid: host
    uts: host
    restart: unless-stopped
    read_only: true
    cap_drop:
      - ALL
    security_opt:
      - no-new-privileges:true
    command:
      - '--path.procfs=/host-proc'
      - '--path.sysfs=/host-sys'
      - '--path.rootfs=/host'
      - '--web.listen-address=${NODE_EXPORTER_BIND_IP:?Set verified private host-gateway in .env}:9100'
    volumes:
      - '/proc:/host-proc:ro'
      - '/sys:/host-sys:ro'
      - '/:/host:ro,rslave'
```

Không có `ports:` khi host networking. Runtime inspect: user **nobody/65534**,
Privileged=false, không CapAdd, drop ALL, CapEff/CapBnd=0, NoNewPrivs=1. Không
Docker socket và không writable host mount. Endpoint mặc định **TCP 9100, `/metrics`**.

### Vì sao mount và namespace như vậy?

- `/proc`: CPU, bộ nhớ, process và thông tin kernel/system.
- `/sys`: thiết bị, block storage, hardware và network interface.
- `/`: filesystem/mountpoint thật; `--path.rootfs=/host` làm prefix đúng để không
  đo container overlay.
- `ro`: chỉ đọc. `rslave`: mount event từ host có thể truyền vào container,
  không truyền ngược ra host.
- `pid: host`: quan sát host process/mount context; `network_mode: host`: đúng
  network namespace cho interface/counter. Chỉ mount file chưa bảo đảm mọi metric
  đều thuộc host vì một số `/proc` data và syscall phụ thuộc namespace.
- `uts: host`: bổ sung để uname trả **staging-server**, không hostname container.

**Read-only không đồng nghĩa cách ly hoàn toàn:** mount root và chia sẻ namespace
cho phép đọc rộng thông tin host; không đọc được mọi secret do UID/quyền file,
nhưng vẫn là trust boundary đáng cân nhắc. Chỉ dùng image tin cậy, không public
endpoint, không tăng quyền để phục vụ collector optional.

## 3. Prometheus: backup, append, validate và SIGHUP

Runtime config thật (single-file bind mount):
`/home/deploy/ss13-bai-01/prometheus/prometheus.yml` →
`/etc/prometheus/prometheus.yml:ro`.

Đã backup trước thay đổi:
`/home/deploy/ss13-bai-03/backups/prometheus.before-node.20261201T192906Z.yml`.
Chỉ append node job; giữ nguyên global interval **15s**, backend job, container
ID, Compose identity và named data volume. Không sửa Git repo Bài 01.

File cuối được lưu tại [`prometheus.yml`](prometheus.yml):

```yaml
global:
  scrape_interval: 15s

scrape_configs:
  - job_name: 'backend'
    metrics_path: '/actuator/prometheus'
    static_configs:
      - targets: ['host.docker.internal:8080']

  - job_name: 'node'
    metrics_path: '/metrics'
    static_configs:
      - targets: ['host.docker.internal:9100']
```

`promtool check config` **SUCCESS** trước và sau apply. Ghi **in-place**, flush +
fsync để giữ inode của bind-mounted file; gửi **SIGHUP**. API `/status/config`
xác minh cấu hình hiệu lực có cả hai job. Không bật lifecycle/admin HTTP API,
không recreate Prometheus, không xóa data. Script tự restore cấu hình cũ nếu apply
thất bại: [`scripts/extend-prometheus.py`](scripts/extend-prometheus.py).

## 4. So sánh host metrics và kết quả

| Đối chiếu trực tiếp Ubuntu | Exporter | Kết quả |
|---|---|---|
| `nproc` = 2 | CPU labels `0,1` | Khớp |
| MemTotal 2010688 KiB × 1024 | **2058944512 bytes** | Khớp |
| `/dev/vda1`, ext4, size 20617822208 B | root mountpoint `/`, cùng device/type/size | Khớp, không overlay |
| enp1s0, lo, docker0, bridge, veth | Cùng network device labels | Khớp |
| hostname/kernel/machine | staging-server / 5.15.0-204-generic / x86_64 | Khớp |
| `/proc/stat` btime | **1796147980** | Khớp |

Chi tiết, đơn vị, namespace và giới hạn:
[`monitoring/host_metrics_validation.md`](monitoring/host_metrics_validation.md).

| Kiểm thử runtime | Kết quả |
|---|---|
| Raw `/metrics` | 200, `text/plain; version=0.0.4; charset=utf-8; escaping=underscores` |
| Backend target / `up{job="backend"}` | UP, lastError rỗng / **1** |
| Node target / `up{job="node"}` | UP, lastError rỗng / **1** |
| `scrape_samples_scraped{job="node"}` | **633** |
| CPU / RAM / root usage | Snapshot **2.4807% / 31.7479% / 18.9251%** |
| Load1 | **0.02** |
| RX / TX enp1s0 | Snapshot **406.0912 / 16576.1965 B/s** |
| Container restart | HTTP 200; successful scrape timestamp sau StartedAt; backend UP |
| UFW apply lần hai | Skip existing rule, không trùng |
| External curl 192.168.122.187:9100 | Timeout, exit **28**, HTTP **000** |

Các query bắt buộc và output API có tại
[`monitoring/promql_queries.md`](monitoring/promql_queries.md). Window rate **5m**
giữ nguyên; snapshot cuối có 20 samples/CPU. Không tạo stress hoặc fake metrics.
Snapshot UI và API ở thời điểm khác nhau có thể khác giá trị động.

**Giới hạn optional:** 13 collectors báo no-data/0 do VM không có feature/path:
bcachefs, bonding, conntrack, edac, fibrechannel, infiniband, ipvs, kernel_hung,
nfs, nfsd, nvme, tapestats, zfs. Conntrack thiếu `/proc/net/stat/nf_conntrack`;
EDAC không có memory controller. Diskstats cơ bản hoạt động, nhưng udev property
enrichment tắt do thiếu `/run/udev/data` trong container. Không thêm capability
hay writable mount. Mọi collector CPU/RAM/filesystem/network bắt buộc đều thành công.

## 5. Bảo mật mạng và persistence

Discovery: gateway **172.17.0.1**, Prometheus bridge **br-1e9480ef8703**,
subnet **172.18.0.0/16**, guest external **enp1s0**. Exporter host socket chỉ
listen **172.17.0.1:9100**, không `0.0.0.0`, external IP hay IPv6 wildcard.

UFW ban đầu chặn INPUT từ bridge → exporter (wget timeout). Rule duy nhất thêm:

```bash
sudo ufw allow in on br-1e9480ef8703 from 172.18.0.0/16 \
  to 172.17.0.1 port 9100 proto tcp comment 'ss13-bai03-node-scrape'
```

Không `ufw allow 9100/tcp` toàn cục, không thêm IPv6 allowance, không sửa
`SS10_UFW_DOCKER`. Đây là host INPUT, không phải Docker published-port FORWARD.
UFW lưu rule trong `user.rules`; SSH 22 và backend 8080 giữ nguyên. Root SSH login
và password authentication vẫn **no**. Prometheus chỉ publish guest loopback
9090 và truy cập qua SSH tunnel hiện hữu.

Curl từ workstation tới **external guest IP** timeout: chứng minh không lấy được
metrics qua interface ngoài. Không suy diễn thành connection refused hoặc tuyên
bố riêng UFW là nguyên nhân duy nhất: private binding không có listener ngoài,
và UFW cũng không allow đường đó. Internal Prometheus vẫn scrape thành công.

Public Node Exporter có thể lộ kernel, thiết bị, filesystem, network topology,
tài nguyên và tạo thêm bề mặt reconnaissance/DoS. Production nên dùng private
network/VPN, allowlist, TLS và authentication thích hợp. Không thêm auth stack
không cần thiết trong lab này.

`unless-stopped` và restart container đã test; **full VM reboot chưa test**.
UFW rule tồn tại bền nhưng phụ thuộc bridge/subnet/gateway cũ. Nếu recreate network,
rediscover, cập nhật rule hẹp và xóa rule cũ cụ thể. Không restart VM/daemon chỉ để demo.

## 6. Chạy, dừng và recovery

```bash
# HOST — triển khai lần đầu (review IP trong .env.example trước)
ssh rikkei-deploy 'mkdir -p /home/deploy/ss13-bai-03/{scripts,backups}'
scp docker-compose.yml .env.example rikkei-deploy:/home/deploy/ss13-bai-03/
scp scripts/*.sh scripts/*.py rikkei-deploy:/home/deploy/ss13-bai-03/scripts/
ssh rikkei-deploy 'cd /home/deploy/ss13-bai-03 && cp .env.example .env && docker compose config -q && docker compose up -d'
# HOST → admin guest: script rediscover bridge/subnet, idempotent UFW rule
ssh rikkei-staging 'sudo /home/deploy/ss13-bai-03/scripts/firewall.sh apply'
# Append chỉ một lần, sau backup/validation; từ chối duplicate node job
ssh rikkei-deploy 'python3 /home/deploy/ss13-bai-03/scripts/extend-prometheus.py'

# HOST — điều khiển độc lập Node Exporter, không ảnh hưởng Prometheus/backend
ssh rikkei-deploy 'cd /home/deploy/ss13-bai-03 && docker compose up -d'
ssh rikkei-deploy 'cd /home/deploy/ss13-bai-03 && docker compose stop node-exporter'
ssh rikkei-deploy 'cd /home/deploy/ss13-bai-03 && docker compose start node-exporter'
ssh rikkei-deploy 'cd /home/deploy/ss13-bai-03 && docker compose restart node-exporter'
ssh rikkei-deploy /home/deploy/ss13-bai-03/scripts/verify.sh

# HOST — mở tunnel nếu 9090 đang trống; không mở tunnel thứ hai khi đang có
ssh -N -o ExitOnForwardFailure=yes \
  -L 127.0.0.1:9090:127.0.0.1:9090 rikkei-deploy
# http://localhost:9090/targets
```

**Recovery cấu hình trước node (không cần chạy trong trạng thái hiện tại):**

```bash
ssh rikkei-deploy 'python3 /home/deploy/ss13-bai-03/scripts/restore-prometheus.py /home/deploy/ss13-bai-03/backups/prometheus.before-node.20261201T192906Z.yml'
```

Script validate backup, lưu cấu hình hiện tại thành backup mới, ghi in-place và
SIGHUP, xác minh backend UP. Không `down -v`, không thay named volume. Muốn phục hồi
node sau recovery: chạy `extend-prometheus.py` rồi `verify.sh`. Khi ngừng dùng hẳn
exporter, xóa **chỉ rule riêng** bằng `firewall.sh remove`; không cần làm ở trạng
thái cuối vì exporter được yêu cầu để chạy cho bài tiếp theo.

Recovery script đã được kiểm tra cú pháp; không thực thi rollback chỉ để demo,
nhằm giữ job node và lịch sử scrape chạy liên tục ở trạng thái bàn giao.

## 7. Bằng chứng thật

Workspace Hyprland **8**, VS Code / Kitty / Firefox + **grim**; không chỉnh sửa
ảnh hoặc chụp agent/credentials. Cả 9 PNG 2560×1440 được giải mã verify và đọc lại.

![Compose](homework/session_13/exercise_03/01_node_exporter_compose.png)
![Running exporter](homework/session_13/exercise_03/02_node_exporter_running.png)
![Prometheus config](homework/session_13/exercise_03/03_prometheus_node_job.png)
![Both targets UP](homework/session_13/exercise_03/04_prometheus_targets_up.png)
![CPU query](homework/session_13/exercise_03/05_cpu_metrics.png)
![RAM query](homework/session_13/exercise_03/06_memory_metrics.png)
![Root disk query](homework/session_13/exercise_03/07_disk_metrics.png)
![Guest comparisons](homework/session_13/exercise_03/08_host_metrics_comparison.png)
![External access blocked](homework/session_13/exercise_03/09_port_9100_blocked.png)

Hash: [`SHA256SUMS`](homework/session_13/exercise_03/SHA256SUMS).
Lệnh thực thi theo thời gian, phân biệt HOST/GUEST/CONTAINER:
[`linux_commands.txt`](homework/session_13/exercise_03/linux_commands.txt).

## 8. Tài liệu chính thức đã đối chiếu

- <https://github.com/prometheus/node_exporter>
- <https://prometheus.io/docs/guides/node-exporter/>
- <https://prometheus.io/docs/operating/security/>
- <https://github.com/prometheus/node_exporter/releases/tag/v1.13.1>

**Trạng thái bàn giao:** VM, backend Bài 01, Prometheus và Node Exporter đang chạy;
hai jobs UP, historical volume giữ nguyên, firewall/SSH baseline giữ nguyên ngoài
rule INPUT nội bộ đã mô tả. Không có manual action để hoàn tất bài; giới hạn
optional collectors và full-reboot test được ghi rõ ở trên.
