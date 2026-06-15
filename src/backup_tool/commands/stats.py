"""
统计命令
查看仓库统计信息和去重率
"""

from typing import Dict, Set

from ..block_store import BlockStore
from ..snapshot import SnapshotStore
from .backup import format_size


class StatsResult:
    """统计结果"""

    def __init__(self):
        self.total_snapshots: int = 0
        self.total_logical_size: int = 0
        self.total_actual_size: int = 0
        self.unique_blocks: int = 0
        self.total_block_references: int = 0
        self.saved_space: int = 0
        self.deduplication_rate: float = 0.0
        self.average_block_size: float = 0.0
        self.largest_snapshot_size: int = 0
        self.smallest_snapshot_size: int = 0

    def report(self) -> str:
        lines = []
        lines.append("=" * 60)
        lines.append("仓库统计信息")
        lines.append("=" * 60)
        lines.append(f"\n快照数量: {self.total_snapshots}")
        lines.append(f"\n总逻辑大小: {format_size(self.total_logical_size)}")
        lines.append(f"总实际大小: {format_size(self.total_actual_size)}")
        lines.append(f"节省空间: {format_size(self.saved_space)}")
        lines.append(f"去重率: {self.deduplication_rate:.2%}")
        lines.append(f"\n唯一块数: {self.unique_blocks}")
        lines.append(f"总块引用数: {self.total_block_references}")
        lines.append(f"平均块大小: {format_size(int(self.average_block_size))}")
        lines.append(f"\n最大快照大小: {format_size(self.largest_snapshot_size)}")
        lines.append(f"最小快照大小: {format_size(self.smallest_snapshot_size)}")
        return "\n".join(lines)


def get_stats(
    repo_path: str,
    verbose: bool = False,
) -> StatsResult:
    """
    获取仓库统计信息
    
    Args:
        repo_path: 仓库路径
        verbose: 是否显示详细信息
        
    Returns:
        StatsResult对象
    """
    block_store = BlockStore(repo_path)
    snapshot_store = SnapshotStore(repo_path)

    result = StatsResult()

    snapshots = snapshot_store.list_snapshots()
    result.total_snapshots = len(snapshots)

    block_sizes = block_store.get_all_block_sizes()
    result.unique_blocks = len(block_sizes)
    result.total_actual_size = sum(block_sizes.values())

    if result.unique_blocks > 0:
        result.average_block_size = result.total_actual_size / result.unique_blocks

    result.total_logical_size = sum(s.total_size for s in snapshots)

    if snapshots:
        result.largest_snapshot_size = max(s.total_size for s in snapshots)
        result.smallest_snapshot_size = min(s.total_size for s in snapshots)

    block_refs: Dict[str, int] = {}
    for info in snapshots:
        snapshot = snapshot_store.load_snapshot(info.id)
        if snapshot:
            for block_hash in snapshot.get_all_block_hashes():
                block_refs[block_hash] = block_refs.get(block_hash, 0) + 1

    result.total_block_references = sum(block_refs.values())

    result.saved_space = result.total_logical_size - result.total_actual_size
    if result.total_logical_size > 0:
        result.deduplication_rate = result.saved_space / result.total_logical_size

    if verbose:
        print(result.report())
    else:
        print(f"快照: {result.total_snapshots}  "
              f"逻辑: {format_size(result.total_logical_size)}  "
              f"实际: {format_size(result.total_actual_size)}  "
              f"节省: {format_size(result.saved_space)}  "
              f"去重率: {result.deduplication_rate:.2%}")

    return result
