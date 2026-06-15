"""
文件树遍历和元信息收集模块
"""

import os
import stat
import time
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field, asdict
import platform


@dataclass
class FileInfo:
    """文件元信息"""
    path: str
    name: str
    type: str
    size: int
    mtime: float
    atime: float
    ctime: float
    mode: int
    uid: int
    gid: int
    blocks: List[str] = field(default_factory=list)
    content_hash: str = ""
    target: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'FileInfo':
        return cls(**data)


@dataclass
class DirectoryInfo:
    """目录元信息"""
    path: str
    name: str
    mtime: float
    atime: float
    ctime: float
    mode: int
    uid: int
    gid: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'DirectoryInfo':
        return cls(**data)


@dataclass
class FileTree:
    """完整的文件树结构"""
    root_path: str
    files: Dict[str, FileInfo] = field(default_factory=dict)
    directories: Dict[str, DirectoryInfo] = field(default_factory=dict)
    total_size: int = 0
    file_count: int = 0
    dir_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            'root_path': self.root_path,
            'files': {k: v.to_dict() for k, v in self.files.items()},
            'directories': {k: v.to_dict() for k, v in self.directories.items()},
            'total_size': self.total_size,
            'file_count': self.file_count,
            'dir_count': self.dir_count,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'FileTree':
        tree = cls(
            root_path=data['root_path'],
            total_size=data.get('total_size', 0),
            file_count=data.get('file_count', 0),
            dir_count=data.get('dir_count', 0),
        )
        for k, v in data['files'].items():
            tree.files[k] = FileInfo.from_dict(v)
        for k, v in data['directories'].items():
            tree.directories[k] = DirectoryInfo.from_dict(v)
        return tree

    def get_all_block_hashes(self) -> List[str]:
        """获取所有文件引用的块哈希"""
        hashes = []
        for file_info in self.files.values():
            hashes.extend(file_info.blocks)
        return hashes


def _get_file_metadata(filepath: Path, rel_path: str) -> Optional[FileInfo]:
    """
    获取文件元信息"""
    try:
        st = filepath.stat()
    except (OSError, PermissionError):
        return None

    name = filepath.name
    file_type = 'file'
    target = ''

    if filepath.is_symlink():
        file_type = 'symlink'
        try:
            target = os.readlink(str(filepath))
        except OSError:
            target = ''
    elif filepath.is_dir():
        file_type = 'directory'
    elif filepath.is_socket():
        file_type = 'socket'
    elif filepath.is_fifo():
        file_type = 'fifo'
    elif stat.S_ISBLK(st.st_mode):
        file_type = 'blockdev'
    elif stat.S_ISCHR(st.st_mode):
        file_type = 'chardev'

    return FileInfo(
        path=rel_path,
        name=name,
        type=file_type,
        size=st.st_size,
        mtime=st.st_mtime,
        atime=st.st_atime,
        ctime=st.st_ctime,
        mode=st.st_mode,
        uid=st.st_uid,
        gid=st.st_gid,
    )


def _get_dir_metadata(dirpath: Path, rel_path: str) -> Optional[DirectoryInfo]:
    """获取目录元信息"""
    try:
        st = dirpath.stat()
    except (OSError, PermissionError):
        return None

    return DirectoryInfo(
        path=rel_path,
        name=dirpath.name,
        mtime=st.st_mtime,
        atime=st.st_atime,
        ctime=st.st_ctime,
        mode=st.st_mode,
        uid=st.st_uid,
        gid=st.st_gid,
    )


def walk_directory(root_path: str, exclude_patterns: Optional[List[str]] = None) -> FileTree:
    """
    遍历目录，收集所有文件和目录信息
    
    Args:
        root_path: 根目录路径
        exclude_patterns: 排除模式列表（glob模式）
        
    Returns:
        FileTree对象
    """
    root = Path(root_path).resolve()
    tree = FileTree(root_path=str(root))

    if not root.exists():
        raise FileNotFoundError(f"目录不存在: {root_path}")
    
    if not root.is_dir():
        raise NotADirectoryError(f"不是目录: {root_path}")

    for dirpath, dirnames, filenames in os.walk(root):
        current_dir = Path(dirpath)
        rel_dir = str(current_dir.relative_to(root)) if current_dir != root else '.'
        if rel_dir == '.':
            rel_dir = ''

        dir_info = _get_dir_metadata(current_dir, rel_dir)
        if dir_info and rel_dir:
            tree.directories[rel_dir] = dir_info
            tree.dir_count += 1

        for filename in filenames:
            filepath = current_dir / filename
            rel_path = str(filepath.relative_to(root))
            
            file_info = _get_file_metadata(filepath, rel_path)
            if file_info:
                if file_info.type == 'file':
                    tree.total_size += file_info.size
                    tree.file_count += 1
                tree.files[rel_path] = file_info

    return tree


def restore_metadata(target_path: str, file_info: FileInfo) -> bool:
    """
    恢复文件元信息
    
    Args:
        target_path: 目标文件路径
        file_info: 文件元信息
        
    Returns:
        True表示成功
    """
    try:
        if platform.system() != 'Windows':
            try:
                os.chown(target_path, file_info.uid, file_info.gid)
            except (OSError, PermissionError):
                pass
        
        try:
            os.chmod(target_path, stat.S_IMODE(file_info.mode))
        except OSError:
            pass

        try:
            os.utime(target_path, (file_info.atime, file_info.mtime))
        except OSError:
            pass
            
        return True
    except Exception:
        return False


def restore_dir_metadata(target_path: str, dir_info: DirectoryInfo) -> bool:
    """
    恢复目录元信息
    
    Args:
        target_path: 目标目录路径
        dir_info: 目录元信息
        
    Returns:
        True表示成功
    """
    try:
        if platform.system() != 'Windows':
            try:
                os.chown(target_path, dir_info.uid, dir_info.gid)
            except (OSError, PermissionError):
                pass
        
        try:
            os.chmod(target_path, stat.S_IMODE(dir_info.mode))
        except OSError:
            pass

        try:
            os.utime(target_path, (dir_info.atime, dir_info.mtime))
        except OSError:
            pass
            
        return True
    except Exception:
        return False
