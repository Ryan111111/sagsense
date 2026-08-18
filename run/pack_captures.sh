#!/bin/bash
# 将 captures/YYYY-MM-DD 目录下的图片均分为 N 份，分别打成 tar 包。
#
# 用法:
#   ./pack_captures.sh 2026-08-09 12
#   ./pack_captures.sh 2026-08-09          # 默认 12 份
#   nohup ./pack_captures.sh 2026-08-09 12 > captures/2026-08-09-tar/nohup.out 2>&1 &
#
# 输出目录: captures/<日期>-tar/
# 日志文件: captures/<日期>-tar/pack.log

set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
DATE="${1:-}"
PARTS="${2:-12}"

if [ -z "$DATE" ]; then
  echo "用法: $0 <YYYY-MM-DD> [份数，默认12]" >&2
  echo "示例: $0 2026-08-09 12" >&2
  exit 1
fi

if ! [[ "$DATE" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]]; then
  echo "错误: 日期格式应为 YYYY-MM-DD，收到: $DATE" >&2
  exit 1
fi

if ! [[ "$PARTS" =~ ^[0-9]+$ ]] || [ "$PARTS" -lt 1 ]; then
  echo "错误: 份数必须为正整数，收到: $PARTS" >&2
  exit 1
fi

SRC="$ROOT/captures/$DATE"
OUT="$ROOT/captures/${DATE}-tar"
LIST="/tmp/captures_${DATE}_files.txt"
LOG="$OUT/pack.log"

if [ ! -d "$SRC" ]; then
  echo "错误: 目录不存在: $SRC" >&2
  exit 1
fi

mkdir -p "$OUT"

log() {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG"
}

# 生成分片列表（仅顶层文件，不含子目录）
if [ ! -f "$LIST" ]; then
  log "扫描 $SRC ..."
  find "$SRC" -maxdepth 1 -type f -printf '%f\n' | sort > "$LIST"
fi

TOTAL=$(wc -l < "$LIST")
if [ "$TOTAL" -eq 0 ]; then
  echo "错误: $SRC 下没有文件" >&2
  exit 1
fi

PER=$(( (TOTAL + PARTS - 1) / PARTS ))
PAD=$(printf '%d' "$PARTS" | wc -c)
PAD=$(( PAD > 2 ? PAD : 2 ))

log "共 $TOTAL 个文件，分为 $PARTS 份，每份约 $PER 个"

# 重新生成分片文件
rm -f /tmp/captures_part_"${DATE}"_*
split -d -a "$PAD" -l "$PER" "$LIST" "/tmp/captures_part_${DATE}_"

# 打包每一份
PART_INDEX=0
for PARTFILE in $(ls /tmp/captures_part_"${DATE}"_* 2>/dev/null | sort -V); do
  [ -f "$PARTFILE" ] || continue
  PART_ID=$(printf "%0${PAD}d" "$PART_INDEX")
  ARCHIVE="$OUT/${DATE}_part${PART_ID}.tar"
  COUNT=$(wc -l < "$PARTFILE")

  # 已存在且大于 1GB 则跳过（支持断点续打）
  if [ -f "$ARCHIVE" ] && [ "$(stat -c%s "$ARCHIVE")" -gt 1000000000 ]; then
    log "跳过 part${PART_ID}（已存在 $(du -h "$ARCHIVE" | cut -f1)）"
    PART_INDEX=$((PART_INDEX + 1))
    continue
  fi

  rm -f "$ARCHIVE"
  log "打包 part${PART_ID}（$COUNT 个文件）-> $ARCHIVE"
  tar -cf "$ARCHIVE" -C "$SRC" -T "$PARTFILE"
  log "完成 part${PART_ID}: $(du -h "$ARCHIVE" | cut -f1)"
  PART_INDEX=$((PART_INDEX + 1))
done

log "全部完成，共 $PART_INDEX 个 tar 包:"
ls -lh "$OUT"/*.tar | tee -a "$LOG"
