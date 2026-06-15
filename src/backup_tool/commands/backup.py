"""
备份命令
对指定目录创建快照并存储到仓库
"""

import os
from pathlib import Path
from typing import Optional, Tuple

from ..block_store import BlockStore
from ..snapshot import SnapshotStore, Snapshot
from ..file_tree import walk_directory, FileInfo
from ..rabin_chunk import RabinChunker, chunk_file


def init_repo(repo_path: str) -> bool:
    """
    初始化备份仓库
    
    Args:
        repo_path: 仓库路径
        
    Returns:
        True表示成功
    """
    repo = Path(repo_path).resolve()
    
    if repo.exists() and any(repo.iterdir()):
        raise FileExistsError(f"仓库目录已存在且不为空: {repo_path}")
    
    BlockStore(repo_path)
    SnapshotStore(repo_path)
    
    return True


def backup_directory(
    repo_path: str,
    source_path: str,
    description: str = "",
    verbose: bool = False,
) -> Snapshot:
    """
    备份目录到仓库
    
    Args:
        repo_path: 仓库路径
        source_path: 源目录路径
        description: 快照描述
        verbose: 是否显示详细信息
        
    Returns:
        创建的Snapshot对象
    """
    source = Path(source_path).resolve()
    
    if not source.exists():
        raise FileNotFoundError(f"源目录不存在: {source_path}")
    
    if not source.is_dir():
        raise NotADirectoryError(f"源路径不是目录: {source_path}")

    block_store = BlockStore(repo_path)
    snapshot_store = SnapshotStore(repo_path)
    chunker = RabinChunker()

    if verbose:
        print(f"扫描目录: {source}")
    
    file_tree = walk_directory(str(source))
    
    if verbose:
        print(f"发现 {file_tree.file_count} 个文件, {file_tree.dir_count} 个目录")
        print(f"总大小: {format_size(file_tree.total_size)}")

    new_blocks = 0
    new_bytes = 0
    processed = 0
    total_files = len(file_tree.files)

    for rel_path, file_info in file_tree.files.items():
        processed += 1
        
        if file_info.type != 'file':
            continue
        
        full_path = source / rel_path
        
        if verbose and processed % 100 == 0:
            print(f"处理中... {processed}/{total_files}")
        
        try:
            file_blocks = []
            
            for chunk in chunk_file(str(full_path), chunker):
                block_hash, is_new = block_store.add_block(chunk)
                file_blocks.append(block_hash)
                
                if is_new:
                    new_blocks += 1
                    new_bytes += len(chunk)
            
            file_info.blocks = file_blocks
            file_info.content_hash = file_blocks[0] if file_blocks else ""
            
        except (OSError, PermissionError) as e:
            if verbose:
                print(f"警告: 无法处理文件 {rel_path}: {e}")

    if verbose:
        print(f"新增块: {new_blocks} 个, {format_size(new_bytes)}")
        print(f"复用块: {sum(len(f.blocks) for f in file_tree.files.values()) - new_blocks} 个")

    snapshot = snapshot_store.save_snapshot(
        source_path=str(source),
        file_tree=file_tree,
        new_blocks=new_blocks,
        new_bytes=new_bytes,
        description=description,
    )

    if verbose:
        print(f"快照已创建: {snapshot.info.id}")
    
    return snapshot


def format_size(size: int) -> str:
    """格式化文件大小为可读字符串"""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size < 1024.0:
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} PB"
