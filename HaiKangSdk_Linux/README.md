# HaiKangSdk

使用 Python 从海康机器人工业相机（如 **MV-CS200-10GC**）取图的最小示例项目，支持 **Linux** 和 **Windows**。

## 前置条件

1. 安装 [海康机器人 MVS 客户端](https://www.hikrobotics.com/cn/machinevision/service/download?module=0)
2. 用 MVS 客户端确认相机在线（GigE 需网卡与相机同网段）
3. 运行 Python 前**关闭 MVS 客户端**（相机同一时刻只能被一个程序独占）

## SDK 路径

本项目不会自带 `MvImport`，需要从 MVS 安装目录获取：

| 系统 | 常见路径 |
|------|----------|
| Linux | `/opt/MVS/Samples/64/Python/MvImport` |
| Windows | `C:\Program Files (x86)\MVS\Development\Samples\Python\MvImport` |

可选方式（优先级从高到低）：

1. **项目配置文件（推荐）** — 复制 `mvs_config.example.json` 为 `mvs_config.json`，填入本机 MVS 路径，程序启动时自动加载
2. 把 `MvImport` 文件夹复制到本项目根目录
3. 设置环境变量（会覆盖配置文件中的同名字段）

```bash
# Linux（注意 MVCAM_COMMON_RUNENV 见下文说明）
export MVS_MVIMPORT_PATH=/opt/MVS/Samples/64/Python/MvImport
export MVCAM_COMMON_RUNENV=/opt/MVS/lib
export LD_LIBRARY_PATH=/opt/MVS/lib/64:$LD_LIBRARY_PATH

# Windows PowerShell
$env:MVS_MVIMPORT_PATH="C:\Program Files (x86)\MVS\Development\Samples\Python\MvImport"
$env:MVCAM_COMMON_RUNENV="C:\Program Files (x86)\MVS"
```

### Linux：`MVCAM_COMMON_RUNENV` 路径说明

官方 `MvImport/MvCameraControl_class.py` 在 import 时会拼接：

```text
$MVCAM_COMMON_RUNENV/64/libMvCameraControl.so
```

常见 Linux 安装下，`.so` 实际位于 `/opt/MVS/lib/64/libMvCameraControl.so`，因此应设置：

```bash
export MVCAM_COMMON_RUNENV=/opt/MVS/lib
```

**不要**写成 `/opt/MVS`（会去找不存在的 `/opt/MVS/64/libMvCameraControl.so`）。

若未设置该变量，`sdk_loader.py` 会在 import 前自动检测：依次尝试 `mvs_config.json` 中的 `runtime_root`、`runtime_root/lib`，以及 `/opt/MVS/lib`、`/opt/MVS`，找到库后自动写入 `MVCAM_COMMON_RUNENV`。

未设置且自动检测失败时，会报错：

```text
TypeError: unsupported operand type(s) for +: 'NoneType' and 'str'
```

## 配置文件 `mvs_config.json`

复制 `mvs_config.example.json` 为 `mvs_config.json` 后按需修改。完整示例：

```json
{
  "mvimport_path": "D:/software/MVS/Development/Samples/Python/MvImport",
  "runtime_root": "D:/software/MVS",
  "camera_ip": "",
  "net_export_ip": "",
  "enum_timeout_ms": "1000",
  "gige_packet_delay": "3000",
  "gige_stagger_delay": "1500",
  "gige_image_node_num": "5",
  "gige_warmup_frames": "0"
}
```

### 参数说明

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `mvimport_path` | — | MVS Python SDK 中 `MvImport` 目录的绝对路径 |
| `runtime_root` | — | MVS 安装根目录（如 Linux `/opt/MVS`）。`sdk_loader.py` 会据此自动设置 `MVCAM_COMMON_RUNENV`（优先尝试 `runtime_root/lib`） |
| `camera_ip` | — | **单相机** GigE IP 直连时的相机 IP；多相机模式（`capture_multi.py` 按 index/serial 选择）下**不会**自动套用 |
| `net_export_ip` | — | **单相机** IP 直连时 PC 网卡 IP（与相机同网段）；在 MVS 设备列表中可见 |
| `enum_timeout_ms` | `1000` | GigE 设备枚举超时（毫秒）。网络较慢或相机较多时可适当增大 |
| `gige_packet_delay` | `2000` | 对应相机参数 **`GevSCPD`**（包间隔延迟）。数值越大，发包越稀疏，可减轻多相机共用 1Gbps 网口时的丢包/花屏 |
| `gige_stagger_delay` | `1000` | 多相机时，在 `gige_packet_delay` 基础上每台相机额外增加的包间隔。第 N 台实际为 `gige_packet_delay + N × gige_stagger_delay`，错开多路发包时间 |
| `gige_image_node_num` | `5` | SDK 内部图像缓存节点数（`MV_CC_SetImageNodeNum`），开流前设置。适当增大可吸收网络抖动 |
| `gige_warmup_frames` | `0` | 开流后丢弃的预热帧数。**默认 0（不丢弃）**。若开流后首帧不稳定可设为 `2` |

### 单相机 IP 直连

GigE 相机若自动枚举不到，可在 `mvs_config.json` 中配置（仅影响 `capture.py` 等单相机场景）：

```json
{
  "camera_ip": "169.254.2.210",
  "net_export_ip": "169.254.2.209"
}
```

或命令行：

```powershell
python capture.py --camera-ip 169.254.2.210 --net-export-ip 169.254.2.209
```

`camera_ip` 是相机 IP，`net_export_ip` 是连接相机的那块 PC 网卡 IP。

## 安装依赖

```bash
cd HaiKangSdk
sudo apt install python3-venv python3-full
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Docker Compose（Linux）

适用于 **Linux 宿主机**（含 WSL2）已安装 MVS、且 MVS 位于 `/opt/MVS` 的场景。容器会挂载宿主机 MVS、使用主机网络（GigE 相机需要），并常驻运行以便调试。

### 安装 Docker

本项目需要 **Docker Engine** 与 **Compose 插件**（`docker compose`，不是旧版 `docker-compose` 独立命令）。推荐在 **WSL2 Ubuntu** 或原生 Linux 上安装。

#### WSL2（Windows 推荐）

1. 启用 WSL2 并安装 Ubuntu（PowerShell 管理员）：

```powershell
wsl --install -d Ubuntu
```

2. 进入 WSL，安装 Docker（Ubuntu 官方源）：

```bash
# 更新包索引
sudo apt-get update

# 安装依赖
sudo apt-get install -y ca-certificates curl gnupg

# 添加 Docker 官方 GPG 密钥
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg

# 添加 Docker apt 源（WSL Ubuntu 一般为 ubuntu）
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

# 安装 Docker Engine + Compose 插件
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

3. 将当前用户加入 `docker` 组（免 `sudo`）：

```bash
sudo usermod -aG docker $USER
# 重新登录 WSL 后生效：Windows 终端执行 wsl --shutdown，再重新打开 Ubuntu
```

4. 验证安装：

```bash
docker --version
docker compose version
docker run --rm hello-world
```

> **说明**：GigE 相机需要 `network_mode: host`，请在 **WSL2 内直接安装 Docker**，不要使用 Docker Desktop 的 Windows 容器模式。若已装 Docker Desktop，可在设置中启用 **WSL integration**，但 GigE 取流仍建议在 WSL2 Linux 内运行 `docker compose`。

#### 原生 Linux（Ubuntu / Debian）

与 WSL2 步骤相同，参考 [Docker 官方文档](https://docs.docker.com/engine/install/ubuntu/)。安装后同样执行用户组与验证步骤。

#### 安装脚本（快捷方式，可选）

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
# 重新登录后验证
docker compose version
```

#### 修复 Docker 源 GPG 错误（可选）

若 `apt update` 报 `NO_PUBKEY 7EA0A9C3F273FCD8` 或 “没有数字签名”，说明 Docker 源缺少 GPG 公钥（常见于通过 GUI 添加源）：

```bash
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo rm -f /etc/apt/sources.list.d/archive_uri-https_download_docker_com_linux_ubuntu-*.list
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu noble stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list
sudo apt update
```

### 配置 Docker 国内镜像加速

国内访问 Docker Hub 较慢，可通过 **镜像加速器** 加速 `docker pull` 与 `docker compose build` 时的基础镜像下载。

> **说明**：此处配置的是 **容器镜像拉取加速**（`/etc/docker/daemon.json`），与上文 **Docker APT 安装源**（`/etc/apt/sources.list.d/docker.list`）不是同一回事。

#### 方式一：项目脚本（推荐）

项目根目录提供 `setup-docker-mirror.sh`，一键写入常用国内镜像站并重启 Docker：

```bash
cd HaiKangSdk_Linux
sudo bash setup-docker-mirror.sh
```

默认配置的镜像站：

| 镜像站 | 地址 |
|--------|------|
| DaoCloud | `https://docker.m.daocloud.io` |
| 1ms.run | `https://docker.1ms.run` |

验证是否生效：

```bash
docker info | grep -A5 "Registry Mirrors"
docker pull python:3.11-slim
```

#### 方式二：手动配置

编辑或创建 `/etc/docker/daemon.json`：

```json
{
  "registry-mirrors": [
    "https://docker.m.daocloud.io",
    "https://docker.1ms.run"
  ]
}
```

然后重启 Docker：

```bash
sudo systemctl daemon-reload
sudo systemctl restart docker
```

WSL2 若无 `systemctl`，可执行 `wsl --shutdown` 后重新进入 WSL，或手动重启 Docker 服务。

#### 与 NVIDIA 运行时配置合并

若已执行 `nvidia-ctk runtime configure --runtime=docker`，`/etc/docker/daemon.json` 中可能已有 `runtimes` 字段。**不要直接覆盖整个文件**，需合并 `registry-mirrors`，例如：

```json
{
  "registry-mirrors": [
    "https://docker.m.daocloud.io",
    "https://docker.1ms.run"
  ],
  "runtimes": {
    "nvidia": {
      "args": [],
      "path": "nvidia-container-runtime"
    }
  }
}
```

修改后同样执行 `sudo systemctl restart docker`。

#### Dockerfile 基础镜像加速

`registry-mirrors` 对 `docker pull` 生效，但 `docker build` 有时仍较慢。本项目 `Dockerfile` 已在 `FROM` 中使用镜像站前缀：

```dockerfile
FROM docker.1ms.run/python:3.11-slim
```

等价于从 `docker.1ms.run` 拉取官方 `python:3.11-slim`。若需更换镜像站，修改该行即可，例如：

```dockerfile
FROM docker.m.daocloud.io/library/python:3.11-slim
```

> 第三方镜像站可能不稳定或停止服务，若拉取失败可换用其他镜像站，或临时改回 `FROM python:3.11-slim` 并依赖 `registry-mirrors`。

### 安装 NVIDIA Container Toolkit（GPU 容器 / nvidia-docker）

旧版 **`nvidia-docker2` 已弃用**，现用 **[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)**（包名 `nvidia-container-toolkit`）。安装后容器可通过 `--gpus all` 使用宿主机 GPU。

> **前置**：宿主机必须先装好 **NVIDIA 驱动**，且 `nvidia-smi` 能正常输出。WSL2 需在 Windows 侧安装 [NVIDIA WSL 驱动](https://developer.nvidia.com/cuda/wsl)，再在 WSL 内验证 `nvidia-smi`。请使用 **APT 版 Docker Engine**（上文步骤），不要用 Snap 版 Docker。

#### Ubuntu / WSL2 安装步骤

```bash
# 1. 添加 NVIDIA Container Toolkit 源
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | \
  sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list

# 2. 安装
sudo apt-get update
sudo apt-get install -y nvidia-container-toolkit

# 3. 配置 Docker 使用 NVIDIA 运行时并重启
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
```

WSL2 若无 `systemctl`，可手动重启 Docker 守护进程，或在 Windows 终端执行 `wsl --shutdown` 后重新进入 WSL。

#### 验证 GPU 容器

```bash
# 应能看到 GPU 型号与驱动版本
docker run --rm --gpus all nvidia/cuda:12.6.0-base-ubuntu24.04 nvidia-smi
```

若失败，检查 `docker info | grep -i nvidia` 是否包含 `nvidia` 运行时。

#### 在 Docker Compose 中启用 GPU（可选）

本项目取图默认不依赖 GPU；若容器内还需跑 CUDA 推理，可在 `docker-compose.yml` 对应服务下增加：

```yaml
services:
  haikang:
    gpus: all
    environment:
      NVIDIA_VISIBLE_DEVICES: all
```

然后重新构建并启动：

```bash
docker compose up -d --build
docker compose exec haikang nvidia-smi   # 在容器内验证（需基础镜像或运行时带 nvidia-smi）
```

> 当前 `Dockerfile` 基于 `python:3.11-slim`，不含 CUDA。仅挂载 GPU 不会自动提供 CUDA 库；需要 GPU 计算时请改用 `nvidia/cuda:*` 基础镜像，或在镜像内安装对应 CUDA 运行时。

### 前置条件

1. 宿主机已安装 [MVS 客户端](https://www.hikrobotics.com/cn/machinevision/service/download?module=0)，且路径为 `/opt/MVS`
2. 已按上文完成 **Docker** 与 **Compose 插件** 安装，且 `docker compose version` 可正常输出
3. 运行前**关闭 MVS 客户端**（相机同一时刻只能被一个程序独占）
4. `mvs_config.json` 中路径建议使用容器内路径，例如：

```json
{
  "mvimport_path": "/opt/MVS/Samples/64/Python/MvImport",
  "runtime_root": "/opt/MVS"
}
```

### 配置说明

`docker-compose.yml` 主要设置：

| 项 | 说明 |
|----|------|
| `network_mode: host` | 使用宿主机网络，GigE 相机枚举与取流需要 |
| `/opt/MVS:/opt/MVS:ro` | 只读挂载宿主机 MVS SDK |
| `.:/app` | 挂载项目代码，修改后容器内即时生效 |
| `./output:/app/output` | 挂载输出目录，图片保存到宿主机 |
| `MVS_MVIMPORT_PATH` | 默认 `/opt/MVS/Samples/64/Python/MvImport` |
| `MVCAM_COMMON_RUNENV` | 默认 `/opt/MVS/lib`（见上文路径说明） |
| `LD_LIBRARY_PATH` | 默认 `/opt/MVS/lib/64` |
| `command: sleep infinity` | 容器常驻，方便 `exec` 进入调试 |

宿主机 MVS 路径非 `/opt/MVS` 时，启动前可覆盖环境变量：

```bash
export MVS_MVIMPORT_PATH=/your/path/Samples/64/Python/MvImport
export MVCAM_COMMON_RUNENV=/your/path/lib
export LD_LIBRARY_PATH=/your/path/lib/64
```

同时需修改 `docker-compose.yml` 中的 volume 挂载路径。

### 启动与停止

```bash
cd HaiKangSdk_Linux

# 构建并后台启动（容器名 haikang-sdk，启动后保持运行）
docker compose up -d --build

# 查看状态
docker compose ps

# 查看日志
docker compose logs -f

# 停止并删除容器
docker compose down
```

### 进入容器调试

```bash
# 进入已运行的容器
docker compose exec haikang bash

# 在容器内执行（也可不进入 shell，直接 exec）
docker compose exec haikang python capture.py --list
docker compose exec haikang python capture.py
docker compose exec haikang python capture_multi.py --all --batch-size 3 --count 1
```

### 一次性运行（不常驻）

若只需临时跑一条命令、不需要保持容器运行：

```bash
docker compose run --rm haikang python capture.py --list
```

### 常见问题

- **`container is not running`**：`docker compose exec` 只能进入**正在运行**的容器。请先执行 `docker compose up -d`，确认 `docker compose ps` 状态为 `Up`。
- **枚举不到相机**：确认 MVS 客户端已关闭；确认宿主机 `/opt/MVS` 已正确挂载（`docker compose exec haikang ls /opt/MVS`）；GigE 需 `network_mode: host`（已默认配置）。
- **Windows 原生 Docker**：`network_mode: host` 在 Docker Desktop for Windows 上不支持，GigE 相机请在 **WSL2 / Linux** 宿主机上使用本方式。

## 用法 — 单相机 `capture.py`

### 列出相机

```bash
python capture.py --list
```

### 拍一张图

```bash
python capture.py
```

默认保存到 `output/capture_*.jpg`。

### 连续拍多张

```bash
python capture.py --count 10 --interval 0.5 --output ./output
```

### 设置曝光 / 预览 / 指定序号

```bash
python capture.py --exposure 20000          # 微秒
python capture.py --preview                 # 按 q 退出
python capture.py --device-index 1
python capture.py --timeout 10000           # 取图超时（毫秒）
```

## 用法 — 多相机 `capture_multi.py`

多台 GigE 相机通过交换机接到 PC 同一张网卡时，使用 `capture_multi.py`。

### 行为概要

| 特性 | 说明 |
|------|------|
| 默认抓图轮数 | `--count` 默认 **100**，结束时输出耗时统计 |
| 输出目录 | 按相机 **IP** 分子目录，如 `output/192.168.1.6/` |
| 连接方式 | 多相机自动使用 **GigE IP 直连**（每台相机 IP + 共用 `net_export`） |
| 默认拉流 | **软触发串行**（默认 `--software-trigger`），5 台开流不关流 |
| 分组并行 | `--grab-parallel 2`：5 台全程开流，每轮 **2+2+1** 组内并行抓 |
| 分批连接 | `--batch-size` 每轮分批 open/close（与 `--grab-parallel` 互斥） |
| 调试信息 | 启动时打印每台相机的 IP、子网、网关、net export；失败时输出 MVS 错误码中文说明 |
| 坏帧重试 | 检测到 `MV_E_ABNORMAL_IMAGE` 时自动丢弃并重试（最多 5 次） |

### 列出所有相机（含详细网络信息）

```bash
python capture_multi.py --list
```

### 推荐命令（5 台相机示例）

```bash
# 5 台全程开流 + 软触发 + 每轮 2+2+1 分组并行（单 1Gbps 推荐）
python capture_multi.py --all --grab-parallel 2 --count 20

# 5 台全程开流 + 软触发 + 逐台串行（最稳，略慢）
python capture_multi.py --all --count 20

# 5 台分批 open/close（旧模式，每轮重新连接）
python capture_multi.py --all --batch-size 2 --parallel-grab --count 20

# 指定序列号（比 index 更稳定）
python capture_multi.py --serials SN1,SN2,SN3,SN4,SN5 --grab-parallel 2

# 仅抓 1 轮测试
python capture_multi.py --all --grab-parallel 2 --count 1

# 多路预览
python capture_multi.py --all --preview
```

### `capture_multi.py` 命令行参数

| 参数 | 默认 | 说明 |
|------|------|------|
| `--all` | — | 使用启动时枚举到的全部相机 |
| `--indices` | — | 逗号分隔的枚举序号（**启动时快照**，与 `--list` 当次顺序一致） |
| `--serials` | — | 逗号分隔的序列号（**推荐**，不受枚举顺序影响） |
| `--count` | `100` | 抓图轮数（每轮每台相机各 1 帧） |
| `--interval` | `0` | 轮与轮之间的等待秒数 |
| `--batch-size` | `0`（全部） | 每轮分批 open/close；与 `--grab-parallel` 互斥 |
| `--grab-parallel` | `0`（关闭） | 全部相机一次 open 并常开流；每轮按 N 台分组、组内并行抓（如 5 台 + `2` → 2+2+1） |
| `--parallel-grab` | 关闭 | 每轮 **全部** 相机同时拉流（易花屏；与 `--grab-parallel` 互斥） |
| `--software-trigger` | 开启 | 软触发单帧；`--grab-parallel` 下默认仍开启，同组最多 N 路传图 |
| `--open-delay` | `0.1` | 逐台打开相机之间的间隔（秒） |
| `--timeout` | `5000` | 单帧取图超时（毫秒） |
| `--exposure` | — | 曝光时间（微秒），应用于全部相机 |
| `--rgb8` | — | 请求相机输出 RGB8 |
| `--output` | `./output` | 输出根目录 |
| `--verbose` | — | 输出 DEBUG 日志（含 GevSCPD 设置等） |

### 抓图模式对比

| 模式 | 命令示例 | 5 台是否常开流 | 每轮传图路数 |
|------|----------|----------------|--------------|
| 软触发串行 | `--all` | ✅ | 1 |
| **分组并行（推荐）** | `--all --grab-parallel 2` | ✅ | 最多 2（2+2+1） |
| 全并行 | `--all --parallel-grab` | ✅ | 5（易丢包） |
| 分批 reconnect | `--batch-size 2 --parallel-grab` | ❌ 每批重连 | 每批最多 2 |

### `--batch-size` 与 `--grab-parallel` 的区别

```
--grab-parallel 2  →  5 台一次 open + start_grabbing，全程不关流
                     每轮：并行抓 2 台 → 并行抓 2 台 → 单抓 1 台

--batch-size 2     →  每轮每批重新 open → 抓 → close（开销大）

--parallel-grab    →  5 台同时 GetImageBuffer（单 1Gbps 易花屏）
```

### `--batch-size` 与串行拉流的区别（旧 `--batch-size` 路径）

两者解决不同层面的问题，**不重复**：

```
--batch-size     →  同时「打开连接 / 保持开流」的相机数量上限
                     （解决 OpenDevice 失败、SDK 连接资源限制）

默认串行拉流      →  已打开的相机中，逐台 GetImageBuffer
                     （解决 1Gbps 带宽不足导致的花屏/丢包）

--parallel-grab  →  已打开的相机中，多线程同时 GetImageBuffer
                     （更快，但多路 GigE 易花屏）
```

示例：5 台相机 `--batch-size 3` 时，每轮先开 3 台 → 串行抓 3 帧 → 关闭 → 再开 2 台 → 串行抓 2 帧 → 关闭。

最稳方案：`--batch-size 1`（每台轮流 开→抓→关，最慢但网络压力最小）。

### 耗时统计

运行结束后输出 `Timing Summary`：

| 字段 | 含义 |
|------|------|
| `Grab-only elapsed` | 纯拉流总耗时（**不含**存图） |
| `Save-only elapsed` | 存图总耗时 |
| `Wall elapsed` | 整段墙钟时间（含存图；分批模式下含每批开关相机） |
| `Avg grab per round` | 每轮平均拉流时间（**不含存图**） |
| `Avg grab per frame` | 每帧平均拉流时间（**不含存图**） |

### Python 代码示例

多相机按 **flag** 触发抓图见下文 [用法 — flag 触发抓图 `capture_on_flag.py`](#用法--flag-触发抓图-capture_on_flagpy)。

```python
from hik_camera import HikCamera

devices = HikCamera.list_devices()
cameras = []

try:
    for dev in devices:
        # 多相机 GigE 推荐 IP 直连
        if dev.ip_address and dev.net_export_ip:
            cam = HikCamera(
                camera_ip=dev.ip_address,
                net_export_ip=dev.net_export_ip,
            )
        else:
            cam = HikCamera(serial_number=dev.serial_number)
        cam.open()
        cam.start_grabbing()
        cameras.append((dev.serial_number, cam))

    for serial, cam in cameras:
        frame = cam.grab_bgr(timeout_ms=5000)
finally:
    for _, cam in cameras:
        cam.close()
```

要点：

- 同一进程内 SDK 只初始化一次（`sdk_runtime.py` 管理引用计数）
- 每台相机一个 `HikCamera` 实例
- 建议用 **serial_number** 或 **IP 直连** 区分相机，比 index 更可靠

## 用法 — flag 触发抓图 `capture_on_flag.py`

适用于产线或联机场景：所有相机**常驻开流**，业务逻辑传入 `flag`，当 `flag == 1` 时抓一轮图。默认采用**软触发 + 逐台串行**（5 台相机 → 1+1+1+1+1），同一时刻仅 1 路传图，网络压力最小。

### 前置条件

1. 已配置 `mvs_config.json`（`mvimport_path`、`runtime_root` 等）
2. 先用 `tune_cameras.py` 调试并生成 `camera_exposure.json`（按相机 IP 配置曝光/增益）
3. 所有相机为 **GigE** 且能枚举到 IP（`FlagTriggeredCameraGroup` 以 IP 作为帧字典的 key）

`camera_exposure.json` 示例：

```json
{
  "192.168.1.2": { "exposure_us": 60000, "gain": 0.0 },
  "192.168.1.3": { "exposure_us": 60000, "gain": 0.0 }
}
```

### 行为概要

| 特性 | 说明 |
|------|------|
| 开流模式 | 启动时一次 `open` + `start_grabbing(warmup_frames=0)`，全程不关流 |
| 抓图模式 | 软触发后逐台 `GetImageBuffer`（串行，非 2+2+1 分组并行） |
| 曝光配置 | 启动时**必须**加载 `camera_exposure.json`；缺失或 IP 不匹配将报错 |
| flag 逻辑 | `flag == 1` 抓图；其它值跳过，返回空帧 |
| 输出目录 | 默认 `output/flag_capture/<IP>/` |

### 键盘交互测试

适合本地验证开流、曝光与串行抓图是否正常：

```bash
python capture_on_flag.py --interactive
# Enter — 抓一轮并保存
# q     — 退出并关闭所有相机
```

### 命令行一次性抓图

```bash
# 抓图并保存到 output/flag_capture/<IP>/
python capture_on_flag.py --flag 1

# 仅抓入内存，不写文件
python capture_on_flag.py --flag 1 --no-save

# flag != 1 时跳过
python capture_on_flag.py --flag 0

# 指定输出目录、曝光配置、开相机间隔
python capture_on_flag.py --flag 1 \
  --output output/flag_capture \
  --exposure-config camera_exposure.json \
  --open-delay 0.01 \
  --timeout 5000

# 输出 DEBUG 日志（含 GevSCPD 等）
python capture_on_flag.py --interactive --verbose
```

### 命令行参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--interactive` | 关闭 | 键盘测试：Enter 抓图，`q` 退出 |
| `--flag` | `1` | `flag == 1` 时抓图（`--interactive` 模式下忽略） |
| `--exposure-config` | `camera_exposure.json` | 每台相机的曝光/增益 JSON |
| `--open-delay` | `0.005` | 依次打开相机时的间隔（秒） |
| `--timeout` | `5000` | `GetImageBuffer` 超时（毫秒） |
| `--output` | `output/flag_capture` | 图像保存根目录 |
| `--no-save` | 关闭 | 只抓图到内存，不写盘 |
| `--verbose` | 关闭 | 输出 DEBUG 日志 |
| `--batch-size` | `3` | 仅 **旧接口** `grab_frames_on_flag()` 分批 open 的上限 |

### Python API（推荐：常驻开流）

```python
from pathlib import Path

from capture_on_flag import FlagTriggeredCameraGroup, save_frames_by_ip

# 启动时自动枚举相机、加载 camera_exposure.json、全部开流
with FlagTriggeredCameraGroup() as group:
    print(f"已开流 {group.camera_count} 台相机")

    result = group.grab_on_flag(1)   # flag != 1 时 frames 为空
    frames = result.frames           # {IP: BGR numpy.ndarray}
    elapsed_s = result.elapsed_s     # 本轮抓图墙钟耗时（秒）

    save_frames_by_ip(frames, Path("output/flag_capture"), prefix="capture")
```

业务循环示例（外部 flag 驱动）：

```python
from pathlib import Path

from capture_on_flag import FlagTriggeredCameraGroup, save_frames_by_ip

with FlagTriggeredCameraGroup(
    open_delay_s=0.005,
    timeout_ms=5000,
    exposure_config_path="camera_exposure.json",
    output_root=Path("output/flag_capture"),
) as group:
    while running:
        flag = read_external_flag()          # 你的 PLC / 共享内存 / 信号逻辑
        result = group.grab_on_flag(flag)
        if result.frames:
            save_frames_by_ip(
                result.frames,
                Path("output/flag_capture"),
                prefix="capture",
            )
```

`FlagTriggeredCameraGroup` 构造参数：

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `open_delay_s` | `0.005` | 依次打开相机时的间隔（秒） |
| `timeout_ms` | `5000` | 单帧取图超时（毫秒） |
| `software_trigger` | `True` | 是否软触发单帧 |
| `devices` | 自动枚举 | 可传入 `HikCamera.list_devices()` 结果以限定相机 |
| `output_root` | `output/` | 会话输出根目录（供 `open_sessions` 使用） |
| `exposure_config_path` | `camera_exposure.json` | 曝光/增益配置文件路径 |

### Python API（旧接口：一次性 open/close）

每轮重新 open → 抓 → close，适合简单脚本；常驻业务请用 `FlagTriggeredCameraGroup`。

```python
from pathlib import Path

from capture_on_flag import grab_frames_on_flag, save_frames_by_ip

frames = grab_frames_on_flag(flag=1, batch_size=3)   # 分批 open，批内串行抓
paths = save_frames_by_ip(frames, Path("output/flag_capture"))
```

### 与 `capture_multi.py` 的区别

| 脚本 | 适用场景 | 抓图方式 |
|------|----------|----------|
| `capture_on_flag.py` | 产线联机，外部 flag 按需触发 | 常驻开流 + 串行软触发 |
| `capture_multi.py` | 批量测试、性能统计 | 按 `--count` 连续多轮；可选 `--grab-parallel 2`（2+2+1） |

若需要**分组并行**（2+2+1）而非串行，请使用：

```bash
python capture_multi.py --all --grab-parallel 2 --count 20
```

## 与 sageye-backend 联调

`sageye-backend/models/pipeline.py` 会调用本项目的 `FlagTriggeredCameraGroup` 做 **flag → 抓图 → YOLO 推理 → 判定**。

### 运行方式

```bash
cd /path/to/sagsense/sageye-backend
python models/run_demo.py
```

交互模式：**Enter** 触发一轮检测，**q** 退出并释放相机/模型。

### Python import 说明

本项目内部模块使用**平铺 import**（如 `from capture_on_flag import ...`），**不是** Python 包名 `HaiKangSdk_Linux.xxx`。

在 `sageye-backend` 中应把 **本目录**（`HaiKangSdk_Linux/`）加入 `sys.path`，再直接 import：

```python
import sys
from pathlib import Path

HIK_SDK_DIR = Path("/path/to/sagsense/HaiKangSdk_Linux")
if str(HIK_SDK_DIR) not in sys.path:
    sys.path.insert(0, str(HIK_SDK_DIR))

from capture_on_flag import FlagTriggeredCameraGroup
```

若写成 `from HaiKangSdk_Linux.capture_on_flag import ...` 且只把 `HaiKangSdk_Linux/` 加入 `sys.path`，会报 `ModuleNotFoundError: No module named 'HaiKangSdk_Linux'`。

### 环境变量

在宿主机直接跑 `run_demo.py` 时，若未设置 `MVCAM_COMMON_RUNENV`，`sdk_loader.py` 会尝试自动检测；也可手动 export（见上文 [Linux：`MVCAM_COMMON_RUNENV` 路径说明](#linuxmvcam_common_runenv-路径说明)）：

```bash
export MVCAM_COMMON_RUNENV=/opt/MVS/lib
export LD_LIBRARY_PATH=/opt/MVS/lib/64:$LD_LIBRARY_PATH
```

## 项目结构

```text
HaiKangSdk/
├── capture.py              # 单相机命令行入口
├── capture_multi.py        # 多相机分批/串行取图、耗时统计
├── capture_on_flag.py      # FlagTriggeredCameraGroup：常驻开流，flag 触发串行抓图
├── tune_cameras.py         # 5 路预览调 exposure/gain，保存 camera_exposure.json
├── camera_exposure_config.py
├── camera_exposure.example.json
├── hik_camera.py           # 相机封装（枚举、GigE 调优、取流、转 BGR）
├── sdk_loader.py           # 查找 MvImport、加载 mvs_config.json、自动设置 MVCAM_COMMON_RUNENV
├── sdk_runtime.py          # 多相机共享 SDK 生命周期
├── mvs_config.example.json # 配置文件模板
├── mvs_config.json         # 本机配置（勿提交敏感路径时可 gitignore）
├── Dockerfile              # 容器镜像（Python 3.11 + 依赖）
├── docker-compose.yml      # 挂载 MVS、主机网络、常驻调试
├── setup-docker-mirror.sh  # 一键配置 Docker 国内镜像加速
├── requirements.txt
└── output/                 # 默认输出
    ├── 192.168.1.2/        # 多相机按 IP 分子目录
    └── ...
```

## MV-CS200-10GC 说明

- 接口：GigE 彩色面阵
- 分辨率：5472 x 3648
- **PixelFormat** 以 MVS 特征树 / 相机内保存的配置为准（本项目中常见为 **`RGB8Packed`** 或 `BayerGB8` 等）
- **`RGB8Packed`**：`grab_bgr()` 仅做 RGB→BGR 通道对调，PC 端开销很小；一般**无需**再加 `--rgb8`
- **`Bayer*8`**：代码会在 PC 端 debayer 为 BGR，CPU 开销较大
- 若需强制请求 RGB8，可加 `--rgb8`（相机已设为 RGB8 时可省略）
- 5 台全分辨率彩色同时占用 1Gbps 网口极易超带宽，需分批、串行拉流或降低数据量

## 常见问题

### `MVCAM_COMMON_RUNENV` 未设置 / `NoneType` 拼接报错

官方 SDK import 时需要 `MVCAM_COMMON_RUNENV`。Linux 下应指向包含 `64/libMvCameraControl.so` 的目录，一般为 `/opt/MVS/lib`：

```bash
export MVCAM_COMMON_RUNENV=/opt/MVS/lib
export LD_LIBRARY_PATH=/opt/MVS/lib/64:$LD_LIBRARY_PATH
```

或在 `mvs_config.json` 中设置 `"runtime_root": "/opt/MVS"`，由 `sdk_loader.py` 自动推导。详见 [Linux：`MVCAM_COMMON_RUNENV` 路径说明](#linuxmvcam_common_runenv-路径说明)。

### 枚举不到相机

- 确认 MVS 客户端已关闭
- GigE 相机检查网线和 IP 网段
- 增大 `enum_timeout_ms`
- Linux 可尝试 `sudo` 运行，或检查防火墙

### `OpenDevice failed: 0x80000214`（MV_E_UDP_RECV_DATA）

UDP 控制通道收不到相机应答。常见原因：MVS 未关闭、网段不对、防火墙拦截、或同时打开过多相机。可减小 `--batch-size`，增大 `--open-delay`。

### `OpenDevice failed: 0x80000203`（MV_E_ACCESS_DENIED）

相机已被 MVS 或其他程序占用；或同批打开过多相机。关闭 MVS 客户端后重试。

### 图像花屏（水平彩色条纹）

典型 **GigE 丢包**。处理建议（由易到难）：

1. 使用默认 **串行拉流**（不要加 `--parallel-grab`）
2. `--batch-size 3` 或 `2`，必要时 `--batch-size 1`
3. 在 `mvs_config.json` 增大 `gige_packet_delay`、`gige_stagger_delay`
4. 网卡驱动：增大 Receive Buffers，关闭节能以太网
5. 交换机/网卡/PC 统一开启 **巨型帧 MTU 9000**（需硬件支持）
6. 降低数据量：Mono8、缩小 ROI、降低帧率
7. 增加网口（多网卡分流）或升级万兆网络

### Windows 报找不到 DLL

- 确认 Python 是 64 位，且与 MVS 64 位运行时匹配
- 确认已安装 MVS，并在 `mvs_config.json` 中设置 `runtime_root`

### 取图超时

- 增加超时：`--timeout 10000`
- 检查曝光是否过长
- 检查触发模式（代码默认连续采集 `TriggerMode=Off`）

## 参考

- [MV-CS200-10GC 示例 Notebook](https://github.com/xg590/Learn_MV-CS200-10GC)
