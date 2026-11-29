#!/usr/bin/env python3
"""Exercise release collision, install, failure and put-back with inert tools."""
import hashlib, json, os, pathlib, shutil, socket, subprocess, sys, tempfile, time, unittest

SCRIPT = pathlib.Path(os.environ.get('RELEASE_SCRIPT', str(pathlib.Path(__file__).with_name('desktop-release.py')))).resolve()

class ReleaseRehearsal(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=os.path.realpath(tempfile.gettempdir()))
        self.root = pathlib.Path(self.temp.name)
        validator = self.root/'fixture-validator.py'
        validator.write_text('import json, os, pathlib, re, sys\ntry:\n c=json.loads(pathlib.Path(os.environ[\"PENTACLE_DESKTOP_CONFIG\"]).read_text()); source=pathlib.Path(c[\"profile\"]).read_text(); match=re.fullmatch(r\"module\\.exports = ([\\s\\S]*);\\s*\", source); profile=json.loads(match.group(1)); assert profile[\"chatStream\"][\"tokenPath\"] == c[\"credential\"]; assert pathlib.Path(c[\"credential\"]).read_text()\nexcept Exception:\n sys.exit(1)\n')
        self.state = self.root / 'state.json'
        self.state.write_text(json.dumps({'job': False, 'mapping': False, 'fail_publish': False, 'foreign': {'job': True, 'mapping': True, 'listener': True}}))
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        tool = self.bin / 'standin'
        tool.write_text('''#!/usr/bin/env python3
import json, os, pathlib, sys
name=pathlib.Path(sys.argv[0]).name; a=sys.argv[1:]
if name == 'npm':
 p=pathlib.Path(sys.argv[0]).resolve().parent.parent/'state.json'; s=json.loads(p.read_text())
 if a and a[0] == 'ci': s['npm_install_args']=a; p.write_text(json.dumps(s))
 if a and a[0] == 'rebuild': s['npm_rebuild_args']=a; p.write_text(json.dumps(s))
 if s.get('fail_npm'):
  s['npm_attempted']=True; p.write_text(json.dumps(s)); sys.exit(9)
 if s.get('hold_npm'):
  import time
  s['hold_npm']=False; s['npm_started']=True; p.write_text(json.dumps(s)); time.sleep(2)
 if s.get('inject_mapping'):
  s['inject_mapping']=False; s['mapping']=True; s['target']='http://127.0.0.1:8080'; p.write_text(json.dumps(s))
 if s.get('mutate_profile'):
  target=pathlib.Path(s['profile_target']); target.write_text(target.read_text()+' '); s['mutate_profile']=False; p.write_text(json.dumps(s))
 d=pathlib.Path.cwd()/'renderer/dist/web/next'; d.mkdir(parents=True,exist_ok=True); (d/'index.html').write_text('<!--PENTACLE_CONFIG-->')
 if s.get('probe_release'):
  (d.parent/'build-commit.json').write_text(json.dumps({'schema_version': 1, 'build_commit': (pathlib.Path.cwd()/'build-sha.txt').read_text().strip(), 'min_protocol_version': 2, 'max_protocol_version': 2}))
 import shutil
 server=pathlib.Path.cwd()/'server'; server.mkdir(exist_ok=True)
 shutil.copyfile(pathlib.Path(sys.argv[0]).resolve().parent.parent/'fixture-validator.py',server/'index.js')
 if s.get('internal_hardlinks'):
  first=pathlib.Path.cwd()/'linked-a'; second=pathlib.Path.cwd()/'linked-b'
  if not first.exists(): first.write_text('fixture'); os.link(first,second)
 sys.exit(0)
p=pathlib.Path(os.environ['REHEARSAL_STATE']); s=json.loads(p.read_text())
if name == 'lsof':
 if s.get('fail_listener_verify') and not s['job']:
  print('fixture listener verification failed',file=sys.stderr); sys.exit(75)
 if s.get('real_listener'):
  import subprocess
  result=subprocess.run([s['real_lsof'],*a],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
  sys.stdout.buffer.write(result.stdout); sys.exit(result.returncode)
 if s.get('foreign_listener'): print('456'); sys.exit(0)
 if s['job']: print('123'); sys.exit(0)
 sys.exit(1)
if name == 'launchctl':
 if a[0] == 'print':
  if not s['job'] and s.get('fail_job_verify'):
   print('fixture job verification failed',file=sys.stderr); sys.exit(74)
  if s.get('drop_profile_on_print'):
   pathlib.Path(s['profile_target']).unlink(); s['drop_profile_on_print']=False; p.write_text(json.dumps(s))
  if s['job'] and 'exiting' in s:
   # A read cut off by its deadline kills this process; replace the state atomically so it is never left partial.
   def save():
    t=p.with_name(p.name+'.exiting'); t.write_text(json.dumps(s)); os.replace(t,p)
   if s['exiting'] <= 0:
    s['job']=False; del s['exiting']; save(); sys.exit(113)
   s['exiting']-=1; save()
   if s.get('foreign_after_bootout'):
    print('path = '+s['plist']); print('/foreign/server/index.js'); print('pid = 999'); sys.exit(0)
  if not s['job']: sys.exit(113)
  print('path = '+s['plist']); print(s['program'])
  if s.get('hide_pid'): print('fixture service verification failed',file=sys.stderr)
  else: print('pid = '+str(s.get('pid',123)))
  sys.exit(0)
 if a[0] == 'bootstrap':
  if s.get('fail_job_restore'):
   print('fixture job restoration failed',file=sys.stderr); sys.exit(77)
  if s.get('fail_bootstrap',0):
   s['fail_bootstrap']-=1; p.write_text(json.dumps(s)); sys.exit(9)
  import plistlib
  contents=plistlib.loads(pathlib.Path(a[-1]).read_bytes()); label=contents['Label']
  s.setdefault('mutations',[]).append(['launchctl','bootstrap',label])
  if label == 'foreign.example': s['foreign']['job']=True
  elif label == 'example.desktop':
   s['job']=True; s['plist']=a[-1]; s['program']=contents['ProgramArguments'][1]
   if s.get('fail_service_verify'): s['hide_pid']=True
   if s.get('real_listener'):
    import subprocess,time
    env=dict(os.environ,**contents.get('EnvironmentVariables',{}))
    child=subprocess.Popen(contents['ProgramArguments'],cwd=contents['WorkingDirectory'],env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
    s['pid']=child.pid
    for _ in range(150):
     probe=subprocess.run([s['real_lsof'],'-nP','-iTCP:'+str(s['port']),'-sTCP:LISTEN','-t'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
     if str(child.pid).encode() in probe.stdout.split(): break
     if child.poll() is not None: sys.exit(9)
     time.sleep(.1)
    else:
     child.terminate(); sys.exit(9)
  else: sys.exit(9)
 if a[0] == 'bootout':
  if s.get('fail_job_remove'):
   print('fixture job removal failed',file=sys.stderr); sys.exit(73)
  if s.get('bootout_113_absent'):
   s['job']=False; p.write_text(json.dumps(s)); print('fixture already absent',file=sys.stderr); sys.exit(113)
  if s.get('bootout_113_present'):
   print('fixture still present',file=sys.stderr); sys.exit(113)
  label=a[-1].rsplit('/',1)[-1]; s.setdefault('mutations',[]).append(['launchctl','bootout',label])
  if label == 'foreign.example': s['foreign']['job']=False
  elif label == 'example.desktop':
   if s.get('real_listener'):
    import signal
    try: os.kill(s['pid'],signal.SIGTERM)
    except ProcessLookupError: pass
   if s.get('exiting_prints'): s['exiting']=s['exiting_prints']
   else: s['job']=False
  else: sys.exit(9)
elif name == 'tailscale':
 if a[:2] == ['serve','status']:
  if not s['mapping'] and s.get('fail_publication_verify'):
   print('fixture publication verification failed',file=sys.stderr); sys.exit(72)
  if not s['mapping'] and s.get('fail_desktop_readback'):
   s['absent_status_count']=s.get('absent_status_count',0)+1; p.write_text(json.dumps(s))
   if s['absent_status_count'] >= 2:
    print('fixture desktop readback failed',file=sys.stderr); sys.exit(76)
  tcp={}; web={}
  if s['foreign']['mapping']:
   tcp['23456']={'HTTPS': True}; web['other.example:23456']={'Handlers': {'/': {'Proxy': 'http://127.0.0.1:8080'}}}
  if s['mapping']:
   tcp['12345']={'HTTPS': True}; web['example.com:12345']={'Handlers': {'/': {'Proxy': s.get('target')}}}
  print(json.dumps({'TCP': tcp, 'Web': web})); sys.exit(0)
 port=next((item.split('=',1)[1] for item in a if item.startswith('--https=')),None)
 if a[-1]=='off' and s.get('fail_publication_remove'):
  print('fixture publication removal failed',file=sys.stderr); sys.exit(71)
 s.setdefault('mutations',[]).append(['tailscale','off' if a[-1]=='off' else 'serve',port])
 if port == '23456':
  s['foreign']['mapping']=a[-1]!='off'; p.write_text(json.dumps(s)); sys.exit(0)
 if port != '12345': sys.exit(9)
 if s['fail_publish'] and a[-1] != 'off':
  s['publish_attempted']=True; p.write_text(json.dumps(s)); sys.exit(9)
 s['mapping'] = a[-1] != 'off'
 if s['mapping']: s['target'] = a[-1]
elif name == 'npm': pass
p.write_text(json.dumps(s))
''')
        tool.chmod(0o755)
        for name in ('launchctl', 'tailscale', 'lsof', 'npm'):
            (self.bin / name).symlink_to(tool)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        subprocess.run(['git', 'init', '-q', '-b', 'main'], cwd=self.repo, check=True)
        subprocess.run(['git', 'config', 'user.name', 'Fixture'], cwd=self.repo, check=True)
        subprocess.run(['git', 'config', 'user.email', 'fixture@example.com'], cwd=self.repo, check=True)
        (self.repo / 'package.json').write_text('{}')
        (self.repo/'scripts').mkdir()
        shutil.copyfile(SCRIPT, self.repo/'scripts/desktop-release.py')
        (self.repo/'scripts/desktop-probe.cjs').write_text('import json\nprint(json.dumps({"ok": True, "verdicts": {"continuity": True}}))\n')
        subprocess.run(['git', 'add', 'package.json', 'scripts'], cwd=self.repo, check=True)
        subprocess.run(['git', 'commit', '-qm', 'fixture'], cwd=self.repo, check=True)
        self.sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=self.repo, text=True).strip()
        (self.root/'credential').write_text('fixture'); (self.root/'credential').chmod(0o600)
        self.catalog = self.root/'catalog'; self.design = self.root/'design'
        self.catalog.mkdir(); self.design.mkdir()
        (self.catalog/'sentinel').write_text('preserve')
        profile = {'appName': 'Pentacle', 'features': {'chatUi': True}, 'hosts': {'local': {'kind': 'local'}}, 'agents': {},
                   'dashboards': {'catalogRoot': str(self.catalog), 'designLibraryRoot': str(self.design)},
                   'chatStream': {'url': 'ws://127.0.0.1:23456', 'tokenPath': str(self.root/'credential'), 'localHost': 'local', 'hosts': ['local']}}
        (self.root/'profile').write_text('module.exports = '+json.dumps(profile)+';\n'); (self.root/'profile').chmod(0o600)
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1', 0))
            self.port = reservation.getsockname()[1]
        self.config = self.root / 'private.json'
        self.config.write_text(json.dumps({'release_root': str(self.root/'releases'), 'plist': str(self.root/'desktop.plist'),
            'label': 'example.desktop', 'bind': '127.0.0.1', 'port': self.port, 'https_port': 12345,
            'identity': 'tailscale', 'allowed_login': 'user@example.com', 'origin': 'https://example.com:12345',
            'profile': str(self.root/'profile'), 'credential': str(self.root/'credential'),
            'launchctl': str(self.bin/'launchctl'), 'tailscale': str(self.bin/'tailscale'), 'lsof': str(self.bin/'lsof'),
            'npm': str(self.bin/'npm'), 'node': sys.executable}))
        self.config.chmod(0o600)
        before = self.root/'before-receipt.json'
        before.write_text(json.dumps({'ok': True, 'live': True, 'web': 'a'*64, 'daemon': 'b'*64, 'runtime_sha': 'c'*40}))
        before.chmod(0o600)
        self.env = dict(os.environ, REHEARSAL_STATE=str(self.state))
    def tearDown(self):
        state = self.read_state()
        if state.get('real_listener') and state.get('job'):
            import signal
            check = subprocess.run([state['real_lsof'], '-nP', '-iTCP:'+str(state['port']), '-sTCP:LISTEN', '-t'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            if str(state['pid']).encode() in check.stdout.split():
                try: os.killpg(state['pid'], signal.SIGTERM)
                except ProcessLookupError: pass
        self.assertEqual(self.read_state()['foreign'], {'job': True, 'mapping': True, 'listener': True})
        for tool, operation, target in self.read_state().get('mutations', []):
            self.assertEqual(target, 'example.desktop' if tool == 'launchctl' else '12345')
        self.assertEqual((self.catalog/'sentinel').read_text(), 'preserve')
        self.temp.cleanup()
    def run_release(self, operation, sha=None):
        args = [sys.executable, str(SCRIPT), operation, str(self.config)]
        if operation == 'install': args += [str(self.repo), sha or self.sha]
        return subprocess.run(args, env=self.env, cwd=self.repo, capture_output=True, text=True)
    def read_state(self):
        # A stand-in may be replacing its JSON while the concurrency test polls.
        for attempt in range(50):
            try: return json.loads(self.state.read_text())
            except json.JSONDecodeError:
                if attempt == 49: raise
                time.sleep(0.01)
    def test_standins_model_foreign_service_mutations(self):
        subprocess.run([str(self.bin/'launchctl'), 'bootout', 'gui/1/foreign.example'], env=self.env, check=True)
        subprocess.run([str(self.bin/'tailscale'), 'serve', '--https=23456', 'off'], env=self.env, check=True)
        state = self.read_state()
        observed = state['foreign']
        state['foreign'] = {'job': True, 'mapping': True, 'listener': True}; state['mutations'] = []
        self.state.write_text(json.dumps(state))
        self.assertEqual(observed, {'job': False, 'mapping': False, 'listener': True})

    @unittest.skipUnless(sys.platform == 'darwin' and os.getenv('RUNNER_ENVIRONMENT') == 'github-hosted',
                         'requires a disposable hosted macOS login domain')
    def test_native_bootout_allows_owned_job_to_finish_exiting(self):
        import uuid
        config = json.loads(self.config.read_text())
        config.update(label='example.rehearsal.' + uuid.uuid4().hex, launchctl='/bin/launchctl',
                      lsof='/usr/sbin/lsof')
        self.config.write_text(json.dumps(config))
        target = f"gui/{os.getuid()}/{config['label']}"
        def service(command):
            return subprocess.run([config['launchctl'], command, target], capture_output=True).returncode
        self.assertEqual(service('print'), 113, 'unique fixture label must start absent')
        # The build stand-in copies this file into the disposable release as its server.
        (self.root/'fixture-validator.py').write_text(
            'import json, os, signal, socket, time\n'
            'from pathlib import Path\n'
            'config = json.loads(Path(os.environ["PENTACLE_DESKTOP_CONFIG"]).read_text())\n'
            'def stop(*args):\n'
            '    time.sleep(2)\n'
            '    raise SystemExit(0)\n'
            'signal.signal(signal.SIGTERM, stop)\n'
            'with socket.socket() as listener:\n'
            '    listener.bind((config["bind"], config["port"]))\n'
            '    listener.listen()\n'
            '    signal.pause()\n')
        try:
            installed = self.run_release('install')
            self.assertEqual(installed.returncode, 0, installed.stderr)
            self.assertEqual(service('print'), 0)
            first = self.run_release('rollback')
            journal = self.root/'.desktop-rollback-log.jsonl'
            rows = [json.loads(row) for row in journal.read_text().splitlines()]
            # Command status precedes the wrapper status for each rollback step.
            for step in ('job_remove', 'job_verify'):
                observed = [row['exit_status'] for row in rows if row['step'] == step]
                self.assertTrue(observed, step)
                print(step, 'command and step exit statuses', observed, flush=True)
            deadline = time.monotonic() + 15
            while (settled := service('print')) == 0 and time.monotonic() < deadline:
                time.sleep(0.1)
            self.assertEqual(settled, 113, 'real job must reach verified absence')
            print('settled print status', settled, flush=True)
            if first.returncode:
                self.assertIn('job_verify failed: service rollback not verified', first.stderr)
                self.assertFalse(self.read_state()['mapping'])
                resumed = self.run_release('rollback')
                self.assertEqual(resumed.returncode, 0, resumed.stderr)
                self.assertFalse((self.root/'.desktop-release-state.json').exists())
                print('fresh rollback after settled absence passed', flush=True)
            self.assertEqual(first.returncode, 0,
                             'first rollback must wait for confirmed job absence: ' + first.stderr)
        finally:
            if service('print') == 0:
                service('bootout')

    @unittest.skipUnless(sys.platform == 'darwin' and os.getenv('RUNNER_ENVIRONMENT') == 'github-hosted',
                         'requires a disposable hosted macOS login domain')
    def test_native_upgrade_waits_for_exiting_previous_job(self):
        import uuid
        config = json.loads(self.config.read_text())
        # A pass-through shim records every service-manager call; status codes come from the real tool.
        shim, calls = self.bin/'counted-launchctl', self.root/'launchctl-calls.jsonl'
        shim.write_text('#!/usr/bin/env python3\nimport json, os, sys\n'
                        'with open(os.environ["NATIVE_LAUNCHCTL_CALLS"], "a") as log: log.write(json.dumps(sys.argv[1:]) + "\\n")\n'
                        'os.execv("/bin/launchctl", ["/bin/launchctl", *sys.argv[1:]])\n')
        shim.chmod(0o755)
        self.env['NATIVE_LAUNCHCTL_CALLS'] = str(calls)
        config.update(label='example.rehearsal.' + uuid.uuid4().hex, launchctl=str(shim), lsof='/usr/sbin/lsof')
        self.config.write_text(json.dumps(config))
        target = f"gui/{os.getuid()}/{config['label']}"
        def service(command):
            return subprocess.run(['/bin/launchctl', command, target], capture_output=True)
        def bootouts():
            return [call for call in map(json.loads, calls.read_text().splitlines()) if call[:1] == ['bootout']] if calls.exists() else []
        self.assertEqual(service('print').returncode, 113, 'unique fixture label must start absent')
        # The build stand-in copies this file into each disposable release as its server.
        (self.root/'fixture-validator.py').write_text(
            'import json, os, signal, socket, sys, time\n'
            'from pathlib import Path\n'
            'if "--validate-desktop-config" in sys.argv:\n'
            '    raise SystemExit(0)\n'
            'config = json.loads(Path(os.environ["PENTACLE_DESKTOP_CONFIG"]).read_text())\n'
            'def stop(*args):\n'
            '    time.sleep(2)\n'
            '    raise SystemExit(0)\n'
            'signal.signal(signal.SIGTERM, stop)\n'
            'with socket.socket() as listener:\n'
            '    listener.bind((config["bind"], config["port"]))\n'
            '    listener.listen()\n'
            '    signal.pause()\n')
        try:
            installed = self.run_release('install')
            self.assertEqual(installed.returncode, 0, installed.stderr)
            first = str(self.root/'releases'/self.sha/'app/server/index.js')
            self.assertIn(first, service('print').stdout.decode())
            (self.repo/'package.json').write_text('{"version":"native-upgrade"}')
            subprocess.run(['git', 'add', 'package.json'], cwd=self.repo, check=True)
            subprocess.run(['git', 'commit', '-qm', 'native upgrade fixture'], cwd=self.repo, check=True)
            second = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=self.repo, text=True).strip()
            prior = len(bootouts())
            upgraded = self.run_release('install', second)
            print('upgrade install exit', upgraded.returncode, upgraded.stderr.strip(), flush=True)
            self.assertEqual(len(bootouts()) - prior, 1, 'upgrade must stop the previous job exactly once')
            self.assertEqual(upgraded.returncode, 0, 'upgrade must wait for the previous job to finish exiting: ' + upgraded.stderr)
            self.assertIn(str(self.root/'releases'/second/'app/server/index.js'), service('print').stdout.decode())
            prior = len(bootouts())
            rolled = self.run_release('rollback')
            self.assertEqual(rolled.returncode, 0, rolled.stderr)
            self.assertEqual(len(bootouts()) - prior, 1, 'rollback must not issue a second bootout')
            self.assertIn(first, service('print').stdout.decode())
            print('REHEARSAL_UPGRADE native upgrade=pass rollback=pass bootouts_per_stop=1', flush=True)
        finally:
            if service('print').returncode == 0:
                service('bootout')

    @unittest.skipUnless(sys.platform == 'darwin' and os.getenv('RUNNER_ENVIRONMENT') == 'github-hosted',
                         'requires a disposable hosted macOS login domain')
    def test_native_install_after_probe_and_one_command_rollback(self):
        import uuid
        node = shutil.which('node'); self.assertTrue(node)
        config = json.loads(self.config.read_text())
        config.update(label='example.rehearsal.' + uuid.uuid4().hex, launchctl='/bin/launchctl', lsof='/usr/sbin/lsof', node=node)
        self.config.write_text(json.dumps(config))
        target = f"gui/{os.getuid()}/{config['label']}"
        def service(command):
            return subprocess.run([config['launchctl'], command, target], capture_output=True).returncode
        self.assertEqual(service('print'), 113, 'unique fixture label must start absent')
        # The disposable release carries the real probe and the files its after readback inspects.
        files = {'scripts/desktop-probe.cjs': pathlib.Path(__file__).with_name('desktop-probe.cjs').read_text(),
                 'main/chat_stream_client.js': 'module.exports={init(){}};\n',
                 'config/pentacle-daemon-pin.json': json.dumps({'repository': 'HJK6/pentacle', 'commit': 'c'*40}),
                 'server/private_dashboards.js': 'module.exports={catalogAllowlist:c=>new Map([["web/sample.js",c.expected]])};\n',
                 'config-loader.js': "module.exports={loadConfig:()=>({config:{appName:'Rehearsal'},warnings:[]})};\n"}
        for name, text in files.items():
            (self.repo/name).parent.mkdir(parents=True, exist_ok=True); (self.repo/name).write_text(text)
        subprocess.run(['git', 'add', '.'], cwd=self.repo, check=True)
        subprocess.run(['git', 'commit', '-qm', 'probe rehearsal fixture'], cwd=self.repo, check=True)
        self.sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=self.repo, text=True).strip()
        (self.catalog/'v1'/'web').mkdir(parents=True)
        (self.catalog/'v1'/'catalog.json').write_text(json.dumps({'expected': hashlib.sha256(b'sample').hexdigest()}))
        (self.catalog/'v1'/'web'/'sample.js').write_text('sample')
        # Server that keeps exiting for two seconds after the service manager stops it.
        (self.root/'fixture-validator.py').write_text(
            "const fs=require('node:fs'),net=require('node:net');\n"
            "const c=JSON.parse(fs.readFileSync(process.env.PENTACLE_DESKTOP_CONFIG,'utf8'));\n"
            "net.createServer(s=>s.destroy()).listen(c.port,c.bind);\n"
            "process.on('SIGTERM',()=>setTimeout(()=>process.exit(0),2000));\n")
        state = self.read_state(); state['probe_release'] = True; self.state.write_text(json.dumps(state))
        # Prior web/daemon and published observations are controlled; job, listener and release tree are real.
        preload = self.root/'controlled-serving.cjs'
        preload.write_text(r"""
const {EventEmitter}=require('node:events'); const fs=require('node:fs'); const path=require('node:path');
const configPath=process.env.REHEARSAL_CONFIG, config=JSON.parse(fs.readFileSync(configPath,'utf8')), desktop=new URL(config.origin).origin;
const child=require('node:child_process'); const original=child.execFileSync;
child.execFileSync=(program,args,options)=>{
 if(program==='ps') return '123 node /example/release/server --profile demo\n456 python /example/services/chat-stream-v2/main.py --db fixture\n';
 if(args.includes('-F')) return args.includes('123')?'p123\nn127.0.0.1:34567\n':'p456\nn127.0.0.1:23456\n';
 if(args[0]==='serve'&&args[1]==='status'){const s=JSON.parse(original(program,args,options));s.TCP['443']={HTTPS:true};s.Web['prior.example:443']={Handlers:{'/':{Proxy:'http://127.0.0.1:34567'}}};return JSON.stringify(s);}
 if(args[0]==='status') return JSON.stringify({Self:{TailscaleIPs:['192.0.2.1']}});
 return original(program,args,options);
};
function release(){const s=JSON.parse(fs.readFileSync(path.join(path.dirname(configPath),'.desktop-release-state.json')));return {sha:s.sha,app:path.join(config.release_root,s.sha,'app')};}
function health(origin){
 if(origin!==desktop) return {ok:true,release_sha:'a'.repeat(40),build_id:'b'.repeat(16),min_protocol_version:2,max_protocol_version:2};
 const r=release(), m=JSON.parse(fs.readFileSync(path.join(r.app,'renderer/dist/web/build-commit.json')));
 return {ok:true,release_sha:r.sha,build_id:'e'.repeat(16),min_protocol_version:m.min_protocol_version,max_protocol_version:m.max_protocol_version};
}
function respond(target){
 const url=new URL(String(target)), route=url.pathname;
 if(route==='/api/health') return [200,JSON.stringify(health(url.origin))];
 if(route==='/api/designs') return [200,JSON.stringify({projects:[{id:'fixture'}]})];
 if(route.startsWith('/dashboards/private/')) return [200,'sample'];
 const r=release(), probe=require(process.env.REHEARSAL_PROBE);
 const publicConfig=probe.expectedPublicConfig(require(path.join(r.app,'config-loader.js')).loadConfig(),health(url.origin),require('node:os').hostname(),process.platform);
 if(route==='/api/config') return [200,JSON.stringify(publicConfig)];
 if(route==='/next/'){
  if(process.env.CONTROL_WRONG_ASSET) return [200,'wrong'];
  const entry=fs.readFileSync(path.join(r.app,'renderer/dist/web/next/index.html'),'utf8');
  return [200,entry.replace('<!--PENTACLE_CONFIG-->',`<script>window.__PENTACLE_CONFIG__=${JSON.stringify(publicConfig).replace(/</g,'\\u003c')};</script>`)];
 }
 return [200,fs.readFileSync(path.join(r.app,'renderer/dist/web',route.slice(1)))];
}
require('node:https').get=(target,options,callback)=>{const req=new EventEmitter();req.destroy=()=>{};process.nextTick(()=>{const [status,body]=respond(target);const res=new EventEmitter();res.statusCode=status;callback(res);process.nextTick(()=>{res.emit('data',Buffer.from(body));res.emit('end');});});return req;};
require('node:http').get=(options,callback)=>{const req=new EventEmitter();req.destroy=()=>{};process.nextTick(()=>{const h=options.headers||{};const res=new EventEmitter();res.resume=()=>{};res.statusCode=h['tailscale-user-login']===config.allowed_login&&h['x-forwarded-for']?200:401;callback(res);});return req;};
class Socket extends EventEmitter {static OPEN=1;constructor(target,options){super();const url=new URL(String(target)), wrong=options.origin!=='https://'+url.host;this.readyState=wrong?0:1;
 process.nextTick(()=>wrong?this.emit('unexpected-response',{},{statusCode:403,resume(){}}):this.emit('open'));}
 send(){process.nextTick(()=>this.emit('message',Buffer.from(JSON.stringify({id:1,ok:true,result:{connected:true,runtime_sha:'d'.repeat(40),sessions:[]}}))));}close(){}terminate(){}}
const Module=require('node:module');const load=Module._load;
Module._load=function(name,parent,isMain){if(name==='ws')return {WebSocket:Socket};return load.call(this,name,parent,isMain);};
""")
        self.env.update(NODE_OPTIONS='--require='+str(preload), REHEARSAL_CONFIG=str(self.config), REHEARSAL_PROBE=str(self.repo/'scripts/desktop-probe.cjs'))
        def probe(*args, script=self.repo/'scripts/desktop-probe.cjs', **extra):
            result = subprocess.run([node, str(script), *args], env=dict(self.env, **extra), cwd=self.repo, capture_output=True, text=True)
            return result.returncode, json.loads(result.stdout)
        receipt = self.root/'before-receipt.json'
        try:
            status, before = probe('before', str(self.config))
            self.assertEqual((status, before['ok'], before['live']), (0, True, True), before)
            receipt.write_text(json.dumps(before)); receipt.chmod(0o600)
            installed = self.run_release('install')
            self.assertEqual(installed.returncode, 0, installed.stderr)
            self.assertEqual(service('print'), 0)
            released_probe = self.root/'releases'/self.sha/'app/scripts/desktop-probe.cjs'
            status, after = probe('after', str(self.config), str(receipt), self.sha, script=released_probe)
            self.assertEqual(status, 0, after); self.assertTrue(after['ok'], after)
            self.assertTrue(all(after['verdicts'].values()), after)
            self.assertEqual(after['runtime_sha'], before['runtime_sha']); self.assertNotEqual(after['runtime_sha'], 'c'*40)
            print('REHEARSAL_A install_after_probe=pass daemonIdentity=%s processBinding=%s serving_differs_from_pin=true'
                  % (after['verdicts']['daemonIdentity'], after['verdicts']['processBinding']), flush=True)
            status, forced = probe('after', str(self.config), str(receipt), self.sha, script=released_probe, CONTROL_WRONG_ASSET='1')
            self.assertEqual((status, forced['ok'], forced['verdicts']['assets']), (1, False, False), forced)
            self.assertTrue(forced['verdicts']['daemonIdentity'])
            rollback = self.run_release('rollback')
            self.assertEqual(rollback.returncode, 0, rollback.stderr); self.assertIn('rollback pass', rollback.stdout)
            rows = [json.loads(row) for row in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
            bootouts = [row for row in rows if row.get('step') == 'job_remove']
            verify = [row['exit_status'] for row in rows if row.get('step') == 'job_verify']
            self.assertEqual(len(bootouts), 2, 'one bootout command row and one step row'); self.assertIn(113, verify)
            self.assertEqual(service('print'), 113)
            self.assertFalse((self.root/'desktop.plist').exists()); self.assertFalse((self.root/'releases').exists())
            self.assertFalse((self.root/'.desktop-release-state.json').exists()); self.assertFalse(self.read_state()['mapping'])
            with socket.socket() as sock: sock.bind(('127.0.0.1', self.port))
            status, restored = probe('before', str(self.config))
            self.assertEqual(status, 0, restored)
            for key in ('web', 'daemon', 'runtime_sha', 'design_sha256', 'config_fingerprint', 'desktop_preimage'):
                self.assertEqual(restored[key], before[key], key)
            print('REHEARSAL_B forced_after_probe=fail rollback=pass job_verify_statuses=%s restored_to_preinstall_receipt=true continuity=pass'
                  % verify, flush=True)
        finally:
            if service('print') == 0:
                service('bootout')

    def test_install_and_put_back(self):
        result = self.run_release('install')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('--ignore-scripts', self.read_state()['npm_install_args'])
        self.assertEqual(self.read_state().get('npm_rebuild_args'), ['rebuild', 'node-pty'])
        self.assertTrue(self.read_state()['job'])
        self.assertTrue(self.read_state()['mapping'])
        self.assertTrue((self.root/'desktop.plist').exists())
        release = self.root/'releases'/self.sha
        self.assertEqual(release.stat().st_mode & 0o222, 0)
        self.assertEqual((release/'app/package.json').stat().st_mode & 0o222, 0)
        result = self.run_release('rollback')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.read_state()['job'])
        self.assertFalse(self.read_state()['mapping'])
        self.assertFalse((self.root/'desktop.plist').exists())
        self.assertFalse((self.root/'.desktop-release-state.json').exists())
        self.assertFalse((self.root/'releases').exists())
    def test_collision_stops_before_mutation(self):
        (self.root/'desktop.plist').write_text('unowned')
        result = self.run_release('install')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('requires ownership verification', result.stderr)
        self.assertEqual((self.root/'desktop.plist').read_text(), 'unowned')
        self.assertFalse(self.read_state()['job'])
        self.assertFalse((self.root/'releases').exists())
    def test_failed_publication_restores_preimage(self):
        state = self.read_state(); state['fail_publish'] = True; self.state.write_text(json.dumps(state))
        result = self.run_release('install')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('publication failed', result.stderr)
        self.assertTrue(self.read_state().get('publish_attempted'))
        self.assertFalse(self.read_state()['job'])
        self.assertFalse(self.read_state()['mapping'])
        self.assertFalse((self.root/'desktop.plist').exists())
        self.assertFalse((self.root/'releases').exists())

    def test_upgrade_put_back_restores_previous_release(self):
        self.assertEqual(self.run_release('install').returncode, 0)
        old_program = self.read_state()['program']
        (self.repo/'package.json').write_text('{"version":"2"}')
        subprocess.run(['git', 'add', 'package.json'], cwd=self.repo, check=True)
        subprocess.run(['git', 'commit', '-qm', 'second fixture'], cwd=self.repo, check=True)
        second = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=self.repo, text=True).strip()
        result = self.run_release('install', second)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(self.read_state()['program'], old_program)
        result = self.run_release('rollback')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.read_state()['program'], old_program)
        self.assertTrue(self.read_state()['mapping'])
        self.assertTrue(self.read_state()['job'])

    def upgrade_for_profile_check(self):
        self.assertEqual(self.run_release('install').returncode, 0)
        (self.repo/'package.json').write_text('{"version":"profile-upgrade"}')
        subprocess.run(['git', 'add', 'package.json'], cwd=self.repo, check=True)
        subprocess.run(['git', 'commit', '-qm', 'profile upgrade fixture'], cwd=self.repo, check=True)
        second = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=self.repo, text=True).strip()
        result = self.run_release('install', second)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_upgrade_put_back_allows_valid_profile_change(self):
        self.upgrade_for_profile_check()
        profile = self.root/'profile'; profile.write_text(profile.read_text().replace('module.exports = ', 'module.exports =  ', 1))
        result = self.run_release('rollback')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_upgrade_put_back_refuses_missing_profile_without_changes(self):
        self.upgrade_for_profile_check()
        (self.root/'profile').unlink()
        before = self.read_state(); plist = (self.root/'desktop.plist').read_bytes()
        result = self.run_release('rollback')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('previous release profile invalid', result.stderr)
        self.assertEqual(self.read_state(), before)
        self.assertEqual((self.root/'desktop.plist').read_bytes(), plist)

    def test_failed_upgrade_restores_previous_release(self):
        self.assertEqual(self.run_release('install').returncode, 0)
        old_program = self.read_state()['program']
        (self.repo/'package.json').write_text('{"version":"3"}')
        subprocess.run(['git', 'add', 'package.json'], cwd=self.repo, check=True)
        subprocess.run(['git', 'commit', '-qm', 'third fixture'], cwd=self.repo, check=True)
        second = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=self.repo, text=True).strip()
        state = self.read_state(); state['fail_bootstrap'] = 1; self.state.write_text(json.dumps(state))
        result = self.run_release('install', second)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('service activation failed', result.stderr)
        self.assertEqual(self.read_state()['program'], old_program)
        self.assertTrue(self.read_state()['mapping'])
        self.assertTrue(self.read_state()['job'])

    def test_failed_upgrade_build_preserves_previous_release(self):
        self.assertEqual(self.run_release('install').returncode, 0)
        old_program = self.read_state()['program']
        (self.repo/'package.json').write_text('{"version":"4"}')
        subprocess.run(['git', 'add', 'package.json'], cwd=self.repo, check=True)
        subprocess.run(['git', 'commit', '-qm', 'fourth fixture'], cwd=self.repo, check=True)
        second = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=self.repo, text=True).strip()
        state = self.read_state(); state['fail_npm'] = True; self.state.write_text(json.dumps(state))
        result = self.run_release('install', second)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(self.read_state().get('npm_attempted'))
        self.assertEqual(self.read_state()['program'], old_program)
        self.assertTrue(self.read_state()['mapping']); self.assertTrue(self.read_state()['job'])
        self.assertFalse((self.root/'releases'/second).exists())

    def test_modified_release_is_not_removed(self):
        self.assertEqual(self.run_release('install').returncode, 0)
        release = self.root/'releases'/self.sha
        release.chmod(0o700)
        (release/'unfamiliar').write_text('preserve')
        result = self.run_release('rollback')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('release tree verification failed', result.stderr)
        self.assertEqual((release/'unfamiliar').read_text(), 'preserve')
        self.assertTrue(self.read_state()['job'])
        self.assertTrue(self.read_state()['mapping'])

    def test_failed_build_cleans_owned_artifacts(self):
        state = self.read_state(); state['fail_npm'] = True; self.state.write_text(json.dumps(state))
        result = self.run_release('install')
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(self.read_state().get('npm_attempted'))
        self.assertFalse(self.read_state()['job'])
        self.assertFalse(self.read_state()['mapping'])
        self.assertFalse((self.root/'releases').exists())
        self.assertFalse((self.root/'.desktop-release-state.json').exists())

    def test_other_listener_refused_before_mutation(self):
        state = self.read_state(); state['foreign_listener'] = True; self.state.write_text(json.dumps(state))
        result = self.run_release('install')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('listener port occupied', result.stderr)
        self.assertFalse((self.root/'releases').exists())
        self.assertFalse(self.read_state()['job'])

    def test_publication_collision_refused_before_mutation(self):
        state = self.read_state(); state['mapping'] = True; state['target'] = 'http://127.0.0.1:8080'; self.state.write_text(json.dumps(state))
        result = self.run_release('install')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('publication port occupied', result.stderr)
        self.assertFalse((self.root/'releases').exists())
        self.assertTrue(self.read_state()['mapping'])

    def test_bad_private_value_not_reported(self):
        config = json.loads(self.config.read_text()); config['origin'] = 'https://[sensitive-synthetic]'; self.config.write_text(json.dumps(config))
        result = self.run_release('install')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('sensitive-synthetic', result.stderr)
        self.assertNotIn(str(self.root), result.stderr)

    def test_world_writable_config_parent_rejected(self):
        shared = self.root/'shared'; shared.mkdir(mode=0o777); shared.chmod(0o777)
        moved = shared/'private.json'; moved.write_bytes(self.config.read_bytes()); moved.chmod(0o600); self.config = moved
        result = self.run_release('install')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('private input unavailable', result.stderr)
        self.assertFalse((self.root/'releases').exists())

    def test_boolean_port_rejected(self):
        config = json.loads(self.config.read_text()); config['port'] = True; self.config.write_text(json.dumps(config))
        result = self.run_release('install')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('invalid configured port', result.stderr)
        self.assertFalse((self.root/'releases').exists())

    def test_internal_hardlinks_are_safe(self):
        state = self.read_state(); state['internal_hardlinks'] = True; self.state.write_text(json.dumps(state))
        result = self.run_release('install')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.run_release('rollback').returncode, 0)

    def test_external_hardlink_rejected_before_chmod(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('release_fixture', SCRIPT)
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        release = self.root/'tree'; release.mkdir(); outside = self.root/'outside'; outside.write_text('fixture'); outside.chmod(0o600)
        os.link(outside, release/'link')
        with self.assertRaises(module.ReleaseError): module.freeze_release(release)
        self.assertEqual(outside.stat().st_mode & 0o777, 0o600)

    def test_broken_release_symlink_rejected(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('release_fixture', SCRIPT)
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        release = self.root/'tree'; release.mkdir(); (release/'broken').symlink_to('missing')
        with self.assertRaises((module.ReleaseError, FileNotFoundError)): module.freeze_release(release)

    @unittest.skipUnless(sys.platform.startswith('linux') and os.environ.get('DESKTOP_REHEARSAL_REPO') and os.environ.get('GITHUB_ACTIONS') == 'true' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted', 'hosted candidate rehearsal only')
    def test_hosted_candidate_build_install_failure_and_put_back(self):
        self.repo = pathlib.Path(os.environ['DESKTOP_REHEARSAL_REPO']).resolve()
        self.sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=self.repo, text=True).strip()
        config = json.loads(self.config.read_text())
        config['npm'] = shutil.which('npm'); config['node'] = shutil.which('node')
        self.assertTrue(config['npm'] and config['node'])
        self.config.write_text(json.dumps(config))
        home = self.root/'isolated-home'; home.mkdir(mode=0o700)
        self.env.update(HOME=str(home), TMPDIR=str(self.root))
        state = self.read_state(); state['fail_publish'] = True; state['real_listener'] = True
        state['real_lsof'] = shutil.which('lsof'); state['port'] = self.port
        self.assertTrue(state['real_lsof']); self.state.write_text(json.dumps(state))
        failure = self.run_release('install')
        self.assertNotEqual(failure.returncode, 0)
        self.assertIn('publication failed', failure.stderr)
        self.assertTrue(self.read_state().get('publish_attempted'))
        self.assertFalse(self.read_state()['job']); self.assertFalse(self.read_state()['mapping'])
        self.assertFalse((self.root/'desktop.plist').exists()); self.assertFalse((self.root/'releases').exists())
        state = self.read_state(); state['fail_publish'] = False; self.state.write_text(json.dumps(state))
        result = self.run_release('install')
        self.assertEqual(result.returncode, 0, result.stderr)
        release = self.root/'releases'/self.sha
        self.assertTrue((release/'asset-manifest.json').is_file())
        self.assertEqual(release.stat().st_mode & 0o222, 0)
        with socket.create_connection(('127.0.0.1', self.port), timeout=2): pass
        rollback = self.run_release('rollback')
        self.assertEqual(rollback.returncode, 1, rollback.stderr)
        self.assertIn('continuity failed', rollback.stderr)
        with socket.socket() as probe:
            self.assertNotEqual(probe.connect_ex(('127.0.0.1', self.port)), 0)
        self.assertFalse(self.read_state()['job']); self.assertFalse(self.read_state()['mapping'])
        self.assertFalse((self.root/'desktop.plist').exists()); self.assertFalse((self.root/'releases').exists())
        mutations = json.dumps(self.read_state().get('mutations', []), sort_keys=True, separators=(',', ':')).encode()
        print('REHEARSAL_RECEIPT candidate=' + self.sha + ' script_sha256=' + hashlib.sha256(SCRIPT.read_bytes()).hexdigest() +
              ' mutations_sha256=' + hashlib.sha256(mutations).hexdigest() + ' listener_removed=true')

    def test_release_path_inside_shared_data_root_is_refused(self):
        config = json.loads(self.config.read_text()); config['release_root'] = str(self.catalog/'unwanted'); self.config.write_text(json.dumps(config))
        result = self.run_release('install')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('deployment overlaps a data root', result.stderr)
        self.assertFalse((self.catalog/'unwanted').exists())
        self.assertFalse(self.read_state()['job'])

    def test_public_profile_or_credential_is_refused(self):
        for name in ('profile', 'credential'):
            target = self.root/name; target.chmod(0o644)
            result = self.run_release('install')
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('private input unavailable', result.stderr)
            self.assertFalse((self.root/'releases').exists())
            target.chmod(0o600)

    def test_new_publication_collision_during_build_is_preserved(self):
        state = self.read_state(); state['inject_mapping'] = True; self.state.write_text(json.dumps(state))
        result = self.run_release('install')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.read_state()['job'])
        self.assertTrue(self.read_state()['mapping'])
        self.assertEqual(self.read_state()['target'], 'http://127.0.0.1:8080')

    def test_unowned_listener_blocks_rollback_before_changes(self):
        self.assertEqual(self.run_release('install').returncode, 0)
        state = self.read_state(); state['foreign_listener'] = True; self.state.write_text(json.dumps(state))
        result = self.run_release('rollback')
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(self.read_state()['job'])
        self.assertTrue(self.read_state()['mapping'])
        self.assertTrue((self.root/'desktop.plist').exists())

    def test_concurrent_release_is_refused_without_changes(self):
        state = self.read_state(); state['hold_npm'] = True; self.state.write_text(json.dumps(state))
        first = subprocess.Popen([sys.executable, str(SCRIPT), 'install', str(self.config), str(self.repo), self.sha], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 10
            while not self.read_state().get('npm_started') and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(self.read_state().get('npm_started'))
            second = self.run_release('install')
            self.assertNotEqual(second.returncode, 0)
            self.assertIn('release operation already running', second.stderr)
            original = self.config; alias = self.root/'alternate.json'
            alias.write_bytes(original.read_bytes()); alias.chmod(0o600); self.config = alias
            try:
                other = self.run_release('install')
                self.assertNotEqual(other.returncode, 0)
                self.assertIn('release operation already running', other.stderr)
            finally:
                self.config = original
            out, err = first.communicate(timeout=20)
            self.assertEqual(first.returncode, 0, err)
            self.assertEqual(self.run_release('rollback').returncode, 0)
        finally:
            if first.poll() is None: first.kill()
            first.communicate()

    def test_bridge_profile_must_reference_configured_credential(self):
        target = self.root/'profile'; source = target.read_text(); profile = json.loads(source[len('module.exports = '):-2])
        profile['chatStream']['tokenPath'] = str(self.root/'different-credential')
        target.write_text('module.exports = '+json.dumps(profile)+';\n')
        result = self.run_release('install')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('profile credential mismatch', result.stderr)
        self.assertFalse((self.root/'releases').exists())
        self.assertFalse(self.read_state()['job'])

    def test_profile_change_during_build_stops_before_activation(self):
        state = self.read_state(); state['mutate_profile'] = True; state['profile_target'] = str(self.root/'profile'); self.state.write_text(json.dumps(state))
        result = self.run_release('install')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('private profile changed during build', result.stderr)
        self.assertFalse(self.read_state()['job']); self.assertFalse(self.read_state()['mapping'])
        self.assertFalse((self.root/'releases').exists())

    def test_first_release_put_back_works_if_profile_and_credential_disappear(self):
        self.assertEqual(self.run_release('install').returncode, 0)
        (self.root/'profile').unlink(); (self.root/'credential').unlink()
        result = self.run_release('rollback')
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('continuity_unproven', result.stderr)
        self.assertFalse(self.read_state()['job']); self.assertFalse(self.read_state()['mapping'])
        self.assertFalse((self.root/'desktop.plist').exists()); self.assertFalse((self.root/'releases').exists())
        records = [json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step') == 'continuity' and row.get('verdict') == 'continuity_unproven' for row in records))

    def test_rollback_publication_fault_records_step_status_and_stderr(self):
        self.assertEqual(self.run_release('install').returncode, 0)
        state=self.read_state(); state['fail_publication_remove']=True; self.state.write_text(json.dumps(state))
        result=self.run_release('rollback')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('publication_remove', result.stderr)
        records=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step') == 'publication_remove' and row.get('exit_status') == 71 and 'fixture publication removal failed' in row.get('stderr','') for row in records))

    def test_rollback_113_with_absent_job_finishes_desktop_cleanup(self):
        self.prepare_real_continuity_checker()
        self.assertEqual(self.run_release('install').returncode, 0)
        state=self.read_state(); state['bootout_113_absent']=True; self.state.write_text(json.dumps(state))
        result=self.run_release('rollback')
        self.assertFalse(self.read_state()['job']); self.assertFalse(self.read_state()['mapping'])
        self.assertFalse((self.root/'desktop.plist').exists()); self.assertFalse((self.root/'releases').exists())
        records=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step') == 'job_remove' and row.get('exit_status') == 113 and 'fixture already absent' in row.get('stderr','') for row in records))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rollback_113_with_present_job_reports_failure(self):
        self.assertEqual(self.run_release('install').returncode, 0)
        state=self.read_state(); state['bootout_113_present']=True; self.state.write_text(json.dumps(state))
        result=self.run_release('rollback')
        self.assertNotEqual(result.returncode, 0); self.assertTrue(self.read_state()['job'])
        self.assertIn('job_remove', result.stderr)
        records=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step') == 'job_remove' and row.get('exit_status') == 113 and 'fixture still present' in row.get('stderr','') for row in records))

    def rollback_with_exiting_job(self, upgrade=False, **flags):
        if upgrade: self.upgrade_for_profile_check()
        else: self.assertEqual(self.run_release('install').returncode, 0)
        state=self.read_state(); state.update(flags); self.state.write_text(json.dumps(state))
        # An upgrade install already stopped the previous job; count only the rollback's removals.
        prior=len(state.get('mutations', []))
        result=self.run_release('rollback')
        bootouts=[m for m in self.read_state().get('mutations', [])[prior:] if m[:2] == ['launchctl', 'bootout']]
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        return result, bootouts, [row['exit_status'] for row in rows if row.get('step') == 'job_verify']

    def test_rollback_waits_for_exiting_job_without_second_bootout(self):
        result, bootouts, verify = self.rollback_with_exiting_job(exiting_prints=3)
        self.assertEqual(len(bootouts), 1, 'rollback must not issue a second bootout')
        self.assertEqual(verify[:3], [0, 0, 0]); self.assertIn(113, verify)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.read_state()['job']); self.assertFalse((self.root/'.desktop-release-state.json').exists())

    def test_upgrade_rollback_waits_for_exiting_job_without_second_bootout(self):
        result, bootouts, verify = self.rollback_with_exiting_job(upgrade=True, exiting_prints=3)
        self.assertEqual(len(bootouts), 1, 'rollback must not issue a second bootout')
        self.assertIn(113, verify)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.read_state()['job']); self.assertTrue(self.read_state()['mapping'])

    def upgrade_with_exiting_job(self, **flags):
        self.assertEqual(self.run_release('install').returncode, 0)
        (self.repo/'package.json').write_text('{"version":"exiting-upgrade"}')
        subprocess.run(['git', 'add', 'package.json'], cwd=self.repo, check=True)
        subprocess.run(['git', 'commit', '-qm', 'exiting upgrade fixture'], cwd=self.repo, check=True)
        second = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=self.repo, text=True).strip()
        state=self.read_state(); state.update(flags); self.state.write_text(json.dumps(state))
        prior=len(state.get('mutations', []))
        return second, prior

    def test_upgrade_install_waits_for_exiting_job_without_second_bootout(self):
        second, prior = self.upgrade_with_exiting_job(exiting_prints=3)
        result=self.run_release('install', second)
        bootouts=[m for m in self.read_state().get('mutations', [])[prior:] if m[:2] == ['launchctl', 'bootout']]
        self.assertEqual(len(bootouts), 1, 'upgrade must not issue a second bootout')
        self.assertEqual(result.returncode, 0, 'upgrade must wait for the previous job to finish exiting: ' + result.stderr)
        self.assertEqual(self.read_state()['program'], str(self.root/'releases'/second/'app/server/index.js'))
        self.assertEqual(json.loads((self.root/'.desktop-release-state.json').read_text())['phase'], 'active')

    def test_rollback_job_verify_deadline_fails_closed(self):
        result, bootouts, verify = self.rollback_with_exiting_job(exiting_prints=10**6)
        self.assertEqual(verify[-1], 1, 'persistent presence must fail the job_verify step')
        self.assertNotEqual(result.returncode, 0, 'persistent presence must fail job_verify')
        self.assertIn('job_verify failed: service rollback not verified', result.stderr)
        self.assertEqual(len(bootouts), 1, 'rollback must not issue a second bootout')
        self.assertNotIn(113, verify); self.assertTrue((self.root/'.desktop-release-state.json').exists())

    def test_rollback_job_verify_foreign_descriptor_fails_closed(self):
        result, bootouts, verify = self.rollback_with_exiting_job(exiting_prints=3, foreign_after_bootout=True)
        self.assertNotEqual(result.returncode, 0, 'foreign descriptor must fail job_verify')
        self.assertIn('job_verify failed: service ownership verification failed', result.stderr)
        self.assertEqual(len(bootouts), 1, 'rollback must not issue a second bootout')
        self.assertEqual(verify, [0, 1]); self.assertTrue((self.root/'.desktop-release-state.json').exists())

    def controlled_rollback(self, scenario, upgrade=False, operation=None, **flags):
        # Runs rollback (or the given operation) in-process on a fake monotonic clock; launchctl prints after its first bootout follow the scenario.
        if upgrade: self.upgrade_for_profile_check()
        else: self.assertEqual(self.run_release('install').returncode, 0)
        state=self.read_state(); state.update(flags); self.state.write_text(json.dumps(state))
        operation = operation or ['rollback']
        harness = r"""
import json, runpy, subprocess, sys, time
from unittest import mock
script, config, scenario, log_path, *operation = sys.argv[1:]
clock = [1024.0]; removed = [False]; log = {'timeouts': [], 'sleeps': []}
real_run = subprocess.run
def run(argv, *args, **kwargs):
    timeout = kwargs.pop('timeout', None)
    if list(argv[1:2]) != ['print'] or not removed[0]:
        result = real_run(argv, *args, **kwargs)
        removed[0] = removed[0] or list(argv[1:2]) == ['bootout']
        return result
    log['timeouts'].append(timeout)
    if scenario == 'stall_after_present' and len(log['timeouts']) > 1:
        clock[0] += timeout; raise subprocess.TimeoutExpired(argv, timeout)
    if scenario == 'stall':
        if timeout is None:
            clock[0] += 3600; return subprocess.CompletedProcess(argv, 113, b'', b'')
        clock[0] += timeout; raise subprocess.TimeoutExpired(argv, timeout)
    if scenario == 'late':
        clock[0] += 30 if timeout is None else timeout
    elif scenario == 'sleep':
        clock[0] += (15 if timeout is None else timeout) - 0.125; log['left'] = 0.125
    else:
        clock[0] += 1
    return real_run(argv, *args, **kwargs)
def sleep(seconds):
    log['sleeps'].append(seconds); clock[0] += seconds
sys.argv = [script, operation[0], config, *operation[1:]]
try:
    with mock.patch.object(subprocess, 'run', run), mock.patch.object(time, 'monotonic', lambda: clock[0]), mock.patch.object(time, 'sleep', sleep):
        runpy.run_path(script, run_name='__main__')
finally:
    with open(log_path, 'w') as output: json.dump(log, output)
"""
        log_path=self.root/'controlled-log.json'
        prior=len(state.get('mutations', []))
        result=subprocess.run([sys.executable, '-c', harness, str(SCRIPT), str(self.config), scenario, str(log_path), *operation],
                              env=self.env, cwd=self.repo, capture_output=True, text=True)
        bootouts=[m for m in self.read_state().get('mutations', [])[prior:] if m[:2] == ['launchctl', 'bootout']]
        return result, bootouts, json.loads(log_path.read_text())

    def assert_stalled_read_fails(self, upgrade):
        result, bootouts, log = self.controlled_rollback('stall', upgrade=upgrade, exiting_prints=3)
        self.assertIn('job_verify failed: service status read timed out', result.stderr, 'stalled read must fail as a timed-out observation')
        self.assertTrue(log['timeouts'] and all(t is not None and 0 < t <= 15 for t in log['timeouts']), 'each read must carry the remaining budget')
        self.assertNotEqual(result.returncode, 0); self.assertEqual(len(bootouts), 1)
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertEqual([row['exit_status'] for row in rows if row.get('step') == 'job_verify'], [124, 1])
        self.assertTrue((self.root/'.desktop-release-state.json').exists())

    def test_rollback_stalled_read_fails_at_deadline(self):
        self.assert_stalled_read_fails(upgrade=False)

    def test_upgrade_rollback_stalled_read_fails_at_deadline(self):
        self.assert_stalled_read_fails(upgrade=True)

    def test_rollback_read_cut_off_after_presence_reports_unverified_rollback(self):
        # The owned job was seen still exiting; a later read that runs into the deadline means the job outlived it.
        result, bootouts, log = self.controlled_rollback('stall_after_present', exiting_prints=10**6)
        self.assertIn('job_verify failed: service rollback not verified', result.stderr,
                      'a read cut off by the deadline after observed presence must report the unverified rollback')
        self.assertNotEqual(result.returncode, 0); self.assertEqual(len(bootouts), 1)
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertEqual([row['exit_status'] for row in rows if row.get('step') == 'job_verify'], [0, 124, 1])
        self.assertTrue((self.root/'.desktop-release-state.json').exists())

    def test_rollback_provisional_113_confirmation_read_is_bounded(self):
        result, bootouts, log = self.controlled_rollback('stall', bootout_113_absent=True)
        self.assertIn('job_remove failed: service status read timed out', result.stderr, 'stalled confirmation must fail as a timed-out observation')
        self.assertNotEqual(result.returncode, 0); self.assertEqual(log['timeouts'], [15.0])

    def assert_late_113_fails(self, upgrade):
        # The job is already gone; only the deadline separates its 113 from acceptance.
        result, bootouts, log = self.controlled_rollback('late', upgrade=upgrade)
        self.assertNotEqual(result.returncode, 0, 'late 113 must fail')
        self.assertIn('job_verify failed: service rollback not verified', result.stderr)
        self.assertEqual(len(bootouts), 1); self.assertTrue((self.root/'.desktop-release-state.json').exists())

    def test_rollback_late_113_fails(self):
        self.assert_late_113_fails(upgrade=False)

    def test_upgrade_rollback_late_113_fails(self):
        self.assert_late_113_fails(upgrade=True)

    def assert_shrinking_budget(self, timeouts):
        self.assertEqual(len(timeouts), 4); self.assertEqual(timeouts[0], 15.0)
        self.assertTrue(all(earlier > later > 0 for earlier, later in zip(timeouts, timeouts[1:])), timeouts)

    def test_rollback_in_budget_113_passes(self):
        result, bootouts, log = self.controlled_rollback('budget', exiting_prints=3)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_shrinking_budget(log['timeouts'][:4]); self.assertEqual(len(bootouts), 1)
        self.assertFalse(self.read_state()['job']); self.assertFalse((self.root/'.desktop-release-state.json').exists())

    def test_upgrade_rollback_in_budget_113_passes(self):
        result, bootouts, log = self.controlled_rollback('budget', upgrade=True, exiting_prints=3)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_shrinking_budget(log['timeouts'][:4]); self.assertEqual(len(bootouts), 1)
        self.assertTrue(self.read_state()['job']); self.assertTrue(self.read_state()['mapping'])

    def test_rollback_sleep_is_bounded_by_remaining_budget(self):
        result, bootouts, log = self.controlled_rollback('sleep', exiting_prints=3)
        self.assertTrue(log['sleeps'] and log['sleeps'][0] <= log['left'], 'sleep must be bounded by the remaining budget')
        self.assertEqual(log['timeouts'], [15.0], 'no read may start after the budget expires')
        self.assertNotEqual(result.returncode, 0); self.assertIn('job_verify failed: service rollback not verified', result.stderr)

    def test_upgrade_install_job_deadline_fails_closed(self):
        (self.repo/'package.json').write_text('{"version":"stuck-upgrade"}')
        subprocess.run(['git', 'add', 'package.json'], cwd=self.repo, check=True)
        subprocess.run(['git', 'commit', '-qm', 'stuck upgrade fixture'], cwd=self.repo, check=True)
        second = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=self.repo, text=True).strip()
        # The first release installs the earlier commit; every print after the upgrade stop advances the fake clock by one second.
        result, bootouts, log = self.controlled_rollback('budget', operation=['install', str(self.repo), second], exiting_prints=10**6)
        self.assertNotEqual(result.returncode, 0, 'persistent presence must fail the upgrade stop')
        self.assertIn('service stop not verified: service rollback not verified', result.stderr)
        self.assertEqual(len(bootouts), 1, 'upgrade must not issue a second bootout')
        self.assertEqual(log['timeouts'][0], 15.0, 'the stop must wait on the rollback deadline')
        self.assertEqual(self.read_state()['program'], str(self.root/'releases'/self.sha/'app/server/index.js'))
        self.assertFalse((self.root/'releases'/second).exists())

    def assert_rollback_fault_logged(self, flag, step, status, marker):
        self.assertEqual(self.run_release('install').returncode, 0)
        state=self.read_state(); state[flag]=True; self.state.write_text(json.dumps(state))
        result=self.run_release('rollback')
        self.assertNotEqual(result.returncode, 0); self.assertIn(step, result.stderr)
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step') == step and row.get('exit_status') == status and marker in row.get('stderr','') for row in rows))

    def test_publication_verify_fault_is_named_and_logged(self):
        self.assert_rollback_fault_logged('fail_publication_verify', 'publication_verify', 72, 'fixture publication verification failed')

    def test_job_remove_fault_is_named_and_logged(self):
        self.assert_rollback_fault_logged('fail_job_remove', 'job_remove', 73, 'fixture job removal failed')

    def test_job_verify_fault_is_named_and_logged(self):
        self.assert_rollback_fault_logged('fail_job_verify', 'job_verify', 74, 'fixture job verification failed')

    def test_listener_verify_fault_is_named_and_logged(self):
        self.assert_rollback_fault_logged('fail_listener_verify', 'listener_verify', 75, 'fixture listener verification failed')

    def assert_filesystem_fault_logged(self, operation, step):
        self.assertEqual(self.run_release('install').returncode, 0)
        harness = r"""
import json, pathlib, runpy, shutil, sys
from unittest import mock
script, config, operation = sys.argv[1:]
target = pathlib.Path(json.loads(pathlib.Path(config).read_text())['plist'])
original = pathlib.Path.unlink
def unlink(path, *args, **kwargs):
    if path == target: raise PermissionError('fixture plist removal failed')
    return original(path, *args, **kwargs)
patcher = mock.patch.object(pathlib.Path, 'unlink', unlink) if operation == 'plist' else mock.patch.object(shutil, 'rmtree', side_effect=PermissionError('fixture release removal failed'))
sys.argv = [script, 'rollback', config]
with patcher: runpy.run_path(script, run_name='__main__')
"""
        result=subprocess.run([sys.executable, '-c', harness, str(SCRIPT), str(self.config), operation],
                              env=self.env, cwd=self.repo, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0); self.assertIn(step, result.stderr)
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step') == step and row.get('exit_status') == 1 and 'fixture' in row.get('stderr','') for row in rows))

    def test_plist_remove_fault_is_named_and_logged(self):
        self.assert_filesystem_fault_logged('plist', 'plist_remove')

    def test_release_remove_fault_is_named_and_logged(self):
        self.assert_filesystem_fault_logged('release', 'release_remove')

    def test_rollback_started_from_release_uses_caller_checker_after_cleanup(self):
        self.assertEqual(self.run_release('install').returncode, 0)
        released = self.root/'releases'/self.sha/'app/scripts/desktop-release.py'
        self.assertTrue(released.is_file())
        result = subprocess.run([sys.executable, str(released), 'rollback', str(self.config)],
                                env=self.env, cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('rollback pass', result.stdout)
        self.assertFalse((self.root/'releases').exists())
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step') == 'continuity' and row.get('verdict') == 'pass' for row in rows))

    def test_desktop_readback_fault_is_named_and_logged(self):
        self.assert_rollback_fault_logged('fail_desktop_readback', 'desktop_readback', 76, 'fixture desktop readback failed')

    def test_transaction_digest_fault_is_named_and_logged(self):
        self.assertEqual(self.run_release('install').returncode, 0)
        harness = r"""
import pathlib, runpy, sys
from unittest import mock
script, config = sys.argv[1:]
target=pathlib.Path(config).parent/'.desktop-release-state.json'
original=pathlib.Path.read_bytes
def read_bytes(path):
    if path == target: raise PermissionError('fixture transaction digest failed')
    return original(path)
sys.argv=[script,'rollback',config]
with mock.patch.object(pathlib.Path,'read_bytes',read_bytes): runpy.run_path(script,run_name='__main__')
"""
        result=subprocess.run([sys.executable,'-c',harness,str(SCRIPT),str(self.config)],env=self.env,cwd=self.repo,capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0); self.assertIn('transaction',result.stderr)
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step') == 'transaction' and 'fixture transaction digest failed' in row.get('stderr','') for row in rows))

    def test_journal_write_failure_retains_step_attribution(self):
        self.assertEqual(self.run_release('install').returncode, 0)
        harness = r"""
import os, pathlib, runpy, sys
from unittest import mock
script, config=sys.argv[1:]; target=pathlib.Path(config).parent/'.desktop-rollback-log.jsonl'; original=os.write
def write(fd, data):
    if target.exists() and os.fstat(fd).st_ino == target.stat().st_ino: raise OSError('fixture journal failure')
    return original(fd,data)
sys.argv=[script,'rollback',config]
with mock.patch.object(os,'write',write): runpy.run_path(script,run_name='__main__')
"""
        result=subprocess.run([sys.executable,'-c',harness,str(SCRIPT),str(self.config)],env=self.env,cwd=self.repo,capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0); self.assertIn('config',result.stderr); self.assertIn('journal',result.stderr)
        self.assertTrue(self.read_state()['job']); self.assertTrue(self.read_state()['mapping'])

    def test_state_removal_fault_is_named_and_logged(self):
        self.assertEqual(self.run_release('install').returncode, 0)
        harness = r"""
import pathlib, runpy, sys
from unittest import mock
script, config=sys.argv[1:]; target=pathlib.Path(config).parent/'.desktop-release-state.json'; original=pathlib.Path.unlink
def unlink(path,*args,**kwargs):
    if path == target: raise PermissionError('fixture state removal failed')
    return original(path,*args,**kwargs)
sys.argv=[script,'rollback',config]
with mock.patch.object(pathlib.Path,'unlink',unlink): runpy.run_path(script,run_name='__main__')
"""
        result=subprocess.run([sys.executable,'-c',harness,str(SCRIPT),str(self.config)],env=self.env,cwd=self.repo,capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0); self.assertIn('state_remove',result.stderr)
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step')=='state_remove' and 'fixture state removal failed' in row.get('stderr','') for row in rows))

    def test_upgrade_profile_recheck_failure_is_named_and_logged(self):
        self.upgrade_for_profile_check()
        state=self.read_state(); state['drop_profile_on_print']=True; state['profile_target']=str(self.root/'profile'); self.state.write_text(json.dumps(state))
        result=self.run_release('rollback')
        self.assertNotEqual(result.returncode,0); self.assertIn('profile_recheck',result.stderr)
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step')=='profile_recheck' and row.get('exit_status') != 0 for row in rows))

    def prepare_real_continuity_checker(self):
        node=shutil.which('node'); self.assertTrue(node)
        checker=pathlib.Path(__file__).with_name('desktop-probe.cjs').resolve()
        destination=self.repo/'scripts/desktop-probe.cjs'; shutil.copyfile(checker,destination)
        subprocess.run(['git','add','scripts/desktop-probe.cjs'],cwd=self.repo,check=True)
        subprocess.run(['git','commit','-qm','real checker fixture'],cwd=self.repo,check=True)
        self.sha=subprocess.check_output(['git','rev-parse','HEAD'],cwd=self.repo,text=True).strip()
        config=json.loads(self.config.read_text());config['node']=node;self.config.write_text(json.dumps(config))
        preload=self.root/'controlled-observations.cjs'
        preload.write_text(r"""
const {EventEmitter}=require('node:events');
const child=require('node:child_process'); const original=child.execFileSync;
child.execFileSync=(program,args,options)=>{
 if(program==='ps'){
 if(process.env.CONTROL_NESTED_STDERR) return original(process.execPath,['-e',"console.error('fixture-nested-stderr');process.exit(71)"],options);
 if(process.env.CONTROL_NESTED_SUCCESS_STDERR) original(process.execPath,['-e',"console.error('fixture-nested-success-stderr')"],options);
 return '123 node /example/release/server --profile demo\n'+(process.env.CONTROL_MISSING_DAEMON?'':'456 python /example/services/chat-stream-v2/main.py --db fixture\n');
}
 if(args.includes('-F')) return args.includes('123')?'p123\nn127.0.0.1:34567\n':'p456\nn127.0.0.1:23456\n';
 if(args[0]==='serve' && args[1]==='status') return process.env.CONTROL_EMPTY_TABLES?JSON.stringify({TCP:{},Web:{}}):JSON.stringify({TCP:{443:{HTTPS:true}},Web:{'example.com:443':{Handlers:{'/':{Proxy:'http://127.0.0.1:34567'}}}}});
 return original(program,args,options);
};
const https=require('node:https');
https.get=(target,options,callback)=>{const req=new EventEmitter();req.destroy=()=>{};process.nextTick(()=>{const res=new EventEmitter();res.statusCode=200;callback(res);process.nextTick(()=>{res.emit('data',Buffer.from(JSON.stringify({ok:true,release_sha:'a'.repeat(40),build_id:'b'.repeat(16),min_protocol_version:2,max_protocol_version:2})));res.emit('end');});});return req;};
const Module=require('node:module');const load=Module._load;
class Socket extends EventEmitter {static OPEN=1;constructor(){super();this.readyState=1;process.nextTick(()=>this.emit('open'));}send(){process.nextTick(()=>this.emit('message',Buffer.from(JSON.stringify({id:1,ok:true,result:{connected:!process.env.CONTROL_DISCONNECTED,runtime_sha:'c'.repeat(40)}}))));}close(){}terminate(){}}
Module._load=function(name,parent,isMain){if(name==='ws')return {WebSocket:Socket};return load.call(this,name,parent,isMain);};
""")
        self.env['NODE_OPTIONS']='--require='+str(preload)
        expression="const p=require(process.argv[1]);p.captureCurrent(p.createIO(JSON.parse(require('fs').readFileSync(process.argv[2]))),'ws://127.0.0.1:23456').then(x=>console.log(JSON.stringify({ok:true,...x}))).catch(()=>process.exit(1))"
        baseline=subprocess.run([node,'-e',expression,str(destination),str(self.config)],env=self.env,cwd=self.repo,capture_output=True,text=True)
        self.assertEqual(baseline.returncode,0,baseline.stderr)
        receipt=self.root/'before-receipt.json';receipt.write_text(baseline.stdout);receipt.chmod(0o600)

    def test_release_started_real_checker_uses_controlled_observations(self):
        self.prepare_real_continuity_checker();self.assertEqual(self.run_release('install').returncode,0)
        released=self.root/'releases'/self.sha/'app/scripts/desktop-release.py'
        result=subprocess.run([sys.executable,str(released),'rollback',str(self.config)],env=self.env,cwd=self.repo,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr);self.assertIn('rollback pass',result.stdout)
        self.assertFalse((self.root/'releases').exists())

    def test_observed_missing_daemon_fails_after_owned_cleanup(self):
        self.prepare_real_continuity_checker();self.assertEqual(self.run_release('install').returncode,0)
        env=dict(self.env,CONTROL_MISSING_DAEMON='1')
        result=subprocess.run([sys.executable,str(SCRIPT),'rollback',str(self.config)],env=env,cwd=self.repo,capture_output=True,text=True)
        self.assertEqual(result.returncode,1,result.stderr);self.assertIn('continuity',result.stderr)
        self.assertFalse((self.root/'desktop.plist').exists());self.assertFalse((self.root/'releases').exists())
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step')=='continuity' and row.get('verdict')=='fail' for row in rows))

    def test_upgrade_plist_restore_fault_is_named_and_logged(self):
        self.upgrade_for_profile_check()
        harness=r"""
import json, os, pathlib, runpy, sys
from unittest import mock
script,config=sys.argv[1:];target=pathlib.Path(json.loads(pathlib.Path(config).read_text())['plist']);original=os.replace
def replace(src,dst,*args,**kwargs):
    if pathlib.Path(dst)==target: raise PermissionError('fixture upgrade restoration failed')
    return original(src,dst,*args,**kwargs)
sys.argv=[script,'rollback',config]
with mock.patch.object(os,'replace',replace): runpy.run_path(script,run_name='__main__')
"""
        result=subprocess.run([sys.executable,'-c',harness,str(SCRIPT),str(self.config)],env=self.env,cwd=self.repo,capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0);self.assertIn('plist_restore',result.stderr)
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step')=='plist_restore' and 'fixture upgrade restoration failed' in row.get('stderr','') for row in rows))

    def test_upgrade_plist_restore_noop_is_named_and_logged(self):
        self.upgrade_for_profile_check()
        harness = r"""
import json, os, pathlib, runpy, sys
from unittest import mock
script,config=sys.argv[1:];target=pathlib.Path(json.loads(pathlib.Path(config).read_text())['plist']);original=os.replace
def replace(src,dst,*args,**kwargs):
    if pathlib.Path(dst)==target: return None
    return original(src,dst,*args,**kwargs)
sys.argv=[script,'rollback',config]
with mock.patch.object(os,'replace',replace): runpy.run_path(script,run_name='__main__')
"""
        result=subprocess.run([sys.executable,'-c',harness,str(SCRIPT),str(self.config)],env=self.env,cwd=self.repo,capture_output=True,text=True)
        self.assertEqual(result.returncode,1,result.stderr);self.assertIn('plist_restore',result.stderr)
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step')=='plist_restore' and row.get('exit_status') != 0 for row in rows))

    def test_continuity_subprocess_stderr_is_journaled(self):
        self.prepare_real_continuity_checker();self.assertEqual(self.run_release('install').returncode,0)
        env=dict(self.env,CONTROL_NESTED_STDERR='1')
        result=subprocess.run([sys.executable,str(SCRIPT),'rollback',str(self.config)],env=env,cwd=self.repo,capture_output=True,text=True)
        self.assertEqual(result.returncode,2,result.stderr);self.assertIn('continuity_unproven',result.stderr)
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step')=='continuity' and row.get('exit_status') != 0 and 'fixture-nested-stderr' in row.get('stderr','') for row in rows))

    def test_continuity_successful_nested_command_stderr_is_journaled(self):
        self.prepare_real_continuity_checker();self.assertEqual(self.run_release('install').returncode,0)
        env=dict(self.env,CONTROL_NESTED_SUCCESS_STDERR='1')
        result=subprocess.run([sys.executable,str(SCRIPT),'rollback',str(self.config)],env=env,cwd=self.repo,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr);self.assertIn('rollback pass',result.stdout)
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step')=='continuity' and row.get('exit_status') == 0 and 'fixture-nested-success-stderr' in row.get('stderr','') for row in rows))

    def assert_observed_loss_fails(self, flag):
        self.prepare_real_continuity_checker();self.assertEqual(self.run_release('install').returncode,0)
        env=dict(self.env,**{flag:'1'})
        result=subprocess.run([sys.executable,str(SCRIPT),'rollback',str(self.config)],env=env,cwd=self.repo,capture_output=True,text=True)
        self.assertEqual(result.returncode,1,result.stderr);self.assertIn('continuity failed',result.stderr)
        self.assertFalse((self.root/'desktop.plist').exists());self.assertFalse((self.root/'releases').exists())
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step')=='continuity' and row.get('verdict')=='fail' for row in rows))

    def test_observed_disconnected_daemon_fails_after_owned_cleanup(self):
        self.assert_observed_loss_fails('CONTROL_DISCONNECTED')

    def test_observed_empty_publication_fails_after_owned_cleanup(self):
        self.assert_observed_loss_fails('CONTROL_EMPTY_TABLES')

    def test_journal_append_failure_during_continuity_fails_the_step(self):
        self.assertEqual(self.run_release('install').returncode, 0)
        harness = r"""
import os, pathlib, runpy, subprocess, sys
from unittest import mock
script, config = sys.argv[1:]; target = pathlib.Path(config).parent/'.desktop-rollback-log.jsonl'
original_run, original_write = subprocess.run, os.write
state = {'checker_done': False, 'failed': False}
def run(argv, *args, **kwargs):
    result = original_run(argv, *args, **kwargs)
    if len(argv) == 5 and argv[2] == 'continuity': state['checker_done'] = True
    return result
def write(fd, data):
    if state['checker_done'] and not state['failed'] and target.exists() and os.fstat(fd).st_ino == target.stat().st_ino:
        state['failed'] = True
        raise OSError('fixture journal append failed')
    return original_write(fd, data)
sys.argv = [script, 'rollback', config]
with mock.patch.object(subprocess, 'run', run), mock.patch.object(os, 'write', write): runpy.run_path(script, run_name='__main__')
"""
        result=subprocess.run([sys.executable,'-c',harness,str(SCRIPT),str(self.config)],env=self.env,cwd=self.repo,capture_output=True,text=True)
        self.assertEqual(result.returncode,1,result.stderr);self.assertIn('continuity failed',result.stderr);self.assertNotIn('continuity_unproven',result.stderr)
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step')=='continuity' and row.get('exit_status')==1 and 'journal' in row.get('stderr','') for row in rows))
        self.assertFalse(any(row.get('step')=='continuity' and 'verdict' in row for row in rows))

    def assert_upgrade_rollback_fault_logged(self, flag, step, status, marker):
        self.upgrade_for_profile_check()
        state=self.read_state(); state[flag]=True; self.state.write_text(json.dumps(state))
        result=self.run_release('rollback')
        self.assertNotEqual(result.returncode,0);self.assertIn(step,result.stderr)
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step')==step and row.get('exit_status')==status and marker in row.get('stderr','') for row in rows))

    def test_upgrade_job_restore_fault_is_named_and_logged(self):
        self.assert_upgrade_rollback_fault_logged('fail_job_restore','job_restore',77,'fixture job restoration failed')

    def test_upgrade_service_verify_fault_is_named_and_logged(self):
        self.assert_upgrade_rollback_fault_logged('fail_service_verify','service_verify',1,'listener identity not verified')

    def test_upgrade_state_restore_fault_is_named_and_logged(self):
        self.upgrade_for_profile_check()
        harness=r"""
import os, pathlib, runpy, sys
from unittest import mock
script,config=sys.argv[1:];target=pathlib.Path(config).parent/'.desktop-release-state.json';original=os.replace
def replace(src,dst,*args,**kwargs):
    if pathlib.Path(dst)==target: raise PermissionError('fixture state restoration failed')
    return original(src,dst,*args,**kwargs)
sys.argv=[script,'rollback',config]
with mock.patch.object(os,'replace',replace): runpy.run_path(script,run_name='__main__')
"""
        result=subprocess.run([sys.executable,'-c',harness,str(SCRIPT),str(self.config)],env=self.env,cwd=self.repo,capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0);self.assertIn('state_restore',result.stderr)
        rows=[json.loads(line) for line in (self.root/'.desktop-rollback-log.jsonl').read_text().splitlines()]
        self.assertTrue(any(row.get('step')=='state_restore' and row.get('exit_status')==1 and 'fixture state restoration failed' in row.get('stderr','') for row in rows))

    def test_profile_credential_symlink_is_refused_before_activation(self):
        link = self.root/'credential-link'; link.symlink_to(self.root/'credential')
        target = self.root/'profile'; source = target.read_text(); profile = json.loads(source[len('module.exports = '):-2])
        profile['chatStream']['tokenPath'] = str(link)
        target.write_text('module.exports = '+json.dumps(profile)+';\n')
        result = self.run_release('install')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('private input unavailable', result.stderr)
        self.assertFalse((self.root/'releases').exists())
        self.assertFalse(self.read_state()['job'])

    def test_listener_collision_stops_before_mutation(self):
        with socket.socket() as blocker:
            blocker.bind(('127.0.0.1', self.port))
            result = self.run_release('install')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('release operation failed', result.stderr)
        self.assertFalse(self.read_state()['job'])
        self.assertFalse((self.root/'releases').exists())

if __name__ == '__main__': unittest.main()
