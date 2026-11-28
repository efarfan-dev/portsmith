"""Remote-only producer for reviewed project data; no host-side project execution."""
import argparse
import base64
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import urllib.request
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from backend.app import project_ci as ci
from tools.ci.project_process import capture


def files(root, maximum=ci.LIMITS['artifact_bytes'], links=None):
    """Every file under root, by name. A link is never followed and never kept.

    A project's own build may make links: a shared library is built as libname.so.1.2 with
    libname.so pointing at it. Given `links`, each one is written there as "name -> target" and
    left out. Without it a link is refused, which is the rule for the source folder.
    """
    result={};total=0
    for folder,folders,names in os.walk(root,followlinks=False):
        folders.sort()
        for name in sorted(folders+names):
            p=Path(folder)/name
            if p.is_symlink():
                ci.require(links is not None,'Symbolic links are not admitted in retained evidence.')
                ci.require(len(links)<2048,'Evidence exceeds the reviewed storage bound.')
                links.append(p.relative_to(root).as_posix()+' -> '+os.readlink(p)[:512])
                if name in folders:folders.remove(name)
            elif name in names and p.is_file():
                total+=p.stat().st_size
                ci.require(total<=maximum and len(result)<2048,'Evidence exceeds the reviewed storage bound.')
                result[p.relative_to(root).as_posix()]=p.read_bytes()
    return dict(sorted(result.items()))


def source_now(root,submitted):
    """The source folder as it is now: the submitted files, and any the project's own build added.

    A build may write new files beside its source (a generated header). It may never change or
    remove a submitted one; the caller compares the first part with the reviewed manifest.
    """
    present=files(root/'source')
    return {n:raw for n,raw in present.items() if n in submitted},{n:raw for n,raw in present.items() if n not in submitted}


def environment(root,driver='clang'):
    """No user authentication or GitHub token is inherited by project commands.

    CC and CXX name the reviewed driver, so a build the project starts itself (an external project)
    is configured the same way as the project.
    """
    keep=('PATH','LANG','LC_ALL','SYSTEMROOT','TMPDIR','SDKROOT','DEVELOPER_DIR','TEMP','TMP','COMSPEC','SYSTEMDRIVE','WINDIR','INCLUDE','LIB','LIBPATH','WindowsSdkDir','WindowsSDKVersion','VCToolsInstallDir','VCToolsVersion','VSCMD_ARG_TGT_ARCH','ProgramFiles','ProgramFiles(x86)','ProgramW6432','PROCESSOR_ARCHITECTURE','NUMBER_OF_PROCESSORS','PATHEXT','VSINSTALLDIR','VCINSTALLDIR','UCRTVersion','UniversalCRTSdkDir')
    env={k:os.environ[k] for k in keep if k in os.environ}
    env.update(GITHUB_ACTIONS='true',GITHUB_REPOSITORY=ci.REPOSITORY,GITHUB_RUN_ATTEMPT='1',HOME=str(root/'home'),CONAN_HOME=str(root/'conan-home'),VCPKG_DISABLE_METRICS='1',CC='clang-cl' if driver=='clang-cl' else 'clang',CXX='clang-cl' if driver=='clang-cl' else 'clang++',UBSAN_OPTIONS='halt_on_error=1:print_stacktrace=1')
    if os.name == 'nt':
        for key, folder in [('USERPROFILE',root/'home'),('LOCALAPPDATA',root/'home/AppData/Local'),('APPDATA',root/'home/AppData/Roaming')]:
            folder.mkdir(parents=True,exist_ok=True)
            env[key]=str(folder)
    return env


def invoke(argv,env,stdin='',seconds=180):
    return capture(argv,data=stdin.encode(),seconds=seconds,limit=ci.LIMITS['output_bytes'],env=env)


