"""
清理命令
删除快照并进行垃圾回收
"""

from typing import List, Set, Tuple

from ..block_store import BlockStore
from ..snapshot import SnapshotStore
from .backup import format_size


class PruneResult:
    """清理结果"""

    def __init__(self):
        self.deleted_snapshots: List[str] = []
        self.deleted_blocks: int = 0
        self.freed_space: int = 0

    def report(self) -> str:
        lines = []
        lines.append("=" * 60)
        lines.append("清理结果")
        lines.append("=" * 60)
        lines.append(f"\n已删除快照: {len(self.deleted_snapshots)} 个")
        for snap_id in self.deleted_snapshots:
            lines.append(f"  - {snap_id}")
        lines.append(f"\n已删除块: {self.deleted_blocks} 个")
        lines.append(f"释放空间: {format_size(self.freed_space)}")
        return "\n".join(lines)


def delete_snapshots(
    repo_path: str,
    snapshot_ids: List[str],
    prune: bool = True,
    verbose: bool = False,
) -> PruneResult:
    """
    删除指定快照并可选进行垃圾回收
    
    Args:
        repo_path: 仓库路径
        snapshot_ids: 要删除的快照ID列表
        prune: 是否进行垃圾回收
        verbose: 是否显示详细信息
        
    Returns:
        PruneResult对象
    """
    block_store = BlockStore(repo_path)
    snapshot_store = SnapshotStore(repo_path)

    result = PruneResult()

    for snap_id in snapshot_ids:
        full_id = snapshot_store.find_snapshot_by_id_or_prefix(snap_id)
        if full_id is None:
            if verbose:
                print(f"警告: 快照不存在或不唯一: {snap_id}")
            continue

        snapshot = snapshot_store.load_snapshot(full_id)
        if snapshot is None:
            if verbose:
                print(f"警告: 无法加载快照: {snap_id}")
            continue

        if verbose:
            print(f"删除快照: {full_id}")

        snapshot_store.delete_snapshot(full_id)
        result.deleted_snapshots.append(full_id)

    if prune:
        if verbose:
            print("\n执行垃圾回收...")

        referenced_blocks = snapshot_store.get_all_referenced_blocks()
        deleted, freed = block_store.collect_garbage(referenced_blocks)

        result.deleted_blocks = deleted
        result.freed_space = freed

        if verbose:
            print(f"删除了 {deleted} 个块，释放 {format_size(freed)} 空间")

    if verbose:
        print()
        print(result.report())
    else:
        print(f"已删除 {len(result.deleted_snapshots)} 个快照，释放 {format_size(result.freed_space)} 空间")

    return result


def prune_repo(
    repo_path: str,
    keep_last: int = 0,
    keep_before: float = 0,
    verbose: bool = False,
) -> PruneResult:
    """
    根据保留策略清理旧快照
    
    Args:
        repo_path: 仓库路径
        keep_last: 保留最新的N个快照
        keep_before: 删除此时间戳之前的快照
        verbose: 是否显示详细信息
        
    Returns:
        PruneResult对象
    """
    snapshot_store = SnapshotStore(repo_path)
    snapshots = snapshot_store.list_snapshots()

    to_delete: List[str] = []

    if keep_before > 0:
        for info in snapshots:
            if info.timestamp < keep_before:
                to_delete.append(info.id)

    if keep_last > 0 and len(snapshots) > keep_last:
        to_delete.extend([info.id for info in snapshots[:-keep_last]])

    to_delete = list(set(to_delete))

    if verbose:
        print(f"将删除 {len(to_delete)} 个快照")

    return delete_snapshots(repo_path, to_delete, prune=True, verbose=verbose)
