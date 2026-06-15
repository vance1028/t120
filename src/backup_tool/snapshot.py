"""
快照管理模块
负责快照的创建、读取、存储和管理
"""

import os
import json
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Any, Set
from dataclasses import dataclass, field

from .file_tree import FileTree


@dataclass
class SnapshotInfo:
    """快照元信息"""
    id: str
    timestamp: float
    source_path: str
    file_count: int
    total_size: int
    new_blocks: int
    new_bytes: int
    description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            'id': self.id,
            'timestamp': self.timestamp,
            'source_path': self.source_path,
            'file_count': self.file_count,
            'total_size': self.total_size,
            'new_blocks': self.new_blocks,
            'new_bytes': self.new_bytes,
            'description': self.description,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SnapshotInfo':
        return cls(
            id=data['id'],
            timestamp=data['timestamp'],
            source_path=data['source_path'],
            file_count=data['file_count'],
            total_size=data['total_size'],
            new_blocks=data.get('new_blocks', 0),
            new_bytes=data.get('new_bytes', 0),
            description=data.get('description', ''),
        )


@dataclass
class Snapshot:
    """完整的快照数据"""
    info: SnapshotInfo
    file_tree: FileTree

    def to_dict(self) -> Dict[str, Any]:
        return {
            'info': self.info.to_dict(),
            'file_tree': self.file_tree.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Snapshot':
        return cls(
            info=SnapshotInfo.from_dict(data['info']),
            file_tree=FileTree.from_dict(data['file_tree']),
        )

    def get_all_block_hashes(self) -> Set[str]:
        """获取快照引用的所有块哈希"""
        return set(self.file_tree.get_all_block_hashes())


class SnapshotStore:
    """
    快照存储管理器
    
    目录结构:
    repo/
        snapshots/
            <snapshot_id>.json  # 快照清单文件
        index.json              # 快照索引
    """

    def __init__(self, repo_path: str):
        self.repo_path = Path(repo_path)
        self.snapshots_dir = self.repo_path / "snapshots"
        self.index_file = self.repo_path / "index.json"
        
        self._init_store()

    def _init_store(self) -> None:
        """初始化存储目录"""
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)
        
        if not self.index_file.exists():
            self._save_index([])

    def _load_index(self) -> List[Dict[str, Any]]:
        """加载快照索引"""
        if self.index_file.exists():
            with open(self.index_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return []

    def _save_index(self, index: List[Dict[str, Any]]) -> None:
        """保存快照索引"""
        tmp_file = self.index_file.with_suffix('.tmp')
        with open(tmp_file, 'w', encoding='utf-8') as f:
            json.dump(index, f, indent=2)
        tmp_file.replace(self.index_file)

    def _get_snapshot_path(self, snapshot_id: str) -> Path:
        """获取快照文件路径"""
        return self.snapshots_dir / f"{snapshot_id}.json"

    def generate_snapshot_id(self) -> str:
        """生成唯一的快照ID"""
        return uuid.uuid4().hex[:16]

    def save_snapshot(
        self,
        source_path: str,
        file_tree: FileTree,
        new_blocks: int = 0,
        new_bytes: int = 0,
        description: str = "",
    ) -> Snapshot:
        """
        创建并保存快照
        
        Args:
            source_path: 源目录路径
            file_tree: 文件树
            new_blocks: 新增块数量
            new_bytes: 新增字节数
            description: 快照描述
            
        Returns:
            创建的Snapshot对象
        """
        snapshot_id = self.generate_snapshot_id()
        timestamp = time.time()

        info = SnapshotInfo(
            id=snapshot_id,
            timestamp=timestamp,
            source_path=source_path,
            file_count=file_tree.file_count,
            total_size=file_tree.total_size,
            new_blocks=new_blocks,
            new_bytes=new_bytes,
            description=description,
        )

        snapshot = Snapshot(info=info, file_tree=file_tree)
        snapshot_data = snapshot.to_dict()

        snap_path = self._get_snapshot_path(snapshot_id)
        tmp_file = snap_path.with_suffix('.tmp')
        with open(tmp_file, 'w', encoding='utf-8') as f:
            json.dump(snapshot_data, f, indent=2)
        tmp_file.replace(snap_path)

        index = self._load_index()
        index.append(info.to_dict())
        index.sort(key=lambda x: x['timestamp'])
        self._save_index(index)

        return snapshot

    def load_snapshot(self, snapshot_id: str) -> Optional[Snapshot]:
        """
        加载快照
        
        Args:
            snapshot_id: 快照ID
            
        Returns:
            Snapshot对象，如果不存在返回None
        """
        snap_path = self._get_snapshot_path(snapshot_id)
        if not snap_path.exists():
            return None

        try:
            with open(snap_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return Snapshot.from_dict(data)
        except (json.JSONDecodeError, KeyError):
            return None

    def list_snapshots(self) -> List[SnapshotInfo]:
        """
        列出所有快照信息（按时间排序）
        
        Returns:
            快照信息列表
        """
        index = self._load_index()
        return [SnapshotInfo.from_dict(item) for item in index]

    def get_latest_snapshot(self) -> Optional[SnapshotInfo]:
        """获取最新的快照"""
        snapshots = self.list_snapshots()
        if snapshots:
            return snapshots[-1]
        return None

    def get_snapshot_info(self, snapshot_id: str) -> Optional[SnapshotInfo]:
        """获取快照元信息"""
        for info in self.list_snapshots():
            if info.id == snapshot_id:
                return info
        return None

    def delete_snapshot(self, snapshot_id: str) -> bool:
        """
        删除快照
        
        Args:
            snapshot_id: 快照ID
            
        Returns:
            True表示删除成功
        """
        snap_path = self._get_snapshot_path(snapshot_id)
        if not snap_path.exists():
            return False

        snap_path.unlink()

        index = self._load_index()
        index = [item for item in index if item['id'] != snapshot_id]
        self._save_index(index)

        return True

    def get_all_referenced_blocks(self) -> Set[str]:
        """
        获取所有快照引用的块哈希集合
        
        Returns:
            块哈希集合
        """
        all_blocks = set()
        
        for info in self.list_snapshots():
            snapshot = self.load_snapshot(info.id)
            if snapshot:
                all_blocks.update(snapshot.get_all_block_hashes())
        
        return all_blocks

    def get_block_references(self) -> Dict[str, int]:
        """
        获取每个块被多少快照引用
        
        Returns:
            {block_hash: ref_count} 映射
        """
        refs = {}
        
        for info in self.list_snapshots():
            snapshot = self.load_snapshot(info.id)
            if snapshot:
                for block_hash in snapshot.get_all_block_hashes():
                    refs[block_hash] = refs.get(block_hash, 0) + 1
        
        return refs

    def find_snapshot_by_id_or_prefix(self, id_prefix: str) -> Optional[str]:
        """
        通过ID或ID前缀查找快照
        
        Args:
            id_prefix: 快照ID或前缀
            
        Returns:
            完整的快照ID，如果没有找到或有多个匹配返回None
        """
        snapshots = self.list_snapshots()
        matches = [s.id for s in snapshots if s.id.startswith(id_prefix)]
        
        if len(matches) == 1:
            return matches[0]
        return None