def command_arguments(command):
    if os.name!='nt':
        import shlex
        return shlex.split(command)
    import ctypes as C
    from ctypes import wintypes as W
    shell=C.WinDLL('shell32');kernel=C.WinDLL('kernel32')
    shell.CommandLineToArgvW.argtypes=[W.LPCWSTR,C.POINTER(C.c_int)];shell.CommandLineToArgvW.restype=C.POINTER(W.LPWSTR)
    kernel.LocalFree.argtypes=[C.c_void_p]
    count=C.c_int();argv=shell.CommandLineToArgvW(command,C.byref(count))
    if not argv:raise ValueError('Windows compile command could not be parsed.')
    try:return [argv[i] for i in range(count.value)]
    finally:kernel.LocalFree(argv)


def clang_runtime_libpath(env,triple):
    """The folders of Clang's own runtime libraries (UBSan's among them), for a link CMake runs itself.

    Under clang-cl each object names the runtime it needs, and LLVM's manual says the linker
    (link.exe or lld-link) must then be helped to find Clang's resource folder; both read LIB.
    The clang and clang++ drivers add that folder themselves, which is why only clang-cl needs it.
    LLVM keeps them in lib/windows (names end in the CPU) or, in newer layouts, in lib/<triple>; only
    this runner's own triple is named, so a library of the same name for another CPU is never found.
    """
    observed=invoke(['clang','-print-resource-dir'],env,seconds=15)
    ci.require(observed['exit_code']==0 and not observed['reason'],'Clang did not report its resource folder.')
    base=Path(observed['stdout'].decode().strip())/'lib'
    return [str(d) for d in (base/triple,base/'windows') if d.is_dir()]


CLANG_NAMES=('clang','clang++','clang-17','clang++-17','clang-18','clang++-18','clang-20','clang++-20','clang.exe','clang++.exe')


def clang_driver(program):
    """Which Clang driver a compile command runs: 'clang', 'clang++' or 'clang-cl'; None for anything else.

    Usually the file name says so. On Windows, CMake can write the compiler by its short name: a
    real build recorded C:\\PROGRA~1\\LLVM\\bin\\CLANG_~1.EXE for clang++.exe, because '+' cannot
    appear in a short name. So a name of that short form, and only such a name, is settled by
    comparing the file itself with the Clang drivers this runner has. Any other name that does not
    say Clang is refused: on some machines a file called gcc is the very same file as clang.
    """
    name=re.split(r'[\\/]',program)[-1]
    found=re.fullmatch(r'(clang(?:\+\+|-cl)?)(?:-\d+)?(?:\.exe)?',name,re.I)
    if found:return found[1].lower()
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,6}~[0-9]{1,2}(?:\.exe)?',name,re.I):return None
    for kind in ('clang++','clang-cl','clang'):
        driver=shutil.which(kind)
        try:
            if driver and os.path.samefile(driver,program):return kind
        except OSError:pass
    return None


def ir_command(argv,output):
    """A compile command from CMake's database, changed to write LLVM IR to `output` instead of an object.

    clang-cl reads -S, -emit-llvm, -O0 and -o in its own way (it writes an object and links it), and
    CMake writes its object and debug-file options as /Fo and /Fd. So for clang-cl those are dropped,
    the IR options go through /clang:, and all of them come before a `--` that ends the options.
    """
    kind=clang_driver(argv[0])
    ci.require(kind, 'Compile database does not identify Clang/LLVM.')
    if kind=='clang-cl':
        args=[a for a in argv[1:] if a not in ('/c','-c','/FS','-FS','/showIncludes','-showIncludes') and not a.startswith(('/Fo','-Fo','/Fd','-Fd'))]
        at=args.index('--') if '--' in args else len(args)
        return [argv[0],*args[:at],'/clang:-S','/clang:-emit-llvm','/Od','/Z7','/clang:-o','/clang:'+str(output),*args[at:]]
    args=[];skip=False
    for arg in argv[1:]:
        if skip:skip=False;continue
        if arg in ('-o','-MF','-MT','-MQ'):skip=True;continue
        if arg in ('-c','-MD','-MMD','-MP'):continue
        args.append(arg)
    return [argv[0],*args,'-S','-emit-llvm','-O0','-g','-o',str(output)]


