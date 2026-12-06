"""Remote-only producer for reviewed project data; no host-side project execution."""
import argparse
import base64
import json
import os
from pathlib import Path, PurePosixPath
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


class EvidenceFailure(ValueError):
    """A deliverable the worker could not find or keep within the reviewed bounds."""

    def __init__(self, kind, path):
        message = ci.evidence_failure_message(kind, path)
        self.detail = dict(kind=kind, path=path, message=message)
        super().__init__(message)


def within_storage(ok, location, name=""):
    if not ok:
        path = location + "/" + name if name else location
        if len(path) > 512 or not all(c.isprintable() for c in path):
            path = location
        raise EvidenceFailure("storage_bound", path)


def build_intermediate(name):
    """Why a build path can be discarded without removing test inputs or evidence."""
    basename = PurePosixPath(name).name
    if basename in ("CMakeFiles", "CMakeScratch") or PurePosixPath(name).parts[-2:] == ("Testing", "Temporary"):
        return "CMake or CTest working files"
    if basename in ("CMakeCache.txt", "cmake_install.cmake", "install_manifest.txt", "build.ninja", ".ninja_deps", ".ninja_log"):
        return "build system bookkeeping"
    if PurePosixPath(basename).suffix.lower() in (".o", ".obj", ".lo", ".pch", ".gch", ".ilk", ".pdb", ".idb"):
        return "intermediate compiler or linker output"
    return None


def files(root, maximum=ci.LIMITS['artifact_bytes'], links=None, *, location="project-evidence",
          omissions=None, protected=(), sizes=None):
    """Every file under root, by name. A link is never followed and never kept.

    A project's own build may make links: a shared library is built as libname.so.1.2 with
    libname.so pointing at it. Given `links`, each one is written there as "name -> target" and
    left out. Without it a link is refused, which is the rule for the source folder.
    Given `sizes`, nothing is read and nothing is refused for its size: each file's size is written
    there instead, for fitted() to choose from (v22).
    """
    result={};total=0
    for folder,folders,names in os.walk(root,followlinks=False):
        folders.sort()
        for name in sorted(folders+names):
            p=Path(folder)/name
            relative = p.relative_to(root).as_posix()
            reason = build_intermediate(relative) if omissions is not None else None
            if reason and not any(n == relative or n.startswith(relative + "/") for n in protected):
                if name in folders:
                    folders.remove(name)
                omissions.append(dict(path="build/" + relative, reason=reason))
                continue
            if p.is_symlink():
                ci.require(links is not None,'Symbolic links are not admitted in retained evidence.')
                within_storage(len(links) < 2048, location, relative)
                links.append(relative+' -> '+os.readlink(p)[:512])
                if omissions is not None:
                    omissions.append(dict(path="build/" + relative, reason="symbolic link"))
                if name in folders:folders.remove(name)
            elif name in names and p.is_file() and sizes is not None:
                sizes[relative]=p.stat().st_size
            elif name in names and p.is_file():
                total+=p.stat().st_size
                within_storage(total <= maximum and len(result) < ci.LIMITS['artifact_files'], location, relative)
                result[relative]=p.read_bytes()
    return dict(sorted(result.items()))


def checked_source(root, submitted):
    """Check only the submitted bytes, so extra generated files cannot hide a source change."""
    source = root / "source"
    for name, expected in submitted.items():
        path = source / name
        ci.require(path.is_file() and not path.is_symlink()
                   and not any(folder.is_symlink() for folder in path.parents if folder.is_relative_to(source))
                   and path.stat().st_size == len(expected),
                   "Source changed before an approved command or during execution: " + name)
        with path.open("rb") as stream:
            ci.require(stream.read(len(expected) + 1) == expected, "Source changed before an approved command or during execution: " + name)


def binary_names(config, actual, *, analysis=False):
    """Build-relative names for the executable and every reviewed auxiliary harness."""
    prefixes = [m["name"] + "/" for m in config.get("build_modes", [])] or [""]
    names = [config["build"]["executable"]]
    if not analysis:
        names.extend("harness-" + h["name"] for h in config.get("test_harnesses", []))
    return [prefix + ci.executable_name(name, actual) for prefix in prefixes for name in names]



