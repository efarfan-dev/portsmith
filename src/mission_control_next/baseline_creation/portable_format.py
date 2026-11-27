"""Portable observations shared verbatim with the original-machine capture kit."""
import hashlib
import json
from xml.etree import ElementTree

FORMAT = 'mission-control-baseline-v1'
MAX_BYTES = 2 * 1024 * 1024


def digest(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def seal(document):
    return dict(document, checksum=digest(document))


def validate_case_names(cases, names):
    """Bind successful guided captures to the reviewed inputs, including runtime-discovered tests."""
    if cases is None:
        return
    if not 5 <= len(names) <= 10:
        raise ValueError('The executable produced ' + str(len(names)) + ' checks. A guided baseline requires 5–10.')
    fixed = [case['name'] for case in cases if case.get('command', [None])[0] != '{ctest}']
    dynamic = len(fixed) != len(cases)
    if not set(fixed).issubset(names) or (not dynamic and sorted(fixed) != sorted(names)):
        raise ValueError('The executable test inventory differs from the reviewed baseline checks.')


def observation_names(rows):
    return [name for row in rows for name in ([t['name'] for t in row['suite']] if 'suite' in row else [row['name']])]


def observations(stages, checks, workspace, cmake, executable):
    """Compare CLI bytes as text and the existing suite's inventory and JUnit outcomes."""
    by_name = {s['name']: s for s in stages}
    def portable(value):
        if isinstance(value, list):
            return [portable(v) for v in value]
        if isinstance(value, dict):
            return {k: portable(v) for k, v in value.items()}
        if isinstance(value, str):
            # Only normalize path prefixes owned by this execution.
            for path in (workspace, workspace.replace('/', chr(92))):
                if path in value:
                    value = value.replace(path, '{workspace}').replace(chr(92), '/')
            if value == '{workspace}/build/' + executable:
                return '{program}'
        return value
    rows = []
    for check in checks:
        name = check['name']
        stage = by_name.get(name)
        if not stage or stage.get('reason') or not stage.get('child_reaped'):
            raise ValueError('Check ' + name + ' has no complete output. Run the full check plan again.')
        if check['command'][0] != '{ctest}':
            rows.append(dict(name=name, stdout=stage['stdout'], stderr=stage['stderr'], exit_code=stage['exit_code']))
            continue
        inventory = next((s for s in stages if s['phase'] == 'inventory' and
                          (s['name'] == name + '-inventory' or s['name'].endswith('-' + name + '-inventory'))), None)
        if not inventory or inventory['exit_code'] or inventory.get('reason'):
            raise ValueError('Run the complete CTest inventory for ' + name + '.')
        raw = stage.get('ctest_junit') or ''
        if len(raw.encode()) > 262144 or '<!' in raw:
            raise ValueError('Invalid CTest evidence. Capture a fresh baseline.')
        try:
            tests = json.loads(inventory['stdout'])['tests']
            suite = ElementTree.fromstring(raw)
            cases = {c.attrib['name']: c for c in suite.findall('testcase')}
            names = [t['name'] for t in tests]
            if (suite.tag != 'testsuite' or not names or len(set(names)) != len(names) or
                    set(names) != set(cases) or int(suite.attrib['tests']) != len(names) or len(suite.findall('testcase')) != len(names)):
                raise ValueError('CTest returned an incomplete test inventory.')
            if check['command'][1:] and set(names) != set(check['command'][1:]):
                raise ValueError('The recorded CTest names differ from the selection.')
            entries = []
            for test in tests:
                case = cases[test['name']]
                command = portable(test['command'])
                if cmake and command[0] == cmake:
                    command[0] = '{cmake}'
                passed = case.get('status') == 'run' and all(case.find(k) is None for k in ('failure','error','skipped'))
                item = dict(name=test['name'], command=command, properties=portable(test.get('properties', [])), passed=passed)
                node = case.find('system-out')
                if node is not None:
                    output = node.text or ''
                    if 'output truncated' not in output.lower() and 'output has been truncated' not in output.lower():
                        item.update(stdout=output, stderr=case.findtext('system-err') or '')
                entries.append(item)
            rows.append(dict(name=name, suite=entries, passed=stage['exit_code'] == 0 and all(e['passed'] for e in entries)))
        except (KeyError, TypeError, IndexError, ElementTree.ParseError, json.JSONDecodeError) as error:
            raise ValueError('Unreadable CTest evidence. Capture the complete suite again.') from error
    return rows


def compare_rows(original, target):
    actual = {row['name']:row for row in target}
    checks = []
    for row in original:
        other = actual.get(row['name'])
        if 'suite' in row:
            cases = {item['name']:item for item in (other or {}).get('suite', [])}
            same_inventory = bool(other and [t['name'] for t in other.get('suite', [])] == [t['name'] for t in row['suite']])
            for item in row['suite']:
                candidate = cases.get(item['name'])
                recorded = candidate is not None and 'stdout' in item and 'stdout' in candidate
                comparable = bool(same_inventory and recorded)
                fields = ('name','command','properties','passed')
                same_case = candidate is not None and all(item.get(k) == candidate.get(k) for k in fields)
                checks.append(dict(name=item['name'], matched=bool(comparable and same_case and item == candidate),
                                   output_available=recorded, inventory_matched=bool(same_inventory and same_case)))
        else:
            checks.append(dict(name=row['name'], matched=row == other))
    return dict(checks=checks, matched=bool(checks) and len(original)==len(target) and all(r.get('passed',True) for r in target) and all(c['matched'] for c in checks))