def emit_ir(root,mode=None,allowed=None):
    """Replay actual CMake compile database with Clang -S -emit-llvm.

    No shell commands or retained IR are used to build the target binary.
    Compiler arguments and LLVM output hashes are retained as diagnostic data.
    """
    import shlex
    build=root/'build'/mode if mode else root/'build'
    ir=root/'ir'/mode if mode else root/'ir'
    database=ci.decode((build/'compile_commands.json').read_bytes())
    ci.require(isinstance(database,list) and 0<len(database)<=ci.SOURCE_FILES,'No bounded CMake compile database was produced.')
    records=[]
    for i,item in enumerate(database):
        source=Path(item['file']).resolve()
        if not source.is_relative_to((root/'source').resolve()):
            continue
        if allowed is not None and source.relative_to((root/'source').resolve()).as_posix() not in allowed:continue
        argv=item.get('arguments') or command_arguments(item['command'])
        output=ir/('unit-'+str(i)+'.ll')
        command=ir_command(argv,output)
        result=capture(command,env=environment(root),cwd=item['directory'],seconds=ci.LIMITS['build_seconds'],limit=ci.LIMITS['output_bytes'])
        record=dict(argv=command,cwd=item['directory'],exit_code=result['exit_code'],reason=result['reason'],stdout=result['stdout'].decode(),stderr=result['stderr'].decode(),child_reaped=result['child_reaped'],llvm_sha256=ci.sha(output.read_bytes()) if output.exists() else None)
        records.append(record)
        print(ci.encode(record).decode(),end='')
        if record['exit_code'] or record['reason']:
            return 1
    ci.require(records,'No production source Clang compile commands were found.')
    (ir/'commands.json').write_bytes(ci.encode(records))
    return 0


def dependency_policy(root):
    graph=root/'resolved-graph.json'
    ci.require(graph.is_file() and graph.stat().st_size<=1048576,'Resolved dependency graph is missing or oversized.')
    value=ci.decode(graph.read_bytes());nodes=value.get('graph',{}).get('nodes',{})
    ci.require(isinstance(nodes,dict),'Resolved dependency graph has no package nodes.')
    packages=[]
    for node in nodes.values():
        if not node.get('ref'):continue
        ci.require((node.get('options') or {}).get('shared') not in (True,'True','true'),
            'Shared dependency '+str(node['ref'])+' needs runtime-library packaging, which this profile does not support. Review an existing static-library option or a supported configuration; no option was changed automatically.')
        packages.append({k:node.get(k) for k in ('ref','package_id','prev','settings','options','binary')})
    (root/'resolved-packages.json').write_bytes(ci.encode(packages))
    print(ci.encode(dict(state='Static dependency policy checked',packages=packages)).decode())
    return 0


def resolved_dependencies(root,manager):
    result=[]
    if manager=='conan' and (root/'resolved-packages.json').exists():
        result=ci.decode((root/'resolved-packages.json').read_bytes())
    elif manager=='vcpkg':
        for status in [*(root/'build').rglob('vcpkg/status'),*(root/'packages-installed').rglob('vcpkg/status')]:
            ci.require(not status.is_symlink() and status.stat().st_size<=1048576,'Unsafe dependency status evidence.')
            for paragraph in status.read_text().split('\n\n'):
                fields={}
                for line in paragraph.splitlines():
                    if ': ' in line and not line.startswith(' '):
                        key,value=line.split(': ',1);fields[key]=value
                if fields.get('Package') and fields.get('Status','').endswith('installed'):
                    result.append(dict(package=fields['Package'],version=fields.get('Version'),architecture=fields.get('Architecture'),feature=fields.get('Feature'),status_file=status.relative_to(root).as_posix()))
    return result


