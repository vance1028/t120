"""
列表命令
列出仓库中的所有快照
"""

import time
from typing import List

from ..snapshot import SnapshotStore, SnapshotInfo
from .backup import format_size


def list_snapshots(repo_path: str, verbose: bool = False) -> List[SnapshotInfo]:
    """
    列出仓库中的所有快照
    
    Args:
        repo_path: 仓库路径
        verbose: 是否显示详细信息
        
    Returns:
        快照信息列表
    """
    snapshot_store = SnapshotStore(repo_path)
    snapshots = snapshot_store.list_snapshots()

    if verbose:
        if not snapshots:
            print("仓库中没有快照")
            return snapshots

        print(f"{'ID':<18} {'时间':<20} {'文件数':>8} {'逻辑大小':>12} {'新增大小':>12} {'来源'}")
        print("-" * 100)

        for info in snapshots:
            timestamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(info.timestamp))
            logical_size = format_size(info.total_size)
            new_size = format_size(info.new_bytes)
            source = info.source_path
            
            if len(source) > 30:
                source = "..." + source[-27:]
            
            print(f"{info.id:<18} {timestamp:<20} {info.file_count:>8} {logical_size:>12} {new_size:>12} {source}")

        print("-" * 100)
        print(f"共 {len(snapshots)} 个快照")
        total_logical = sum(s.total_size for s in snapshots)
        total_new = sum(s.new_bytes for s in snapshots)
        print(f"累计逻辑大小: {format_size(total_logical)}")
        print(f"累计实际新增: {format_size(total_new)}")

    return snapshots
