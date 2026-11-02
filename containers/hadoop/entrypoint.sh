#!/usr/bin/env bash
set -euo pipefail

case "${HDFS_ROLE:-}" in
  format)
    if [ -f /hadoop/name/current/VERSION ]; then
      echo "NameNode already formatted; refusing to reformat."
      exit 0
    fi
    exec hdfs namenode -format -nonInteractive
    ;;
  namenode)
    if [ ! -f /hadoop/name/current/VERSION ]; then
      echo "NameNode is not formatted. Run scripts/04_format_hdfs.sh first." >&2
      exit 1
    fi
    exec hdfs namenode
    ;;
  datanode)
    exec hdfs datanode
    ;;
  *)
    echo "HDFS_ROLE must be format, namenode, or datanode." >&2
    exit 2
    ;;
esac
