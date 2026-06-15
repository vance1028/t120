"""
命令行接口
整合所有备份工具命令
"""

import argparse
import sys
import os

from . import __version__
from .commands.backup import init_repo, backup_directory
from .commands.restore import restore_snapshot
from .commands.list import list_snapshots
from .commands.diff import compare_snapshots
from .commands.verify import verify_repo
from .commands.prune import delete_snapshots, prune_repo
from .commands.stats import get_stats


def get_default_repo() -> str:
    """获取默认仓库路径"""
    return os.environ.get('DEDUPE_BACKUP_REPO', './backup_repo')


def main():
    parser = argparse.ArgumentParser(
        prog='ddbackup',
        description='本地去重备份工具 - 基于内容定义分块的增量备份系统',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  ddbackup init --repo ./my_backup
  ddbackup backup --repo ./my_backup --source /important/files
  ddbackup list --repo ./my_backup
  ddbackup restore --repo ./my_backup --snapshot abc123 --target /restore/here
  ddbackup diff --repo ./my_backup --from abc123 --to def456
  ddbackup verify --repo ./my_backup
  ddbackup stats --repo ./my_backup
  ddbackup delete --repo ./my_backup --snapshot abc123
        """
    )

    parser.add_argument('-v', '--version', action='version', version=f'ddbackup {__version__}')

    subparsers = parser.add_subparsers(dest='command', help='可用命令')

    init_parser = subparsers.add_parser('init', help='初始化备份仓库')
    init_parser.add_argument('--repo', help='仓库路径', default=get_default_repo())

    backup_parser = subparsers.add_parser('backup', help='备份目录到仓库')
    backup_parser.add_argument('--repo', help='仓库路径', default=get_default_repo())
    backup_parser.add_argument('--source', required=True, help='要备份的源目录')
    backup_parser.add_argument('--description', help='快照描述', default='')
    backup_parser.add_argument('-v', '--verbose', action='store_true', help='显示详细信息')

    restore_parser = subparsers.add_parser('restore', help='从快照恢复')
    restore_parser.add_argument('--repo', help='仓库路径', default=get_default_repo())
    restore_parser.add_argument('--snapshot', required=True, help='快照ID或前缀')
    restore_parser.add_argument('--target', required=True, help='恢复目标目录')
    restore_parser.add_argument('--overwrite', action='store_true', help='覆盖已存在的文件')
    restore_parser.add_argument('-v', '--verbose', action='store_true', help='显示详细信息')

    list_parser = subparsers.add_parser('list', help='列出所有快照')
    list_parser.add_argument('--repo', help='仓库路径', default=get_default_repo())
    list_parser.add_argument('-v', '--verbose', action='store_true', help='显示详细信息')

    diff_parser = subparsers.add_parser('diff', help='比较两个快照')
    diff_parser.add_argument('--repo', help='仓库路径', default=get_default_repo())
    diff_parser.add_argument('--from', dest='snapshot1', required=True, help='较早的快照ID')
    diff_parser.add_argument('--to', dest='snapshot2', required=True, help='较新的快照ID')
    diff_parser.add_argument('-v', '--verbose', action='store_true', help='显示详细信息')

    verify_parser = subparsers.add_parser('verify', help='校验仓库完整性')
    verify_parser.add_argument('--repo', help='仓库路径', default=get_default_repo())
    verify_parser.add_argument('--fast', action='store_true', help='快速校验（不检查块内容）')
    verify_parser.add_argument('-v', '--verbose', action='store_true', help='显示详细信息')

    delete_parser = subparsers.add_parser('delete', help='删除快照')
    delete_parser.add_argument('--repo', help='仓库路径', default=get_default_repo())
    delete_parser.add_argument('--snapshot', required=True, action='append', help='要删除的快照ID（可多次指定）')
    delete_parser.add_argument('--no-prune', action='store_true', help='不进行垃圾回收')
    delete_parser.add_argument('-v', '--verbose', action='store_true', help='显示详细信息')

    prune_parser = subparsers.add_parser('prune', help='按策略清理旧快照')
    prune_parser.add_argument('--repo', help='仓库路径', default=get_default_repo())
    prune_parser.add_argument('--keep-last', type=int, default=0, help='保留最新的N个快照')
    prune_parser.add_argument('--keep-days', type=int, default=0, help='保留最近N天内的快照')
    prune_parser.add_argument('-v', '--verbose', action='store_true', help='显示详细信息')

    stats_parser = subparsers.add_parser('stats', help='查看仓库统计信息')
    stats_parser.add_argument('--repo', help='仓库路径', default=get_default_repo())
    stats_parser.add_argument('-v', '--verbose', action='store_true', help='显示详细信息')

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 1

    try:
        if args.command == 'init':
            init_repo(args.repo)
            print(f"✓ 仓库已初始化: {args.repo}")

        elif args.command == 'backup':
            snapshot = backup_directory(
                args.repo,
                args.source,
                description=args.description,
                verbose=args.verbose,
            )
            if not args.verbose:
                print(f"✓ 备份完成，快照ID: {snapshot.info.id}")
                print(f"  新增: {snapshot.info.new_blocks} 个块, {format_size(snapshot.info.new_bytes)}")

        elif args.command == 'restore':
            restore_snapshot(
                args.repo,
                args.snapshot,
                args.target,
                overwrite=args.overwrite,
                verbose=args.verbose,
            )
            if not args.verbose:
                print(f"✓ 恢复完成")

        elif args.command == 'list':
            list_snapshots(args.repo, verbose=True)

        elif args.command == 'diff':
            compare_snapshots(
                args.repo,
                args.snapshot1,
                args.snapshot2,
                verbose=args.verbose if args.verbose else True,
            )

        elif args.command == 'verify':
            verify_repo(
                args.repo,
                check_data=not args.fast,
                verbose=args.verbose,
            )

        elif args.command == 'delete':
            delete_snapshots(
                args.repo,
                args.snapshot,
                prune=not args.no_prune,
                verbose=args.verbose,
            )

        elif args.command == 'prune':
            import time
            keep_before = 0
            if args.keep_days > 0:
                keep_before = time.time() - args.keep_days * 86400

            prune_repo(
                args.repo,
                keep_last=args.keep_last,
                keep_before=keep_before,
                verbose=args.verbose,
            )

        elif args.command == 'stats':
            get_stats(
                args.repo,
                verbose=args.verbose if args.verbose else True,
            )

        return 0

    except Exception as e:
        print(f"错误: {e}", file=sys.stderr)
        return 1


def format_size(size: int) -> str:
    """格式化文件大小为可读字符串"""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size < 1024.0:
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} PB"


if __name__ == '__main__':
    sys.exit(main())