def package_cache(root, request, source, tools, original_files, original_report):
    plan = request['capture_plan']
    runner = plan['runner']
    if request['phase'] == 'target-verify' or not ci.cacheable_packages(source,runner['config'],plan['platform']):
        return None
    cache = root/'package-cache'
    cache.mkdir()
    manifest = root/'package-manifest'
    manifest.mkdir()
    (manifest/'vcpkg.json').write_bytes(source['vcpkg.json'])
    scope = dict(version=1, manifest_sha256=ci.sha(source['vcpkg.json']), triplet='x64-windows-static',
                 repository=ci.REPOSITORY, producer=request['source_revision'], platform=plan['platform'],
                 manager_pin=runner['config']['dependencies']['tool_version'], compiler=tools['clang']['version'],
                 cmake=tools['cmake']['version'], image=os.environ.get('ImageVersion'),
                 sdk=os.environ.get('WindowsSDKVersion'), vc_tools=os.environ.get('VCToolsVersion'))
    receipt = dict(scope=scope,key=ci.identity(scope),input='miss',restored_archives=0,manager_restored=0)
    old = (original_report or {}).get('dependencies',{}).get('package_cache') or {}
    if not all(scope[k] for k in ('sdk','vc_tools','image')) or old.get('key') != receipt['key']:
        return receipt
    files_to_restore = old.get('archives',[])
    for item in files_to_restore:
        name = item['path']
        ci.require(re.fullmatch(r'[a-f0-9]{2}/[a-f0-9]{40,64}\.zip',name) and name[:2]==name.split('/')[1][:2],
                   'Unexpected binary-package archive name.')
        raw = original_files['retained/package-cache/'+name]
        ci.require(ci.sha(raw)==item['sha256'], 'Retained package archive digest changed.')
        dest=cache/name;dest.parent.mkdir(exist_ok=True);dest.write_bytes(raw)
    if files_to_restore:
        receipt.update(input='validated original packages',source_run=original_report['ci']['run_id'],
                       restored_archives=len(files_to_restore))
    return receipt


def remove_workspace(root):
    def clear_readonly(operation, name, exc):
        import stat
        path=Path(name)
        if (os.name!='nt' or not isinstance(exc[1],PermissionError)
                or not path.resolve().is_relative_to(root.resolve()) or path.is_symlink()
                or not path.stat().st_file_attributes & stat.FILE_ATTRIBUTE_READONLY):
            raise exc[1]
        path.chmod(stat.S_IREAD | stat.S_IWRITE)
        operation(name)
    shutil.rmtree(root,onerror=clear_readonly)


