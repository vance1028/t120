"""
恢复命令
从快照还原目录到指定位置
"""

import os
import stat
from pathlib import Path
from typing import Optional

from ..block_store import BlockStore
from ..snapshot import SnapshotStore, Snapshot
from ..file_tree import restore_metadata, restore_dir_metadata


def restore_snapshot(
    repo_path: str,
    snapshot_id: str,
    target_path: str,
    overwrite: bool = False,
    verbose: bool = False,
) -> bool:
    """
    恢复快照到指定目录
    
    Args:
        repo_path: 仓库路径
        snapshot_id: 快照ID
        target_path: 目标目录
        overwrite: 是否覆盖已存在的文件
        verbose: 是否显示详细信息
        
    Returns:
        True表示成功
    """
    snapshot_store = SnapshotStore(repo_path)
    block_store = BlockStore(repo_path)

    full_snapshot_id = snapshot_store.find_snapshot_by_id_or_prefix(snapshot_id)
    if full_snapshot_id is None:
        raise ValueError(f"快照不存在或不唯一: {snapshot_id}")

    snapshot = snapshot_store.load_snapshot(full_snapshot_id)
    if snapshot is None:
        raise ValueError(f"无法加载快照: {full_snapshot_id}")

    target = Path(target_path).resolve()
    
    if target.exists() and not overwrite:
        if any(target.iterdir()):
            raise FileExistsError(f"目标目录已存在且不为空: {target_path}")

    target.mkdir(parents=True, exist_ok=True)

    if verbose:
        print(f"恢复快照 {full_snapshot_id} 到 {target}")
        print(f"共 {snapshot.info.file_count} 个文件, {snapshot.info.dir_count} 个目录")

    file_tree = snapshot.file_tree

    for rel_path, dir_info in file_tree.directories.items():
        target_dir = target / rel_path
        target_dir.mkdir(parents=True, exist_ok=True)

    restored = 0
    total = len(file_tree.files)

    for rel_path, file_info in file_tree.files.items():
        restored += 1
        target_file = target / rel_path

        if target_file.exists() and not overwrite:
            if verbose:
                print(f"跳过已存在: {rel_path}")
            continue

        if verbose and restored % 100 == 0:
            print(f"恢复中... {restored}/{total}")

        try:
            target_file.parent.mkdir(parents=True, exist_ok=True)

            if file_info.type == 'symlink':
                if target_file.exists():
                    target_file.unlink()
                try:
                    os.symlink(file_info.target, str(target_file))
                except (OSError, AttributeError):
                    with open(target_file, 'w') as f:
                        f.write(f"SYMLINK: {file_info.target}")

            elif file_info.type == 'directory':
                target_file.mkdir(parents=True, exist_ok=True)

            elif file_info.type == 'file':
                tmp_file = target_file.with_suffix('.tmp')
                with open(tmp_file, 'wb') as f:
                    for block_hash in file_info.blocks:
                        block_data = block_store.get_block(block_hash)
                        if block_data is None:
                            raise ValueError(f"缺少块: {block_hash} (文件: {rel_path})")
                        f.write(block_data)
                tmp_file.replace(target_file)

                restore_metadata(str(target_file), file_info)

            else:
                if verbose:
                    print(f"跳过特殊文件: {rel_path} ({file_info.type})")
                continue

        except Exception as e:
            if verbose:
                print(f"警告: 恢复失败 {rel_path}: {e}")
            continue

    for rel_path, dir_info in file_tree.directories.items():
        target_dir = target / rel_path
        restore_dir_metadata(str(target_dir), dir_info)

    if verbose:
        print(f"恢复完成: {restored} 个文件")

    return True
