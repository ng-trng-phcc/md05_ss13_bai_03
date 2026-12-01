# Xác minh host thật: Ubuntu VM, không phải workstation openSUSE

Đối tượng: VM **rikkei-staging**, hostname **staging-server**, Ubuntu 22.04.5,
kernel **5.15.0-204-generic**, external IP **192.168.122.187**.
Workstation openSUSE chỉ dùng SSH/browser/VS Code/Kitty/grim.

Lệnh tự kiểm tra trên guest: `scripts/host-compare.py`; output thật tại
[`docs/host-comparison.txt`](../docs/host-comparison.txt) và
[`docs/restart-test.txt`](../docs/restart-test.txt).

| Hạng mục | Ubuntu đo trực tiếp | Node Exporter | Kết quả |
|---|---|---|---|
| CPU | `nproc` = 2 | cpu labels `0`, `1` trong `node_cpu_seconds_total` | Khớp |
| RAM | `/proc/meminfo`: MemTotal = **2010688 kB** | `node_memory_MemTotal_bytes` = **2058944512** | Khớp sau ×1024 |
| Root FS | `df -B1 /`: `/dev/vda1`, **20617822208** bytes; `df -T`: ext4 | mountpoint `/`, device `/dev/vda1`, fstype ext4, size **20617822208** | Khớp, không overlay |
| Network | `ip -br link`: lo, enp1s0, docker0, br-1e9480ef8703, veth6517da9 | Cùng các nhãn device của receive/transmit | Khớp |
| Identity | `hostname` = staging-server; `uname -r` = 5.15.0-204-generic; x86_64 | `node_uname_info`: cùng hostname/release/machine | Khớp nhờ `uts: host` |
| Boot | `/proc/stat`: btime **1796147980** | `node_boot_time_seconds` = **1796147980** | Khớp |

Linux ghi kB trong meminfo nhưng đơn vị thực tế là KiB: **2010688 × 1024 =
2058944512 bytes**. Không so trực tiếp với "2 GB RAM" khai báo VM; kernel có
reserved memory. Root ext4 cũng không bằng chính xác 20 GiB virtual disk vì có
partition/filesystem metadata. Available RAM/disk, load và counters thay đổi theo
thời gian; không yêu cầu hai snapshot động phải bằng nhau từng byte.

## Namespaces và read-only mounts đã kiểm tra runtime

- Image user `nobody`, UID/GID **65534**.
- Network=`host`, PID=`host`, UTS=`host`; namespace inode host/init và exporter
  khớp: net `4026531840`, pid `4026531836`, uts `4026531838`.
- `/proc` → `/host-proc:ro`, `/sys` → `/host-sys:ro`, `/` → `/host:ro,rslave`.
- Docker inspect: tất cả `RW=false`; root bind propagation=`rslave`.
- `Privileged=false`, CapAdd=null, CapDrop=ALL, CapEff/CapBnd=0,
  `NoNewPrivs=1`, container root filesystem read-only.
- `uts: host` là bổ sung tối thiểu để uname trả đúng hostname; nếu chỉ mount
  filesystem mà không chia sẻ UTS/network, một số metric sẽ thuộc container.

## Giới hạn collector (không che giấu)

Các collector bắt buộc CPU/meminfo/filesystem/netdev/stat/uname đều success=1;
timex cũng success=1, không cần thêm `SYS_TIME`.

Các collector optional báo success=0 ở môi trường này:

- **bcachefs, bonding, fibrechannel, infiniband, ipvs, kernel_hung, nfs, nfsd,
  nvme, tapestats, zfs**: các procfs/sysfs path tương ứng không tồn tại trên VM.
- **edac**: có thư mục EDAC nhưng không có memory controller `mc[0-9]*`.
- **conntrack**: count/max đọc được, nhưng `/proc/net/stat/nf_conntrack` không
  tồn tại; vì thế collector không hoàn thành tất cả thống kê. Không đổi kernel
  module, quyền hoặc namespace để "làm đẹp" trạng thái.
- Log diskstats: thiếu `/run/udev/data` trong container nên tắt **udev device
  property enrichment**. Diskstats cơ bản vẫn success=1. Không thêm writable
  mount hoặc capabilities để giải quyết dữ liệu optional này.

Node Exporter 1.13.1 cố ý ghi success=0 khi collector không có dữ liệu; đây không
phải toàn bộ scrape thất bại. Target vẫn UP với 633 samples thật. Chứng cứ path
và collector tại `docs/collector-diagnostics.txt`, `docs/optional-paths.txt`.

## Security và restart

- Chỉ listen **172.17.0.1:9100**, không `0.0.0.0`, không IPv6 wildcard.
- Prometheus bridge `172.18.0.0/16` → host INPUT cần UFW rule riêng. Rule chỉ
  interface **br-1e9480ef8703**, source subnet đó, destination **172.17.0.1**,
  port **9100/tcp**. Lưu bền bởi UFW; chạy script lần hai báo skip, không trùng.
- Curl từ workstation tới **192.168.122.187:9100** timeout sau 5 giây, exit **28**,
  HTTP **000**. Không tuyên bố connection refused hoặc quy toàn bộ cho UFW:
  socket chỉ bind private gateway và firewall cũng không allow đường external.
- Restart riêng container đã kiểm tra: HTTP 200, **lần scrape thành công có
  timestamp sau StartedAt mới**, backend vẫn UP, restart policy unless-stopped.
- Không reboot VM/daemon. Full reboot chưa được test; cần Docker chạy, docker0
  giữ gateway, bridge Prometheus giữ tên/subnet và UFW được enable. Nếu recreate
  network sinh bridge khác, chạy lại `scripts/firewall.sh apply` sau kiểm tra và
  xóa rule cũ cụ thể; không mở rộng thành allow 9100 toàn cục.
