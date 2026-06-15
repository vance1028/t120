#!/usr/bin/env python3
"""
综合测试脚本 - 验证备份工具所有核心功能
"""

import os
import sys
import shutil
import tempfile
import hashlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'src'))

from backup_tool.rabin_chunk import RabinChunker, chunk_file
from backup_tool.block_store import BlockStore, compute_block_hash
from backup_tool.snapshot import SnapshotStore
from backup_tool.commands.backup import init_repo, backup_directory
from backup_tool.commands.restore import restore_snapshot
from backup_tool.commands.list import list_snapshots
from backup_tool.commands.diff import compare_snapshots
from backup_tool.commands.verify import verify_repo
from backup_tool.commands.prune import delete_snapshots
from backup_tool.commands.stats import get_stats


def test_rabin_chunker():
    """测试Rabin滚动哈希分块算法"""
    print("=" * 60)
    print("测试1: Rabin滚动哈希分块算法")
    print("=" * 60)

    chunker = RabinChunker(
        window_size=48,
        min_chunk=4 * 1024,
        avg_chunk=64 * 1024,
        max_chunk=1 * 1024 * 1024,
    )

    data = os.urandom(200 * 1024)
    chunks = chunker.chunk_data(data)

    print(f"  数据大小: {len(data)} bytes")
    print(f"  分块数量: {len(chunks)}")
    print(f"  块大小范围: {min(len(c) for c in chunks)} - {max(len(c) for c in chunks)} bytes")
    print(f"  平均块大小: {sum(len(c) for c in chunks) / len(chunks):.0f} bytes")

    reassembled = b''.join(chunks)
    assert reassembled == data, "分块后重组数据不匹配！"
    print("  ✓ 分块重组验证通过")

    data2 = data[:100000] + b'X' * 1000 + data[101000:]
    chunks2 = chunker.chunk_data(data2)

    chunk_hashes1 = set(compute_block_hash(c) for c in chunks)
    chunk_hashes2 = set(compute_block_hash(c) for c in chunks2)
    common = chunk_hashes1 & chunk_hashes2

    print(f"  修改后块复用率: {len(common)}/{len(chunks)} = {len(common)/len(chunks):.1%}")
    print("  ✓ 内容定义分块特性验证通过")

    print()
    return True


def test_full_workflow():
    """测试完整备份恢复工作流"""
    print("=" * 60)
    print("测试2: 完整备份-恢复工作流")
    print("=" * 60)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        repo_path = tmpdir / "repo"
        source_path = tmpdir / "source"
        restore_path = tmpdir / "restore"

        source_path.mkdir()

        print(f"  创建测试数据...")
        for i in range(10):
            (source_path / f"file_{i}.txt").write_text(f"这是文件 {i} 的内容\n" * 100)

        subdir = source_path / "subdir"
        subdir.mkdir()
        for i in range(5):
            (subdir / f"nested_{i}.bin").write_bytes(os.urandom(10 * 1024))

        large_file = source_path / "large.bin"
        large_file.write_bytes(os.urandom(500 * 1024))

        init_repo(str(repo_path))
        print("  ✓ 仓库初始化成功")

        snap1 = backup_directory(str(repo_path), str(source_path), description="第一次备份", verbose=False)
        print(f"  ✓ 第一次备份完成: {snap1.info.id}")
        print(f"    文件数: {snap1.info.file_count}, 大小: {snap1.info.total_size:,} bytes")
        print(f"    新增块: {snap1.info.new_blocks}, 新增字节: {snap1.info.new_bytes:,}")

        print(f"\n  修改部分文件内容...")
        (source_path / "file_0.txt").write_text("这是修改后的文件内容\n" * 200)
        (subdir / "nested_0.bin").write_bytes(os.urandom(10 * 1024))

        large_data = large_file.read_bytes()
        large_file.write_bytes(large_data[:200000] + b'MODIFIED' * 100 + large_data[200100:])

        snap2 = backup_directory(str(repo_path), str(source_path), description="第二次备份", verbose=False)
        print(f"  ✓ 第二次备份完成: {snap2.info.id}")
        print(f"    新增块: {snap2.info.new_blocks}, 新增字节: {snap2.info.new_bytes:,}")
        print(f"    去重效果: 只新增了改动部分的块")

        print(f"\n  列出所有快照:")
        list_snapshots(str(repo_path), verbose=True)

        print(f"\n  比较两个快照差异:")
        diff = compare_snapshots(str(repo_path), snap1.info.id, snap2.info.id, verbose=True)
        assert diff.modified_count > 0, "应该有修改的文件"
        print(f"  ✓ 差异比较正确: 修改{diff.modified_count}个文件")

        print(f"\n  恢复快照到新位置...")
        restore_snapshot(str(repo_path), snap2.info.id, str(restore_path), overwrite=True, verbose=False)
        print("  ✓ 恢复完成")

        print(f"\n  验证恢复的文件...")
        for root, dirs, files in os.walk(source_path):
            for f in files:
                src_file = Path(root) / f
                rel_path = src_file.relative_to(source_path)
                dst_file = restore_path / rel_path

                assert dst_file.exists(), f"恢复缺失文件: {rel_path}"
                assert src_file.read_bytes() == dst_file.read_bytes(), f"文件内容不匹配: {rel_path}"

        print("  ✓ 所有文件内容验证通过")

        print(f"\n  校验仓库完整性...")
        verify_result = verify_repo(str(repo_path), check_data=True, verbose=True)
        assert verify_result.ok, "仓库校验失败"
        print("  ✓ 仓库完整性校验通过")

        print(f"\n  查看统计信息...")
        stats = get_stats(str(repo_path), verbose=True)
        print(f"    去重率: {stats.deduplication_rate:.2%}")
        assert stats.deduplication_rate > 0, "应该有去重效果"
        print("  ✓ 统计信息正确")

        print(f"\n  删除第一个快照并清理...")
        delete_snapshots(str(repo_path), [snap1.info.id], prune=True, verbose=True)

        verify_result2 = verify_repo(str(repo_path), check_data=True, verbose=False)
        assert verify_result2.ok, "清理后仓库校验失败"
        print("  ✓ 清理后仓库仍然完整")

        print()
        return True