def run(request,retained,original=None):
    source=ci.validate(request,historical=False);p=request['capture_plan'];runner=p['runner'];phase=request['phase'];previous=None
    actual=dict(os='windows' if platform.system()=='Windows' else 'macos' if platform.system()=='Darwin' else 'linux',cpu='arm64' if platform.machine().lower() in ('aarch64','arm64') else 'x86_64' if platform.machine().lower() in ('amd64','x86_64') else platform.machine())
    ci.require(actual==p['platform'],'Actual runner differs from selected original/target platform.')
    root=Path(runner['workspace']);root.mkdir(mode=0o700,exist_ok=False)
    out=Path('project-evidence');out.mkdir(exist_ok=False)
    for name in ('source','build','ir','home','conan-home','harnesses'):(root/name).mkdir()
    for mode in runner['config'].get('build_modes',[]):
        (root/'build'/mode['name']).mkdir()
        (root/'ir'/mode['name']).mkdir()
    for name,raw in source.items():
        dest=root/'source'/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
    for h in runner['config'].get('test_harnesses',[]):
        for name,raw in h['files'].items():
            dest=root/'harnesses'/h['name']/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(base64.b64decode(raw,validate=True))
    if p.get('dependency_lock'):(root/'frozen-conan.lock').write_bytes(base64.b64decode(p['dependency_lock']['data_base64'],validate=True))
    # Only requests reviewed for this helper run here: they name the pinned CMake and the driver.
    ci.require(runner['toolchain'].get('cmake')==ci.CMAKE_VERSION and runner['toolchain'].get('driver') in ('clang','clang-cl'),'This request was reviewed for an earlier build helper; review it again.')
    driver=runner['toolchain']['driver']
    env=environment(root,driver)
    if phase=='target-verify':
        previous_files=files(retained);previous=ci.decode(previous_files['comparison.json']);binding=request['build']
        ci.require(ci.identity(ci.manifest(previous_files))==binding['artifact_sha256'],'Retained build artifact differs from its imported receipt.')
        ci.verify_response(previous['request'],previous,previous_files)
        old=previous['request']['capture_plan']
        ci.require(previous['record_sha256']==binding['report_sha256'] and previous['request']['phase']=='target-build' and old['source_sha256']==p['source_sha256'] and old['platform']==p['platform'] and old['runner']['config']==runner['config'] and old['checks']==p['checks'],'Retained build differs from approved source, inputs, platform or configuration.')
        ci.require(all(s['exit_code']==0 and not s.get('reason') and s['child_reaped'] for s in previous['response']['stages']),'Retained build did not succeed.')
        for entry in previous['retained_files']:
            rel=Path(entry['path']).relative_to('retained');dest=root/rel
            dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(previous_files[entry['path']])
            if str(rel).startswith('build/'):dest.chmod(0o700)
    tools={}
    for argv in runner['toolchain']['commands']:
        observed=invoke(argv,env,seconds=15)
        ci.require(observed['exit_code']==0 and not observed['reason'],'Required Clang/CMake tool is unavailable.')
        tools[argv[0]]=dict(path=shutil.which(argv[0]),version=observed['stdout'].decode())
    major=re.search(r'clang version (\d+)',tools['clang']['version'])
    ci.require(major and int(major[1])==runner['toolchain']['clang_major'],'Actual Clang major differs from the reviewed toolchain.')
    for name in ('cmake','ctest'):
        found=re.match(name+r' version (\S+)',tools[name]['version'])
        ci.require(found and found[1]==ci.CMAKE_VERSION,'Actual '+name+' differs from the pinned CMake '+ci.CMAKE_VERSION+'.')
    if driver=='clang-cl':
        major=re.search(r'clang version (\d+)',tools['clang-cl']['version'])
        ci.require(major and int(major[1])==runner['toolchain']['clang_major'],'Actual clang-cl major differs from the reviewed toolchain.')
    runtime=clang_runtime_libpath(env,ci.TRIPLES[ci.platform_id(actual)]) if driver=='clang-cl' else []
    if runtime:env['LIB']=';'.join([*runtime,*([env['LIB']] if env.get('LIB') else [])])
    original_files = files(original) if phase in ('target-verify','target-check') and p.get('baseline_reference') else {}
    original_report = ci.baseline_report(request,original_files) if original_files else None
    cache = package_cache(root,request,source,tools,original_files,original_report)
    packages = {}
    d=runner['config']['dependencies']
    if d['manager']=='conan':
        profile=ci.conan_profile(actual,runner['config'],runner['toolchain']['clang_major'])
        if actual['os'] == 'windows':
            # Use the same Visual Studio instance and 14.44 SDK environment checked by the workflow.
            tools_path = Path(env['VCToolsInstallDir'])
            ci.require(tuple(v.lower() for v in tools_path.parts[-4:-1]) == ('vc','tools','msvc')
                       and tools_path.name.startswith('14.44.'), 'The selected Conan toolset differs from the worker SDK.')
            installation = tools_path.parents[3]
            ci.require((installation/'VC/Auxiliary/Build/vcvarsall.bat').is_file(), 'Selected native SDK setup is missing.')
            profile += 'tools.microsoft.msbuild:installation_path=' + installation.as_posix() + '\n'
            profile += 'tools.microsoft:msvc_update=4\n'
        (root/'conan-profile').write_text(profile)
    stages=[];binary_before=None
    def binaries():
        result={}
        prefixes=[m['name']+'/' for m in runner['config'].get('build_modes',[])] or ['']
        for prefix in prefixes:
            for name in [runner['config']['build']['executable'],*['harness-'+h['name'] for h in runner['config'].get('test_harnesses',[])]]:
                name=ci.executable_name(name,actual)
                p=root/'build'/(prefix+name);result[prefix+name]=ci.sha(p.read_bytes())
        return result
    for step in ci.approved_steps(request):
        ci.require(ci.manifest(source_now(root,source)[0])==p['manifest'],'Source changed before an approved command.')
        if step['phase']=='check':
            if binary_before is None:binary_before=binaries()
            ci.require(binaries()==binary_before,'A retained executable changed before check execution.')
        seconds=ci.LIMITS['dependency_seconds'] if step['phase']=='dependency' else ci.LIMITS['check_seconds'] if step['phase']=='check' else ci.LIMITS['build_seconds']
        # Keep helper path absolute: project build metadata cannot redirect it.
        argv=step['argv']
        result=invoke(argv,env,step['stdin'],seconds)
        stage=dict(step,**{k:result[k] for k in ('exit_code','reason','elapsed_seconds','child_reaped')})
        stage['state']='passed' if result['exit_code']==0 and not result['reason'] else 'failed'
        for stream in ('stdout','stderr'):
            raw=result[stream];stage[stream]=raw.decode();stage[stream+'_sha256']=ci.sha(raw)
            dest=out/'streams'/(str(len(stages))+'-'+stream);dest.parent.mkdir(exist_ok=True);dest.write_bytes(raw)
        if cache is not None and step['name']=='dependency-package-install' and stage['state']=='passed':
            # Snapshot manager output before a project CMake script or executable can run.
            candidates = files(root/'package-cache',8*1048576)
            packages = {name:raw for name,raw in candidates.items() if re.fullmatch(r'[a-f0-9]{2}/[a-f0-9]{40,64}\.zip',name)}
            cache['archives'] = ci.manifest(packages)
            observed = re.findall(r'(?im)^Restored\s+(\d+)\s+package',stage['stdout']+'\n'+stage['stderr'])
            cache['manager_restored'] = sum(map(int,observed))
            cache['state'] = ('hit' if cache['restored_archives'] and cache['manager_restored']
                              else 'miss' if not cache['restored_archives'] and packages else 'unconfirmed')
        if '--output-junit' in argv:
            receipt=Path(argv[-1]);ci.require(not receipt.is_symlink() and (not receipt.exists() or receipt.stat().st_size<=262144),'Unsafe CTest result.')
            stage['ctest_junit']=receipt.read_text() if receipt.exists() else None
        stages.append(stage)
        if step['phase']!='check' and (stage['exit_code'] or stage['reason']):break
    if binary_before is not None:ci.require(binaries()==binary_before,'An executable changed during checks.')
    retained_files={'retained/package-cache/'+n:raw for n,raw in packages.items()}
    # Permanent evidence is copied before temporary directories are removed.
    left_out=[]
    for folder in ('source','build','ir','harnesses'):
        links=[] if folder=='build' else None
        for name,raw in files(root/folder,links=links).items():retained_files['retained/'+folder+'/'+name]=raw
        left_out+=[folder+'/'+line for line in links or []]
    # Links the project's build made in its build folder: named here, not followed, not kept.
    if left_out:retained_files['retained/links-left-out.txt']=('\n'.join(left_out)+'\n').encode()
    for name in ('resolved.lock','resolved-graph.json','resolved-packages.json','conan-profile'):
        if (root/name).is_file():retained_files['retained/'+name]=(root/name).read_bytes()
    ci.require(sum(map(len,retained_files.values()))<=ci.LIMITS['artifact_bytes'],'Retained deliverables exceed reviewed storage bound.')
    for name,raw in retained_files.items():
        dest=out/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
    dependency_stages=[s for s in stages if s['phase']=='dependency']
    resolved=resolved_dependencies(root,d['manager'])
    dependency_ok=bool(dependency_stages) and all(s['exit_code']==0 and not s['reason'] for s in dependency_stages)
    if d['manager']=='vcpkg':dependency_ok=dependency_ok and bool(resolved) and any(s['name'].endswith('configure') and s['exit_code']==0 and not s['reason'] for s in stages)
    dependency_result=dict(manager=d['manager'],resolved=resolved,state='Not required' if d['manager']=='none' else 'Completed' if dependency_ok else 'Failed or not run',declared=ci.dependency_metadata(source,d['manager'])['declared'],tool_version=d['tool_version'],resolved_lock_sha256=ci.sha((root/'resolved.lock').read_bytes()) if (root/'resolved.lock').exists() else None,configuration_sha256=runner['config_sha256'])
    if phase=='target-verify' and previous:
        dependency_result=dict(previous['dependencies'],state='Retained build; no dependency reinstall',setup_run=request['build']['run_id'],configuration_sha256=runner['config_sha256'])
    if cache is not None:dependency_result['package_cache']=cache
    kept,added=source_now(root,source)
    report=dict(profile=ci.PROFILE,request=request,build_input='retained-binary' if phase=='target-verify' else 'source',dependencies=dependency_result,
        response=dict(source_sha256=p['source_sha256'],source_manifest_after=ci.manifest(kept),plan_sha256=ci.identity(p),platform=actual,stages=stages,simulated=False,workspace_cleanup_confirmed=True,cleanup_confirmed=all(s['child_reaped'] for s in stages)),retained_files=ci.manifest(retained_files),ci=dict(repository=os.environ['GITHUB_REPOSITORY'],run_id=os.environ['GITHUB_RUN_ID'],run_attempt=os.environ['GITHUB_RUN_ATTEMPT'],commit=os.environ['GITHUB_SHA']),environment=dict(tools=tools,runner=os.environ.get('RUNNER_NAME'),image=os.environ.get('ImageVersion'),os=platform.platform(),windows_sdk=os.environ.get('WindowsSDKVersion'),vc_tools=os.environ.get('VCToolsVersion'),worker_release=ci.WORKER_RELEASE,cmake_pin=ci.CMAKE_VERSION,driver=driver,clang_runtime_libpath=runtime))
    if added:report['response']['source_added']=ci.manifest(added)
    if original_report:report['comparison']=ci.compare_original(request,report,original_report)
    remove_workspace(root)
    ci.require(not root.exists(),'Disposable workspace removal is unconfirmed; no completed cleanup receipt is written.')
    report['record_sha256']=ci.identity(report)
    (out/'comparison.json').write_bytes(ci.encode(report));ci.verify_response(request,report,files(out))
    print('PROJECT_EVIDENCE '+report['record_sha256'])


