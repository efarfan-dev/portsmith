"""Entry point packaged inside a project-specific, standard-library Python capture kit."""
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile
from zipfile import ZipFile


def host_platform():
    os_name = {'Darwin':'macos', 'Linux':'linux', 'Windows':'windows'}.get(platform.system())
    machine = platform.machine().lower()
    return dict(os=os_name, cpu={'aarch64':'arm64', 'amd64':'x86_64'}.get(machine, machine))


def capture(kit, root, plan):
    from portable_format import observations, observation_names, seal, validate_case_names
    from tools.ci.project_execution import environment
    from tools.ci.project_process import capture as run
    from backend.app import project_ci as ci
    expected = plan['baseline']['platform']
    if host_platform() != expected:
        raise ValueError('Run this kit on ' + expected['os'] + ' / ' + expected['cpu'] +
                         ', or change the original OS and CPU in Baseline and download a new kit.')
    source = root / 'source'
    def source_inventory():
        return {p.relative_to(source).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                for p in source.rglob('*') if p.is_file()}
    if source_inventory() != plan['files']:
        raise ValueError('Source files differ from this kit. Download it again from the original project revision.')
    config = plan['configuration']
    for name in ('build','home','conan-home','ir','harnesses','package-cache'):
        (root/name).mkdir()
    for mode in config.get('build_modes', []):
        (root/'build'/mode['name']).mkdir()
    for harness in config.get('test_harnesses', []):
        for name, content in harness['files'].items():
            dest = root/'harnesses'/harness['name']/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(base64.b64decode(content,validate=True))
    env = {k:v for k,v in environment(root).items() if not k.startswith('GITHUB_')}
    if config['dependencies']['manager'] == 'conan':
        import re
        version = run(['clang','--version'], seconds=15, env=env)['stdout'].decode()
        major = int(re.search(r'clang version (\d+)', version).group(1))
        (root/'conan-profile').write_text(ci.conan_profile(expected, config, major))
    if any(step['name']=='dependency-package-install' for step in plan['commands']):
        (root/'package-manifest').mkdir()
        shutil.copyfile(source/'vcpkg.json', root/'package-manifest/vcpkg.json')
    stages = []
    for step in plan['commands']:
        phase = step['phase']
        argv = list(step['argv'])
        for i, argument in enumerate(argv):
            if phase == 'check' and i and argv[0] != 'ctest':
                continue  # Arguments to the user's program are frozen inputs.
            argv[i] = argument.replace(plan['worker_root'],root.as_posix())
        print('Running ' + step['name'], flush=True)
        result = run(argv, data=step['stdin'].encode(), seconds=plan['limits'][phase],
                     limit=plan['output_limit'], env=env, cwd=kit)
        stage = dict(step, **result)
        for key in ('stdout','stderr'):
            stage[key] = result[key].decode()
        if phase != 'check' and result['exit_code'] or result['reason'] or not result['child_reaped'] or result['exit_code'] < 0:
            raise ValueError(step['name'] + ' failed. ' + (result['reason'] or stage['stderr'][-1200:] or stage['stdout'][-1200:]))
        if phase == 'check' and ('--output-junit' in argv):
            junit = Path(argv[-1])
            if not junit.is_file() or junit.is_symlink() or junit.stat().st_size > 262144 or result['exit_code']:
                raise ValueError('The original CTest suite did not pass. Fix the original environment and run the kit again.')
            stage['ctest_junit'] = junit.read_text(encoding='utf-8')
        if phase == 'check' and ((config['sanitizers'] and 'runtime error:' in stage['stderr']) or
                               (result['exit_code'] and (plan['program_is_test'] or step['argv'][0].find('/harness-') >= 0))):
            raise ValueError('The original check ' + step['name'] + ' failed. Inspect the original test or sanitizer result.')
        stages.append(stage)
    if source_inventory() != plan['files']:
        raise ValueError('A build or check changed the original source. Restore the source and capture again.')
    executable = ci.executable_name(config['build']['executable'], expected)
    rows = observations(stages,plan['baseline']['checks'],root.as_posix(),shutil.which('cmake'),executable)
    validate_case_names(plan.get('baseline_cases'), observation_names(rows))
    return seal(dict(plan['baseline'], origin={'kind':'original-machine'}, observations=rows))


def main():
    with tempfile.TemporaryDirectory(prefix='mc-baseline-') as folder:
        kit = Path(folder)
        entry = Path(sys.argv[0]).resolve()
        if entry.suffix == '.pyz':
            with ZipFile(entry) as archive:
                archive.extractall(kit)
        else:
            for name in ('source', 'backend', 'tools'):
                shutil.copytree(entry.parent / name, kit / name)
            for name in ('portable_format.py', 'capture-plan.json'):
                shutil.copyfile(entry.parent / name, kit / name)
        root = kit/'capture'
        root.mkdir()
        (kit/'source').rename(root/'source')
        sys.path.insert(0,str(kit))
        plan = json.loads((kit/'capture-plan.json').read_text(encoding='utf-8'))
        result = capture(kit,root,plan)
    destination = Path.cwd()/plan['output']
    with tempfile.NamedTemporaryFile(mode='w', dir=destination.parent, delete=False, encoding='utf-8') as handle:
        json.dump(result,handle,ensure_ascii=False,indent=2)
        handle.write('\n')
    os.replace(handle.name,destination)
    print('Saved ' + str(destination))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        sys.exit('Baseline capture stopped: ' + str(error))
