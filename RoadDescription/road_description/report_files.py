"""Report filenames shared by the workbench and the local delivery directory."""
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory


GROUPS = {
    'description': ('route_description', ['路径方案描述_联调样章']),
    'comparison': ('route_comparison', ['agents/route_comparison/路径方案比选']),
    'compliance': ('route_compliance', ['agents/route_compliance/upper/北方案_路径合规性分析',
                                       'agents/route_compliance/lower/南方案_路径合规性分析']),
    'assembly': ('assembly', ['agents/assembly/完整报告_路径描述_方案比选_南北方案合规分析']),
}

DELIVERY_NAMES = {
    'description': ['路径描述'],
    'comparison': ['路径方案比选'],
    'compliance': ['北方案合规分析', '南方案合规分析'],
    'assembly': ['完整报告'],
}


def _copy_delivery(files, destination):
    """Stage complete, independent copies before replacing the generated directory."""
    with TemporaryDirectory(dir=destination.parent, prefix='.report-export-') as temp:
        pending = Path(temp)/'new'
        pending.mkdir()
        for name, source in files.items():
            target = pending/name
            shutil.copy2(source, target)
            if target.stat().st_size == 0:
                raise OSError(f'成稿文件为空：{source}')

        previous = Path(temp)/'previous'
        if destination.is_symlink():
            destination.rename(previous)
        elif destination.exists():
            # Only replace the directory maintained by the publisher.
            if not destination.is_dir() or any(
                p.name not in files or (not p.is_file() and not p.is_symlink())
                for p in destination.iterdir()
            ):
                raise FileExistsError(f'成稿目录含其他内容：{destination}')
            destination.rename(previous)
        try:
            pending.rename(destination)
        except OSError:
            if previous.exists() or previous.is_symlink():
                previous.rename(destination)
            raise


def publish_workbench_files(folder):
    """Publish portable PDF and Word files for the job and the latest delivery."""
    folder = Path(folder)
    files = {}
    for group, (plugin, stems) in GROUPS.items():
        if not (folder/'output'/'agents'/plugin/'result.json').is_file():
            return False
        for stem, name in zip(stems, DELIVERY_NAMES[group]):
            for ext in ('.pdf', '.docx'):
                source = folder/'output'/(stem+ext)
                if not source.is_file() or source.stat().st_size == 0:
                    return False
                files[name+ext] = source
    _copy_delivery(files, folder/'成稿')
    _copy_delivery(files, folder.parent.parent/'最近成稿')
    return True
