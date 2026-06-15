"""
校验命令
检查仓库完整性
"""

from typing import Dict, List, Set, Tuple

from ..block_store import BlockStore
from ..snapshot import SnapshotStore, Snapshot
from .backup import format_size


class VerifyResult:
    """校验结果"""

    def __init__(self):
        self.ok: bool = True
        self.corrupted_blocks: List[str] = []
        self.missing_blocks: List[Tuple[str, str, str]] = []
        self.orphan_blocks: List[str] = []
        self.invalid_snapshots: List[str] = []
        self.verified_blocks: int = 0
        self.verified_snapshots: int = 0

    def report(self) -> str:
        """生成校验报告"""
        lines = []
        lines.append("=" * 60)
        lines.append("仓库完整性校验报告")
        lines.append("=" * 60)

        if self.ok:
            lines.append("\n✓ 仓库状态良好，未发现问题")
        else:
            lines.append("\n✗ 发现以下问题:")

            if self.corrupted_blocks:
                lines.append(f"\n  损坏的块 ({len(self.corrupted_blocks)}):")
                for block_hash in self.corrupted_blocks:
                    lines.append(f"    - {block_hash}")

            if self.missing_blocks:
                lines.append(f"\n  缺失的块 ({len(self.missing_blocks)}):")
                for block_hash, snapshot_id, file_path in self.missing_blocks:
                    lines.append(f"    - {block_hash} (快照 {snapshot_id[:8]}..., 文件 {file_path})")

            if self.orphan_blocks:
                lines.append(f"\n  孤立的块 ({len(self.orphan_blocks)}):")
                for block_hash in self.orphan_blocks:
                    lines.append(f"    - {block_hash}")

            if self.invalid_snapshots:
                lines.append(f"\n  无效的快照 ({len(self.invalid_snapshots)}):")
                for snap_id in self.invalid_snapshots:
                    lines.append(f"    - {snap_id}")

        lines.append(f"\n已校验块: {self.verified_blocks}")
        lines.append(f"已校验快照: {self.verified_snapshots}")

        return "\n".join(lines)


def verify_repo(
    repo_path: str,
    check_data: bool = True,
    verbose: bool = False,
) -> VerifyResult:
    """
    校验仓库完整性
    
    Args:
        repo_path: 仓库路径
        check_data: 是否验证块数据内容
        verbose: 是否显示详细信息
        
    Returns:
        VerifyResult对象
    """
    block_store = BlockStore(repo_path)
    snapshot_store = SnapshotStore(repo_path)

    result = VerifyResult()

    if verbose:
        print("开始校验仓库...")
        print()

    all_blocks = set(block_store.list_all_blocks())
    referenced_blocks: Set[str] = set()

    snapshots = snapshot_store.list_snapshots()

    if verbose:
        print(f"发现 {len(snapshots)} 个快照, {len(all_blocks)} 个块")
        print()

    for info in snapshots:
        if verbose:
            print(f"校验快照 {info.id}...")

        snapshot = snapshot_store.load_snapshot(info.id)
        if snapshot is None:
            result.invalid_snapshots.append(info.id)
            result.ok = False
            continue

        result.verified_snapshots += 1

        for file_path, file_info in snapshot.file_tree.files.items():
            if file_info.type != 'file':
                continue

            for block_hash in file_info.blocks:
                referenced_blocks.add(block_hash)

                if not block_store.has_block(block_hash):
                    result.missing_blocks.append((block_hash, info.id, file_path))
                    result.ok = False
                    continue

                if check_data:
                    if not block_store.verify_block(block_hash):
                        result.corrupted_blocks.append(block_hash)
                        result.ok = False

                result.verified_blocks += 1

    orphan_blocks = all_blocks - referenced_blocks
    for block_hash in orphan_blocks:
        result.orphan_blocks.append(block_hash)

    if verbose:
        print()
        print(result.report())
    elif not result.ok:
        print(result.report())
    else:
        print("✓ 仓库完整性校验通过")

    return result