def suite_executables(stdout, workspace):
    """Paths named by CTest as programs within this build tree."""
    try:
        tests = ci.decode(stdout)["tests"]
    except (ValueError, KeyError, TypeError):
        return []
    if not isinstance(tests, list):
        return []
    prefix = workspace + "/build/"
    names = []
    for test in tests:
        command = test.get("command") if isinstance(test, dict) else None
        if not isinstance(command, list) or not command or not isinstance(command[0], str):
            continue
        executable = command[0].replace("\\", "/")
        if not executable.startswith(prefix):
            continue
        relative = executable[len(prefix):]
        parts = PurePosixPath(relative).parts
        if (relative and relative == "/".join(parts) and ".." not in parts and len(relative) <= 500
                and all(c.isprintable() and c != ":" for c in relative)):
            names.append(relative)
    return names


def binary_digests(root, names):
    """Read reviewed executables before running tests and again afterward."""
    result = {}
    total = 0
    for name in names:
        path = root / "build" / name
        location = "build/" + name
        if not path.is_file() or path.stat().st_size == 0:
            raise EvidenceFailure("missing_executable", location)
        ci.require(not path.is_symlink() and not any(
            folder.is_symlink() for folder in path.parents if folder.is_relative_to(root / "build")
        ), "A reviewed executable is a symbolic link: " + location)
        size = path.stat().st_size
        total += size
        within_storage(total <= ci.LIMITS["artifact_bytes"], location)
        with path.open("rb") as stream:
            raw = stream.read(size + 1)
        ci.require(len(raw) == size, "A reviewed executable changed size: " + location)
        result[name] = ci.sha(raw)
    return result


def built_for_64_bit(root, names):
    """The reviewed programs that are 64-bit Linux programs. A build for 32-bit Linux (v31) may make none:
    the compiler was told the platform, and this is what it made."""
    found = []
    for name in names:
        with (root / "build" / name).open("rb") as stream:
            if stream.read(5) == b"\x7fELF\x02":
                found.append(name)
    return found


IR_LEFT_OUT = "retained/ir-left-out.txt"


def retain_ir(folder, available):
    """The IR a run keeps (v21): every record of how it was made, and each .ll file while it fits.

    The app reads ir/commands.json, which holds the hash of every .ll file. On Windows the .ll of one C++
    file that includes Microsoft's headers can be larger than all a run may keep: argparse's unit-11.ll
    stopped its whole run on 2 December. Now the smallest .ll files are kept first, while they fit in half
    of what is left, and the others are named in ir-left-out.txt. Every other file is kept, as before.
    """
    if not folder.is_dir():
        return {}, []
    kept, sizes = {}, {}
    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(folder).as_posix()
        ci.require(not path.is_symlink(), 'Symbolic links are not admitted in retained evidence.')
        if path.is_file():
            if path.suffix == ".ll":
                sizes[relative] = path.stat().st_size
            else:
                kept[relative] = path.read_bytes()
    used = sum(map(len, kept.values()))
    within_storage(used <= available, "retained/ir")
    room, left = (available - used) // 2, []
    for relative in sorted(sizes, key=lambda name: (sizes[name], name)):
        if sizes[relative] <= room:
            kept[relative] = (folder / relative).read_bytes()
            room -= sizes[relative]
        else:
            left.append("ir/" + relative)
    within_storage(len(kept) <= ci.LIMITS['artifact_files'], "retained/ir")
    return dict(sorted(kept.items())), sorted(left)


BUILD_LEFT_OUT = "retained/build-left-out.txt"
DEPENDENCY_RECORDS = ("resolved.lock", "resolved-graph.json", "resolved-packages.json", "conan-profile")
LEFT_OUT_TO_FIT = "more than a run may keep"


def needed_by_the_app(name, protected):
    """A build file a run always keeps: a program a check runs, or a compile_commands.json the app reads."""
    return name in protected or PurePosixPath(name).name == "compile_commands.json"


