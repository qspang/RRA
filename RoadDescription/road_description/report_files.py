"""Report filenames shared by the workbench and the local delivery directory."""
import json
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


def route_documents(job):
    routes = job.get('routes') or []
    if routes and all(r.get('name') for r in routes):
        names={r['id']:r['name'] for r in routes}
    else:
        names={'upper':'北方案','lower':'南方案'}
    chosen=job.get('recommended_scheme_id')
    if chosen in names:
        return {chosen:names[chosen]}
    return names


def job_groups(job):
    routes = route_documents(job)
    stems = [f'agents/route_compliance/{sid}/{name}_路径合规性分析' for sid,name in routes.items()]
    result = dict(GROUPS, compliance=('route_compliance',stems))
    if any(sid.startswith('route') for sid in routes):
        result['assembly'] = ('assembly',['agents/assembly/完整报告_多方案路径分析'])
    return result


def document_paths(job):
    groups = job_groups(job)
    paths = {k:groups[k][1][0]+'.docx' for k in ('description','comparison','assembly')}
    paths.update({sid:stem+'.docx' for sid,stem in zip(route_documents(job),groups['compliance'][1])})
    return paths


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

        inventory = destination.parent/('.'+destination.name+'-文件清单.json')
        previous_names = set(json.loads(inventory.read_text())) if inventory.exists() else set()
        previous_names.update(name+ext for names in DELIVERY_NAMES.values() for name in names for ext in ('.pdf','.docx'))
        previous = Path(temp)/'previous'
        if destination.is_symlink():
            destination.rename(previous)
        elif destination.exists():
            # Only replace the directory maintained by the publisher.
            if not destination.is_dir() or any(
                (p.name not in files and p.name not in previous_names) or (not p.is_file() and not p.is_symlink())
                for p in destination.iterdir()
            ):
                raise FileExistsError(f'成稿目录含其他内容：{destination}')
            destination.rename(previous)
        try:
            pending.rename(destination)
            from .io import write_json
            write_json(inventory, sorted(files))
        except OSError:
            if destination.exists():
                destination.rename(pending)
            if previous.exists() or previous.is_symlink():
                previous.rename(destination)
            raise


def publish_workbench_files(folder):
    """Publish portable PDF and Word files for the job and the latest delivery."""
    folder = Path(folder)
    files = {}
    from .io import read_json
    job = read_json(folder/'job.json') if (folder/'job.json').exists() else {}
    names = dict(DELIVERY_NAMES, compliance=[name+'合规分析' for name in route_documents(job).values()])
    for group, (plugin, stems) in job_groups(job).items():
        if not (folder/'output'/'agents'/plugin/'result.json').is_file():
            return False
        for stem, name in zip(stems, names[group]):
            for ext in ('.pdf', '.docx'):
                source = folder/'output'/(stem+ext)
                if not source.is_file() or source.stat().st_size == 0:
                    return False
                files[name+ext] = source
    _copy_delivery(files, folder/'成稿')
    if job.get('status') != 'review_required':
        _copy_delivery(files, folder.parent.parent/'最近成稿')
    return True