FETCHED=Path('reviewed-request.bin')


def reviewed_request(save=False):
    """The exact request the app reviewed.

    It travels in the manual-dispatch message when it fits. A larger one was uploaded to this
    repository by the app; the message then carries only where it is and its fingerprint, and it
    is fetched here, checked against that fingerprint and unpacked. Either way the caller then
    validates the whole request and its review hash exactly as before.
    """
    raw=base64.b64decode(os.environ['REQUEST_BASE64'],validate=True);ci.require(len(raw)<=45000,'Oversized manual-dispatch request.')
    value=ci.decode(raw)
    if not (isinstance(value,dict) and set(value)=={'reference'}):return value
    ref=value['reference']
    ci.require(isinstance(ref,dict) and set(ref)=={'blob','sha256','bytes'} and isinstance(ref['blob'],str) and re.fullmatch('[a-f0-9]{40}',ref['blob']) and isinstance(ref['sha256'],str) and re.fullmatch('[a-f0-9]{64}',ref['sha256']) and type(ref['bytes']) is int and 0<ref['bytes']<=ci.REFERENCE_BYTES,'Invalid reference to the reviewed request.')
    if FETCHED.is_file() and not FETCHED.is_symlink():packed=FETCHED.read_bytes()
    else:
        # Only the fetch itself uses the repository token; project commands never see it (see environment()).
        url='https://api.github.com/repos/'+ci.REPOSITORY+'/git/blobs/'+ref['blob']
        headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Accept':'application/vnd.github+json'}
        with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=120) as response:blob=json.load(response)
        ci.require(blob.get('encoding')=='base64' and blob.get('size')==ref['bytes'],'The uploaded request differs from its reference.')
        packed=base64.b64decode(blob['content'])
    ci.require(len(packed)==ref['bytes'] and ci.sha(packed)==ref['sha256'],'The uploaded request differs from its fingerprint.')
    if save:FETCHED.write_bytes(packed)
    unpack=zlib.decompressobj();plain=unpack.decompress(packed,ci.REQUEST_BYTES+1)
    ci.require(unpack.eof and not unpack.unconsumed_tail and not unpack.unused_data and len(plain)<=ci.REQUEST_BYTES,'The uploaded request is larger than its bound.')
    return ci.decode(plain)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=('admit','fetch','run','emit-ir','dependency-policy'));parser.add_argument('--retained',type=Path,default=Path('retained-build'));parser.add_argument('--root',type=Path);parser.add_argument('--mode');parser.add_argument('--sources-json');parser.add_argument('--original',type=Path,default=Path('original-baseline'));args=parser.parse_args()
    ci.require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REPOSITORY')==ci.REPOSITORY and os.environ.get('GITHUB_RUN_ATTEMPT')=='1','Project execution only runs in the reviewed GitHub repository, attempt1.')
    if args.command=='emit-ir':return emit_ir(args.root,args.mode,ci.decode(args.sources_json) if args.sources_json else None)
    if args.command=='dependency-policy':return dependency_policy(args.root)
    request=reviewed_request(save=args.command=='fetch');ci.validate(request,historical=False)
    ci.require(request['source_revision']==os.environ['GITHUB_SHA'] and os.environ.get('REVIEW_SHA256')==request['review_sha256'] and subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()==request['source_revision'],'GitHub checkout differs from exact reviewed producer.')
    if args.command=='fetch':return 0
    if args.command=='run':return run(request,args.retained,args.original)
    url='https://api.github.com/repos/'+ci.REPOSITORY+'/actions/workflows/'+Path(ci.WORKFLOW).name+'/runs?event=workflow_dispatch&per_page=100'
    headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Accept':'application/vnd.github+json'}
    with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=20) as response:runs=json.load(response)['workflow_runs']
    ci.require(not any(r['display_title']==ci.PREFIX+request['review_sha256'] and str(r['id'])!=os.environ['GITHUB_RUN_ID'] for r in runs),'A run already exists for this exact one-use review.')
    with open(os.environ['GITHUB_OUTPUT'],'a') as stream:
        stream.write('runner='+request['capture_plan']['runner']['runner']+'\n')
        baseline=request['capture_plan'].get('baseline_reference') if request['phase'] in ('target-verify','target-check') else None
        stream.write('baseline_run='+(baseline['run_id'] if baseline else '')+'\n')
        stream.write('baseline_artifact='+(baseline['artifact'] if baseline else '')+'\n')
        stream.write('build_run='+(request['build']['run_id'] if request['build'] else '')+'\n')
        stream.write('build_artifact='+(request['build']['artifact'] if request['build'] else '')+'\n')
        stream.write('artifact='+ci.artifact(request,os.environ['GITHUB_RUN_ID'])+'\n')


if __name__=='__main__':sys.exit(main())
