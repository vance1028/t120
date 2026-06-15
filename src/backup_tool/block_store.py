"""
块存储模块
负责数据块的去重存储、读取和引用计数管理
"""

import os
import hashlib
import json
import tempfile
import shutil
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Set


def compute_block_hash(data: bytes) -> str:
    """
    计算数据块的SHA-256哈希
    
    Args:
        data: 数据块字节串
        
    Returns:
        十六进制哈希字符串
    """
    return hashlib.sha256(data).hexdigest()


class BlockStore:
    """
    块存储管理器
    
    目录结构:
    repo/
        blocks/
            xx/          # 哈希前2位作为子目录
                xxxxx... # 完整哈希作为文件名
        refs/
            block_refs.json  # 块引用计数
    """

    def __init__(self, repo_path: str):
        self.repo_path = Path(repo_path)
        self.blocks_dir = self.repo_path / "blocks"
        self.refs_file = self.repo_path / "refs" / "block_refs.json"
        
        self._init_store()

    def _init_store(self) -> None:
        """初始化存储目录结构"""
        self.blocks_dir.mkdir(parents=True, exist_ok=True)
        self.refs_file.parent.mkdir(parents=True, exist_ok=True)
        
        if not self.refs_file.exists():
            self._save_refs({})

    def _load_refs(self) -> Dict[str, int]:
        """加载块引用计数"""
        if self.refs_file.exists():
            with open(self.refs_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}

    def _save_refs(self, refs: Dict[str, int]) -> None:
        """保存块引用计数"""
        tmp_file = self.refs_file.with_suffix('.tmp')
        with open(tmp_file, 'w', encoding='utf-8') as f:
            json.dump(refs, f, indent=2)
        tmp_file.replace(self.refs_file)

    def _get_block_path(self, block_hash: str) -> Path:
        """根据哈希获取块文件路径"""
        return self.blocks_dir / block_hash[:2] / block_hash[2:]

    def has_block(self, block_hash: str) -> bool:
        """检查块是否已存在"""
        return self._get_block_path(block_hash).exists()

    def get_block_size(self, block_hash: str) -> int:
        """获取块的大小"""
        path = self._get_block_path(block_hash)
        if path.exists():
            return path.stat().st_size
        return 0

    def add_block(self, data: bytes, check_exists: bool = True) -> Tuple[str, bool]:
        """
        添加数据块
        
        Args:
            data: 数据块字节串
            check_exists: 是否先检查是否已存在
            
        Returns:
            (block_hash, is_new) 元组
            is_new: True表示这是一个新块，False表示块已存在
        """
        block_hash = compute_block_hash(data)
        
        if check_exists and self.has_block(block_hash):
            self._increment_ref(block_hash)
            return block_hash, False
        
        block_path = self._get_block_path(block_hash)
        block_path.parent.mkdir(parents=True, exist_ok=True)
        
        tmp_file = block_path.with_suffix('.tmp')
        with open(tmp_file, 'wb') as f:
            f.write(data)
        tmp_file.replace(block_path)
        
        self._increment_ref(block_hash)
        return block_hash, True

    def add_block_with_hash(self, data: bytes, expected_hash: str) -> bool:
        """
        添加数据块并验证哈希
        
        Args:
            data: 数据块字节串
            expected_hash: 期望的哈希值
            
        Returns:
            True表示添加成功，False表示哈希不匹配
        """
        actual_hash = compute_block_hash(data)
        if actual_hash != expected_hash:
            return False
        
        if self.has_block(expected_hash):
            self._increment_ref(expected_hash)
            return True
        
        block_path = self._get_block_path(expected_hash)
        block_path.parent.mkdir(parents=True, exist_ok=True)
        
        tmp_file = block_path.with_suffix('.tmp')
        with open(tmp_file, 'wb') as f:
            f.write(data)
        tmp_file.replace(block_path)
        
        self._increment_ref(expected_hash)
        return True

    def get_block(self, block_hash: str) -> Optional[bytes]:
        """
        读取数据块
        
        Args:
            block_hash: 块的哈希值
            
        Returns:
            数据块字节串，如果不存在返回None
        """
        block_path = self._get_block_path(block_hash)
        if not block_path.exists():
            return None
        
        with open(block_path, 'rb') as f:
            return f.read()

    def verify_block(self, block_hash: str) -> bool:
        """
        验证块的完整性（重新计算哈希并比对）
        
        Args:
            block_hash: 块的哈希值
            
        Returns:
            True表示完整，False表示损坏或不存在
        """
        data = self.get_block(block_hash)
        if data is None:
            return False
        return compute_block_hash(data) == block_hash

    def _increment_ref(self, block_hash: str) -> None:
        """增加块的引用计数"""
        refs = self._load_refs()
        refs[block_hash] = refs.get(block_hash, 0) + 1
        self._save_refs(refs)

    def decrement_ref(self, block_hash: str, count: int = 1) -> int:
        """
        减少块的引用计数
        
        Args:
            block_hash: 块的哈希值
            count: 减少的数量
            
        Returns:
            减少后的引用计数
        """
        refs = self._load_refs()
        if block_hash not in refs:
            return 0
        
        refs[block_hash] -= count
        if refs[block_hash] <= 0:
            del refs[block_hash]
            self._save_refs(refs)
            return 0
        
        self._save_refs(refs)
        return refs[block_hash]

    def get_ref_count(self, block_hash: str) -> int:
        """获取块的引用计数"""
        refs = self._load_refs()
        return refs.get(block_hash, 0)

    def delete_block(self, block_hash: str) -> bool:
        """
        删除块（只在引用计数为0时调用）
        
        Args:
            block_hash: 块的哈希值
            
        Returns:
            True表示删除成功
        """
        block_path = self._get_block_path(block_hash)
        if block_path.exists():
            block_path.unlink()
            
            parent_dir = block_path.parent
            if parent_dir.exists() and not any(parent_dir.iterdir()):
                parent_dir.rmdir()
            
            return True
        return False

    def list_all_blocks(self) -> List[str]:
        """列出所有块的哈希"""
        blocks = []
        if not self.blocks_dir.exists():
            return blocks
        
        for subdir in self.blocks_dir.iterdir():
            if subdir.is_dir():
                for block_file in subdir.iterdir():
                    if block_file.is_file() and not block_file.name.endswith('.tmp'):
                        block_hash = subdir.name + block_file.name
                        blocks.append(block_hash)
        
        return blocks

    def get_total_size(self) -> int:
        """获取所有块的总大小（实际占用空间）"""
        total = 0
        for block_hash in self.list_all_blocks():
            total += self.get_block_size(block_hash)
        return total

    def get_all_block_sizes(self) -> Dict[str, int]:
        """获取所有块的大小映射"""
        sizes = {}
        for block_hash in self.list_all_blocks():
            sizes[block_hash] = self.get_block_size(block_hash)
        return sizes

    def rebuild_refs_from_snapshots(self, all_block_hashes: Set[str]) -> None:
        """
        根据所有快照引用的块重建引用计数
        
        Args:
            all_block_hashes: 所有被快照引用的块哈希集合
        """
        refs = {}
        for block_hash in all_block_hashes:
            if self.has_block(block_hash):
                refs[block_hash] = refs.get(block_hash, 0) + 1
        self._save_refs(refs)

    def collect_garbage(self, referenced_blocks: Set[str]) -> Tuple[int, int]:
        """
        垃圾回收：删除不再被引用的块
        
        Args:
            referenced_blocks: 被引用的块哈希集合
            
        Returns:
            (deleted_count, freed_space) 元组
        """
        deleted_count = 0
        freed_space = 0
        
        all_blocks = set(self.list_all_blocks())
        unreferenced = all_blocks - referenced_blocks
        
        for block_hash in unreferenced:
            size = self.get_block_size(block_hash)
            if self.delete_block(block_hash):
                deleted_count += 1
                freed_space += size
        
        return deleted_count, freed_space
