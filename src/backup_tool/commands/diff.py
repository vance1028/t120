"""
比较命令
比较两个快照的差异
"""

from typing import Dict, List, Set, Tuple

from ..snapshot import SnapshotStore, Snapshot
from ..file_tree import FileInfo
from .backup import format_size


class DiffResult:
    """快照比较结果"""

    def __init__(self):
        self.added: List[FileInfo] = []
        self.deleted: List[FileInfo] = []
        self.modified: List[Tuple[FileInfo, FileInfo]] = []
        self.unchanged: List[FileInfo] = []

    @property
    def added_count(self) -> int:
        return len(self.added)

    @property
    def deleted_count(self) -> int:
        return len(self.deleted)

    @property
    def modified_count(self) -> int:
        return len(self.modified)

    @property
    def unchanged_count(self) -> int:
        return len(self.unchanged)

    @property
    def added_size(self) -> int:
        return sum(f.size for f in self.added)

    @property
    def deleted_size(self) -> int:
        return sum(f.size for f in self.deleted)


def compare_snapshots(
    repo_path: str,
    snapshot1_id: str,
    snapshot2_id: str,
    verbose: bool = False,
) -> DiffResult:
    """
    比较两个快照的差异
    
    Args:
        repo_path: 仓库路径
        snapshot1_id: 较早的快照ID
        snapshot2_id: 较新的快照ID
        verbose: 是否显示详细信息
        
    Returns:
        DiffResult对象
    """
    snapshot_store = SnapshotStore(repo_path)

    s1_full_id = snapshot_store.find_snapshot_by_id_or_prefix(snapshot1_id)
    if s1_full_id is None:
        raise ValueError(f"快照1不存在或不唯一: {snapshot1_id}")

    s2_full_id = snapshot_store.find_snapshot_by_id_or_prefix(snapshot2_id)
    if s2_full_id is None:
        raise ValueError(f"快照2不存在或不唯一: {snapshot2_id}")

    snap1 = snapshot_store.load_snapshot(s1_full_id)
    snap2 = snapshot_store.load_snapshot(s2_full_id)

    if snap1 is None or snap2 is None:
        raise ValueError("无法加载快照")

    files1 = snap1.file_tree.files
    files2 = snap2.file_tree.files

    paths1 = set(files1.keys())
    paths2 = set(files2.keys())

    added_paths = paths2 - paths1
    deleted_paths = paths1 - paths2
    common_paths = paths1 & paths2

    result = DiffResult()

    for path in added_paths:
        result.added.append(files2[path])

    for path in deleted_paths:
        result.deleted.append(files1[path])

    for path in common_paths:
        f1 = files1[path]
        f2 = files2[path]

        if _files_are_equal(f1, f2):
            result.unchanged.append(f2)
        else:
            result.modified.append((f1, f2))

    if verbose:
        print(f"比较快照: {s1_full_id} -> {s2_full_id}")
        print()
        print(f"新增文件: {result.added_count} ({format_size(result.added_size)})")
        for f in result.added:
            print(f"  + {f.path} ({format_size(f.size)})")

        print(f"\n删除文件: {result.deleted_count} ({format_size(result.deleted_size)})")
        for f in result.deleted:
            print(f"  - {f.path} ({format_size(f.size)})")

        print(f"\n修改文件: {result.modified_count}")
        for f1, f2 in result.modified:
            size_change = f2.size - f1.size
            sign = "+" if size_change >= 0 else ""
            print(f"  ~ {f2.path} {format_size(f1.size)} -> {format_size(f2.size)} ({sign}{format_size(size_change)})")

        print(f"\n未修改文件: {result.unchanged_count}")

        print()
        print("=" * 60)
        print(f"总计: +{result.added_count} -{result.deleted_count} ~{result.modified_count} ={result.unchanged_count}")

    return result


def _files_are_equal(f1: FileInfo, f2: FileInfo) -> bool:
    """
    判断两个文件是否相同
    
    比较块序列和大小来判断文件内容是否变化
    """
    if f1.size != f2.size:
        return False

    if f1.blocks != f2.blocks:
        return False

    return True