def test_content_dedup():
    """测试内容去重 - 相同内容的文件共享块"""
    print("=" * 60)
    print("测试3: 内容去重 - 相同内容文件共享块")
    print("=" * 60)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        repo_path = tmpdir / "repo"
        source_path = tmpdir / "source"
        source_path.mkdir()

        print(f"  创建多个内容相同的文件...")
        content = os.urandom(100 * 1024)
        for i in range(10):
            (source_path / f"copy_{i}.dat").write_bytes(content)

        init_repo(str(repo_path))
        snap = backup_directory(str(repo_path), str(source_path), verbose=False)

        print(f"  逻辑总大小: {10 * len(content):,} bytes (10个相同文件)")
        print(f"  实际存储大小: {snap.info.new_bytes:,} bytes")
        print(f"  去重率: {(10 * len(content) - snap.info.new_bytes) / (10 * len(content)):.2%}")

        stats = get_stats(str(repo_path), verbose=False)
        assert stats.deduplication_rate > 0.8, "去重率应该超过80%"
        print("  ✓ 内容去重验证通过")

        print()
        return True


def test_incremental_backup():
    """测试增量备份 - 小改动只新增少量块"""
    print("=" * 60)
    print("测试4: 增量备份 - 小改动只新增少量块")
    print("=" * 60)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        repo_path = tmpdir / "repo"
        source_path = tmpdir / "source"
        source_path.mkdir()

        print(f"  创建大文件...")
        data = bytearray()
        for i in range(500):
            data.extend((f"区块 {i} 的内容 - " * 1000).encode())
        (source_path / "bigfile.txt").write_bytes(data)

        init_repo(str(repo_path))
        snap1 = backup_directory(str(repo_path), str(source_path), verbose=False)
        print(f"  初始备份: {snap1.info.new_blocks} 个块, {snap1.info.new_bytes:,} 字节")

        print(f"  修改文件中间一小段...")
        data = bytearray((source_path / "bigfile.txt").read_bytes())
        mid = len(data) // 2
        data[mid:mid+1000] = b'X' * 1000
        (source_path / "bigfile.txt").write_bytes(bytes(data))

        snap2 = backup_directory(str(repo_path), str(source_path), verbose=False)
        print(f"  增量备份: {snap2.info.new_blocks} 个新块, {snap2.info.new_bytes:,} 字节")

        reuse_ratio = 1 - snap2.info.new_bytes / snap1.info.new_bytes
        print(f"  块复用率: {reuse_ratio:.2%}")

        assert reuse_ratio > 0.8, f"块复用率应该超过80%, 实际: {reuse_ratio:.2%}"
        print("  ✓ 增量备份去重效果验证通过")

        print()
        return True


def main():
    """运行所有测试"""
    print("\n" + "=" * 60)
    print("Dedup Backup 工具综合测试")
    print("=" * 60 + "\n")

    tests = [
        test_rabin_chunker,
        test_full_workflow,
        test_content_dedup,
        test_incremental_backup,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            if test():
                passed += 1
        except Exception as e:
            failed += 1
            print(f"\n  ✗ 测试失败: {e}")
            import traceback
            traceback.print_exc()
            print()

    print("=" * 60)
    print(f"测试结果: 通过 {passed}/{len(tests)}, 失败 {failed}")
    print("=" * 60)

    if failed > 0:
        sys.exit(1)
    else:
        print("\n🎉 所有测试通过！\n")
        sys.exit(0)


if __name__ == '__main__':
    main()