def fitted(folder, sizes, room, count, protected, reserve=0):
    """The build files a run keeps when they do not all fit (v22), and the names of those it leaves out.

    magic_enum builds 90 test programs and fmt's results with its build were more than a run may keep, so
    both runs stopped on 3 December after their tests had passed. Now the programs a check runs and every
    compile_commands.json are kept first; if those alone do not fit, the run stops as before. The other
    files are kept smallest first while they fit, leaving `reserve` for the LLVM files kept after them.
    """
    must = sorted(name for name in sizes if needed_by_the_app(name, protected))
    used = sum(sizes[name] for name in must)
    if used > room or len(must) > count:
        within_storage(False, "retained/build", next((n for n in must if sizes[n] > room), ""))
    space, slots, kept, left = room - used - min(reserve, (room - used) // 2), count - len(must), list(must), []
    for name in sorted((n for n in sizes if n not in must), key=lambda n: (sizes[n], n)):
        if sizes[name] <= space and slots > 0:
            kept.append(name)
            space -= sizes[name]
            slots -= 1
        else:
            left.append(name)
    return {name: (folder / name).read_bytes() for name in sorted(kept)}, sorted(left)


def folder_size(folder, keep=lambda path: True):
    """Bytes and files under folder that a run keeps, without reading them."""
    found = [p for p in folder.rglob("*") if p.is_file() and not p.is_symlink() and keep(p)] if folder.is_dir() else []
    return sum(p.stat().st_size for p in found), len(found)


def retain_deliverables(root, source, packages, protected, room=None, count=None):
    """Keep source, test inputs and outputs, build context and analysis, with an omission list.

    Given a `room` in bytes and a `count` of files, everything is fitted into them, and the build files
    that do not fit are left out and named (v22). Without them the rule is v21's: all or a stop.
    """
    retained = {"retained/package-cache/" + name: raw for name, raw in packages.items()}
    links, omissions = [], []
    limit = ci.LIMITS["artifact_bytes"] if room is None else room
    for folder in ("source", "build", "ir", "harnesses"):
        location = "retained/" + folder
        available = limit - sum(map(len, retained.values()))
        if folder == "build" and room is not None:
            sizes = {}
            files(root / folder, links=links, location=location, omissions=omissions, protected=protected, sizes=sizes)
            # Kept after the build files, so their room is set aside first: the harnesses, the records of
            # how LLVM files were made, the dependency records, three lists of what was left out, and
            # files for the LLVM files themselves, which are fitted by their own rule.
            later = [folder_size(root / "harnesses"), folder_size(root / "ir", lambda path: path.suffix != ".ll")]
            later += [(p.stat().st_size, 1) for p in map(root.joinpath, DEPENDENCY_RECORDS) if p.is_file()]
            models = folder_size(root / "ir", lambda path: path.suffix == ".ll")
            rows, left = fitted(
                root / folder, sizes, available - sum(size for size, _ in later),
                count - len(retained) - sum(n for _, n in later) - 3 - models[1], protected, 2 * models[0],
            )
            retained.update({location + "/" + name: raw for name, raw in rows.items()})
            if left:
                retained[BUILD_LEFT_OUT] = ("\n".join("build/" + name for name in left) + "\n").encode()
                omissions.extend(dict(path="build/" + name, reason=LEFT_OUT_TO_FIT) for name in left)
            continue
        if folder == "ir":
            rows, left = retain_ir(root / folder, available)
            retained.update({location + "/" + name: raw for name, raw in rows.items()})
            if left:
                retained[IR_LEFT_OUT] = ("\n".join(left) + "\n").encode()
            continue
        rows = files(
            root / folder, available, links=links if folder == "build" else None, location=location,
            omissions=omissions if folder == "build" else None, protected=protected,
        )
        retained.update({location + "/" + name: raw for name, raw in rows.items()})
    if links:
        retained["retained/links-left-out.txt"] = ("\n".join("build/" + line for line in links) + "\n").encode()
    for name in DEPENDENCY_RECORDS:
        path = root / name
        if path.is_file():
            within_storage(path.stat().st_size <= ci.LIMITS["artifact_bytes"], "retained/" + name)
            retained["retained/" + name] = path.read_bytes()
    added = {name.removeprefix("retained/source/"): raw for name, raw in retained.items()
             if name.startswith("retained/source/") and name.removeprefix("retained/source/") not in source}
    return retained, sorted(omissions, key=lambda row: row["path"]), added


def mark_scripts(folder, source):
    """Let the project run its own scripts: a file that starts with "#!" becomes one its owner may run.

    An upload keeps no file modes, so argtable3's build stopped at its tools/build script with Error 126.
    Which files may run is decided by their first two bytes alone, the same on every run of this request.
    Windows has no such mode, and runs a script by what it is called.
    """
    if os.name == 'nt':
        return []
    marked = sorted(name for name, raw in source.items() if raw.startswith(b'#!'))
    for name in marked:
        (folder / name).chmod(0o700)
    return marked


def environment(root,driver='clang'):
    """No user authentication or GitHub token is inherited by project commands.

    CC and CXX name the reviewed driver, so a build the project starts itself (an external project)
    is configured the same way as the project.
    """
    keep=('PATH','LANG','LC_ALL','SYSTEMROOT','TMPDIR','SDKROOT','DEVELOPER_DIR','TEMP','TMP','COMSPEC','SYSTEMDRIVE','WINDIR','INCLUDE','LIB','LIBPATH','WindowsSdkDir','WindowsSDKVersion','VCToolsInstallDir','VCToolsVersion','VSCMD_ARG_TGT_ARCH','ProgramFiles','ProgramFiles(x86)','ProgramW6432','PROCESSOR_ARCHITECTURE','NUMBER_OF_PROCESSORS','PATHEXT','VSINSTALLDIR','VCINSTALLDIR','UCRTVersion','UniversalCRTSdkDir')
    env={k:os.environ[k] for k in keep if k in os.environ}
    env.update(GITHUB_ACTIONS='true',GITHUB_REPOSITORY=ci.REPOSITORY,GITHUB_RUN_ATTEMPT='1',HOME=str(root/'home'),CONAN_HOME=str(root/'conan-home'),VCPKG_DISABLE_METRICS='1',CC=driver if driver in ('clang-cl','cl') else 'clang',CXX=driver if driver in ('clang-cl','cl') else 'clang++',UBSAN_OPTIONS='halt_on_error=1:print_stacktrace=1')
    if os.name == 'nt':
        for key, folder in [('USERPROFILE',root/'home'),('LOCALAPPDATA',root/'home/AppData/Local'),('APPDATA',root/'home/AppData/Roaming')]:
            folder.mkdir(parents=True,exist_ok=True)
            env[key]=str(folder)
    return env


def invoke(argv,env,stdin='',seconds=180,keep_going=False):
    # A build or dependency step that prints more than a log may hold runs to its end (v21), and so does an
    # analysis step (v22); a check never does, because what a check prints is what is compared.
    return capture(argv,data=stdin.encode(),seconds=seconds,limit=ci.LIMITS['output_bytes'],env=env,keep_going=keep_going)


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


def build_library_folders(root):
    """The folders of the build that hold libraries (.dll) the build itself made, for the path of a Windows check (v26).

    On Linux a build writes into each program where its libraries are. On Windows nothing does, and a
    program whose library is in another folder of the build cannot start (exit code 0xC0000135). Only
    folders inside the build folder are given, in a fixed order, and at most the reviewed number.
    """
    build=(root/'build').resolve()
    found=sorted({str(p.parent.resolve()) for p in build.rglob('*') if p.suffix.lower()=='.dll' and p.is_file() and p.resolve().is_relative_to(build)})
    return found[:ci.LIMITS['windows_library_folders']]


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


def object_file(item,argv):
    """The object file a compile command from CMake's database writes (None when the command names none).

    CMake gives it as `output`. An older CMake does not, and the command itself then names it: after -o,
    or joined to /Fo for clang-cl. It is relative to the folder the command runs in.
    """
    name=item.get('output')
    if not name:
        for i,arg in enumerate(argv):
            if arg=='-o' and i+1<len(argv):name=argv[i+1]
            elif arg[:3] in ('/Fo','-Fo') and len(arg)>3:name=arg[3:]
    return Path(item['directory'])/name if name else None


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
        # A compile that prints more than a log may hold runs to its end (v22). Under clang-cl, -Wall is every
        # warning Clang has, and argh's Windows analysis stopped on 3 December for what it printed.
        result=capture(command,env=environment(root),cwd=item['directory'],seconds=ci.LIMITS['build_seconds'],limit=ci.LIMITS['output_bytes'],keep_going=True)
        record=dict(argv=command,cwd=item['directory'],exit_code=result['exit_code'],reason=result['reason'],stdout=result['stdout'].decode(errors='backslashreplace'),stderr=result['stderr'].decode(errors='backslashreplace'),child_reaped=result['child_reaped'],llvm_sha256=ci.sha(output.read_bytes()) if output.exists() else None)
        # A file the project's own build did not compile is not part of what was built (v27). magic_enum has
        # tests that must fail to compile; its build leaves them out, and on 5 December 2026 this step stopped
        # at one on Windows, so the tests never ran. Such a file is recorded, marked, and the step goes on.
        # A file the build did compile must still compile here, and a compile stopped for time or for what
        # it printed still stops the step.
        made=object_file(item,argv)
        not_built=bool(record['exit_code']) and not record['reason'] and made is not None and not made.exists()
        if not_built:record['not_built']=True
        records.append(record)
        print(ci.encode(record).decode(),end='')
        if (record['exit_code'] or record['reason']) and not not_built:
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
    # A platform built on another's machine (v31) is checked against that machine, and is from here on the
    # platform the request names: 32-bit x86 Linux, on the 64-bit x86 Linux machine.
    ci.require(actual==ci.built_on(p['platform']),'Actual runner differs from selected original/target platform.')
    actual=p['platform']
    root=Path(runner['workspace']);root.mkdir(mode=0o700,exist_ok=False)
    out=Path('project-evidence');out.mkdir(exist_ok=False)
    for name in ('source','build','ir','home','conan-home','harnesses'):(root/name).mkdir()
    for mode in runner['config'].get('build_modes',[]):
        (root/'build'/mode['name']).mkdir()
        (root/'ir'/mode['name']).mkdir()
    for name,raw in source.items():
        dest=root/'source'/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
    mark_scripts(root/'source',source)
    for h in runner['config'].get('test_harnesses',[]):
        for name,raw in h['files'].items():
            dest=root/'harnesses'/h['name']/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(base64.b64decode(raw,validate=True))
    if p.get('dependency_lock'):(root/'frozen-conan.lock').write_bytes(base64.b64decode(p['dependency_lock']['data_base64'],validate=True))
    # Only requests reviewed for this helper run here: they name the pinned CMake and the driver.
    ci.require(runner['toolchain'].get('cmake')==ci.CMAKE_VERSION and runner['toolchain'].get('driver') in ('clang','clang-cl','cl'),'This request was reviewed for an earlier build helper; review it again.')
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
            if rel.parts[0]=='build':dest.chmod(0o700)
    tools={}
    for argv in runner['toolchain']['commands']:
        observed=invoke(argv,env,seconds=15)
        ci.require(observed['exit_code']==0 and not observed['reason'],'Required Clang/CMake tool is unavailable.')
        # Microsoft's compiler, asked with no argument, names itself on its error stream and compiles nothing.
        tools[argv[0]]=dict(path=shutil.which(argv[0]),version=(observed['stderr'] if argv==['cl'] else observed['stdout']).decode(errors='replace'))
    major=re.search(r'clang version (\d+)',tools['clang']['version'])
    ci.require(major and int(major[1])==runner['toolchain']['clang_major'],'Actual Clang major differs from the reviewed toolchain.')
    for name in ('cmake','ctest'):
        found=re.match(name+r' version (\S+)',tools[name]['version'])
        ci.require(found and found[1]==ci.CMAKE_VERSION,'Actual '+name+' differs from the pinned CMake '+ci.CMAKE_VERSION+'.')
    if driver=='clang-cl':
        major=re.search(r'clang version (\d+)',tools['clang-cl']['version'])
        ci.require(major and int(major[1])==runner['toolchain']['clang_major'],'Actual clang-cl major differs from the reviewed toolchain.')
    if driver=='cl':
        ci.require(re.search(r'Microsoft.*Compiler Version \d+\.\d+',tools['cl']['version']),"Microsoft's compiler did not name itself; no other compiler is used in its place.")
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
    stages, binary_before, failure = [], None, None
    names = binary_names(runner['config'], actual, analysis=phase == 'target-analysis')
    retained_files, omissions, added = {}, [], {}
    # A person chose, for this check, that a Windows check also finds the libraries the build itself made (v26).
    wants_libraries=actual['os']=='windows' and runner['config']['build'].get('library_path')=='build'
    narrow=ci.platform_id(actual) in ci.BUILT_ON
    wide='A program built for 32-bit Linux is a 64-bit program: '
    library_folders=None
    try:
        for step in ci.approved_steps(request):
            checked_source(root, source)
            if wants_libraries and library_folders is None and step['phase'] in ('inventory', 'check', 'repeat'):
                library_folders=build_library_folders(root)
            if step['phase'] in ('inventory', 'check', 'repeat'):
                observed = binary_digests(root, names)
                if binary_before is None:
                    binary_before = observed
                    if narrow:ci.require(not built_for_64_bit(root,names),wide+', '.join(built_for_64_bit(root,names)))
                ci.require(observed == binary_before, 'A retained executable changed before check execution.')
            seconds=ci.LIMITS['dependency_seconds'] if step['phase']=='dependency' else ci.LIMITS['check_seconds'] if step['phase'] in ('check','repeat') else ci.LIMITS['build_seconds']
            # Keep helper path absolute: project build metadata cannot redirect it.
            argv=step['argv']
            step_env=dict(env,PATH=os.pathsep.join([*library_folders,env.get('PATH','')])) if library_folders and step['phase'] in ('inventory','check','repeat') else env
            result=invoke(argv,step_env,step['stdin'],seconds,step['phase'] in ('build','dependency','analysis'))
            stage=dict(step,**{k:result[k] for k in ('exit_code','reason','elapsed_seconds','child_reaped')})
            stage['state']='passed' if result['exit_code']==0 and not result['reason'] else 'failed'
            for stream in ('stdout','stderr'):
                raw=result[stream];stage[stream]=raw.decode(errors='backslashreplace');stage[stream+'_sha256']=ci.sha(raw)
                dest=out/'streams'/(str(len(stages))+'-'+stream);dest.parent.mkdir(exist_ok=True);dest.write_bytes(raw)
            stages.append(stage)
            if step['phase'] == 'inventory' and stage['state'] == 'passed':
                suite_names = suite_executables(result['stdout'], runner['workspace'])
                extra = [n for n in dict.fromkeys(suite_names) if n not in binary_before]
                names.extend(extra)
                binary_before.update(binary_digests(root, extra))
                if narrow:ci.require(not built_for_64_bit(root,extra),wide+', '.join(built_for_64_bit(root,extra)))
            if cache is not None and step['name']=='dependency-package-install' and stage['state']=='passed':
                # Snapshot manager output before a project CMake script or executable can run.
                candidates = files(root/'package-cache',8*1048576, location='retained/package-cache')
                packages = {name:raw for name,raw in candidates.items() if re.fullmatch(r'[a-f0-9]{2}/[a-f0-9]{40,64}\.zip',name)}
                cache['archives'] = ci.manifest(packages)
                observed = re.findall(r'(?im)^Restored\s+(\d+)\s+package',stage['stdout']+'\n'+stage['stderr'])
                cache['manager_restored'] = sum(map(int,observed))
                cache['state'] = ('hit' if cache['restored_archives'] and cache['manager_restored']
                                  else 'miss' if not cache['restored_archives'] and packages else 'unconfirmed')
            if '--output-junit' in argv:
                receipt = Path(argv[-1])
                ci.require(not receipt.is_symlink(), 'Unsafe CTest result.')
                within_storage(not receipt.exists() or receipt.stat().st_size <= ci.LIMITS['junit_bytes'], receipt.name)
                # CTest writes its results in UTF-8. Read with no encoding named, they were read in the machine's
                # own: on Windows that is another one, and on 5 December 2026 tinyxml2's results stopped the helper
                # there with no result at all (v27). A byte that is not UTF-8 is kept as its number (\x81), so two
                # different bytes still read differently.
                stage['ctest_junit'] = receipt.read_text(encoding='utf-8',errors='backslashreplace') if receipt.exists() else None
            # A check's second run (v24) decides nothing, so it stops nothing either.
            if step['phase'] not in ('check','repeat') and (stage['exit_code'] or stage['reason']):break
        if binary_before is not None:
            ci.require(binary_digests(root, names) == binary_before, 'An executable changed during checks.')
        elif any(s['name'] == 'build' and s['state'] == 'passed' for s in stages) and all(
            s['state'] == 'passed' for s in stages
        ):
            binary_digests(root, names)
        try:
            retained_files, omissions, added = retain_deliverables(root, source, packages, names)
        except EvidenceFailure as error:
            if (phase == 'target-build' or error.detail['kind'] != 'storage_bound'
                    or not error.detail['path'].startswith('retained/build')):
                raise
            # At most this much room is left beside the receipt, so a first fit never keeps too little.
            retained_files, omissions, added = retain_deliverables(
                root, source, packages, names, ci.LIMITS['artifact_bytes'] - receipt_floor(request, stages),
                ci.LIMITS['artifact_files'] - 2 * len(stages) - 1)
    except EvidenceFailure as error:
        failure = error.detail
        cache = None
    checked_source(root, source)
    dependency_stages=[s for s in stages if s['phase']=='dependency']
    resolved=resolved_dependencies(root,d['manager'])
    dependency_ok=bool(dependency_stages) and all(s['exit_code']==0 and not s['reason'] for s in dependency_stages)
    if d['manager']=='vcpkg':dependency_ok=dependency_ok and bool(resolved) and any(s['name'].endswith('configure') and s['exit_code']==0 and not s['reason'] for s in stages)
    dependency_result=dict(manager=d['manager'],resolved=resolved,state='Not required' if d['manager']=='none' else 'Completed' if dependency_ok else 'Failed or not run',declared=ci.dependency_metadata(source,d['manager'])['declared'],tool_version=d['tool_version'],resolved_lock_sha256=ci.sha((root/'resolved.lock').read_bytes()) if (root/'resolved.lock').exists() else None,configuration_sha256=runner['config_sha256'])
    if phase=='target-verify' and previous:
        dependency_result=dict(previous['dependencies'],state='Retained build; no dependency reinstall',setup_run=request['build']['run_id'],configuration_sha256=runner['config_sha256'])
    if cache is not None:dependency_result['package_cache']=cache
    report=dict(profile=ci.PROFILE,request=request,build_input='retained-binary' if phase=='target-verify' else 'source',dependencies=dependency_result,
        response=dict(source_sha256=p['source_sha256'],source_manifest_after=p['manifest'],plan_sha256=ci.identity(p),platform=actual,stages=stages,simulated=False,workspace_cleanup_confirmed=True,cleanup_confirmed=all(s['child_reaped'] for s in stages)),retained_files=ci.manifest(retained_files),ci=dict(repository=os.environ['GITHUB_REPOSITORY'],run_id=os.environ['GITHUB_RUN_ID'],run_attempt=os.environ['GITHUB_RUN_ATTEMPT'],commit=os.environ['GITHUB_SHA']),environment=dict(tools=tools,runner=os.environ.get('RUNNER_NAME'),image=os.environ.get('ImageVersion'),os=platform.platform(),windows_sdk=os.environ.get('WindowsSDKVersion'),vc_tools=os.environ.get('VCToolsVersion'),worker_release=ci.WORKER_RELEASE,cmake_pin=ci.CMAKE_VERSION,driver=driver,clang_runtime_libpath=runtime,build_library_path=[Path(f).relative_to(root.resolve()).as_posix() for f in library_folders or []] if wants_libraries else None))
    if added:
        report['response']['source_added'] = ci.manifest(added)
    if omissions:
        report['build_files_left_out'] = omissions
    if failure is None and original_report:
        report['comparison'] = ci.compare_original(request, report, original_report)
    refit = None
    if failure is None and phase != 'target-build':
        # A build a later run uses (target-build) is kept whole or not at all; anything else may be fitted.
        def refit(room, count):
            return retain_deliverables(root, source, packages, names, room, count)
    write_receipt(root, out, request, report, retained_files, failure, original_report, refit)


def receipt_floor(request, stages):
    """At least how many bytes a receipt takes beside the files it keeps: its report holds the request and
    what every stage printed, and what a stage printed is kept again as two files."""
    printed = sum(len(stage[stream].encode()) for stage in stages for stream in ("stdout", "stderr"))
    return len(ci.encode(request)) + 2 * printed


def write_receipt(root, out, request, report, retained, failure, original, refit=None):
    """Fit the complete receipt and deliverables, falling back to a verified failure receipt.

    With `refit`, a receipt that does not fit first keeps fewer build files (v22): only when what must be
    kept does not fit either does the run stop for its size, as it did before.
    """
    response = report["response"]
    stages = response["stages"]

    def packed():
        report.pop("record_sha256", None)
        report["record_sha256"] = ci.identity(report)
        return ci.encode(report)

    def fits(raw, deliverables):
        return (len(deliverables) + 2 * len(stages) + 1 <= ci.LIMITS["artifact_files"]
                and len(raw) + sum(map(len, deliverables.values()))
                + sum(len(stage[stream].encode()) for stage in stages for stream in ("stdout", "stderr"))
                <= ci.LIMITS["artifact_bytes"])

    raw = packed() if failure is None else None
    room = sum(map(len, retained.values()))
    for _ in range(4 if failure is None and refit is not None else 0):
        if fits(raw, retained):
            break
        printed = sum(len(stage[stream].encode()) for stage in stages for stream in ("stdout", "stderr"))
        room -= max(0, len(raw) + printed + sum(map(len, retained.values())) - ci.LIMITS["artifact_bytes"]) + 65536
        try:
            retained, omissions, added = refit(room, ci.LIMITS["artifact_files"] - 2 * len(stages) - 1)
        except EvidenceFailure as error:
            failure = error.detail
            break
        report["retained_files"] = ci.manifest(retained)
        report.pop("build_files_left_out", None)
        response.pop("source_added", None)
        if omissions:
            report["build_files_left_out"] = omissions
        if added:
            response["source_added"] = ci.manifest(added)
        raw = packed()
    if failure is None and not fits(raw, retained):
        failure = EvidenceFailure("storage_bound", "project-evidence").detail
    if failure is not None:
        retained = {}
        report["retained_files"] = []
        report.pop("build_files_left_out", None)
        report["dependencies"].pop("package_cache", None)
        response.pop("source_added", None)
        response["evidence_failure"] = failure
        while True:
            if original:
                report["comparison"] = ci.compare_original(request, report, original)
            response["cleanup_confirmed"] = all(stage["child_reaped"] for stage in stages)
            raw = packed()
            if fits(raw, retained):
                break
            ci.require(stages, 'The failure receipt itself exceeds the reviewed storage bound.')
            stages.pop()
            for stream in ("stdout", "stderr"):
                (out / "streams" / (str(len(stages)) + "-" + stream)).unlink()
    for name, raw_file in retained.items():
        destination = out / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(raw_file)
    remove_workspace(root)
    ci.require(not root.exists(), 'Disposable workspace removal is unconfirmed; no completed cleanup receipt is written.')
    (out / 'comparison.json').write_bytes(raw)
    ci.verify_response(request, report, files(out))
    if failure is not None:
        print(failure["message"])
    print('PROJECT_EVIDENCE ' + report['record_sha256'])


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
