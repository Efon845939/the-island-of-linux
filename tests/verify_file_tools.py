#!/usr/bin/env python3
"""Guards of the assistant's file tools, in a throwaway home folder: paths, secrets, approval checks, backups."""
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import unittest
from unittest import mock

p = Path(__file__).resolve().parents[1]/'com.arvin.dynamicisland/contents/code/linux_tools.py'
spec = importlib.util.spec_from_file_location('linux_tools', p)
tools = importlib.util.module_from_spec(spec); spec.loader.exec_module(tools)


class FileTools(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(os.path.realpath(self.temp.name))
        tools.HOME = self.home
        tools.FILE_BACKUPS = self.home/'.local/share/efon-island/file-backups'
        self.root = self.home/'Notlar'; self.root.mkdir()
        (self.root/'a.txt').write_text('bir\niki\nüç\n', encoding='utf-8')
        self.roots = [str(self.root)]

    def tearDown(self):
        self.temp.cleanup()

    def call(self, **request):
        return tools.file_tool(json.dumps({'roots': self.roots, **request}))

    def refused(self, **request):
        with self.assertRaises(ValueError): self.call(**request)

    def apply(self, **request):
        return tools.file_apply(json.dumps({'roots': self.roots, **request}))

    def test_reads_inside_the_folder(self):
        self.assertEqual(self.call(tool='read', path='a.txt')['content'], 'bir\niki\nüç\n')
        self.assertEqual(self.call(tool='read', path=str(self.root/'a.txt'))['total_chars'], 11)
        self.assertEqual([row['name'] for row in self.call(tool='list')['entries']], ['a.txt'])
        self.assertEqual(self.call(tool='find', name='A.T')['matches'], [str(self.root/'a.txt')])

    def test_long_file_is_paged(self):
        (self.root/'long.txt').write_text('x' * (tools.FILE_READ_CHARS + 5))
        first = self.call(tool='read', path='long.txt')
        self.assertEqual(first['next_offset'], tools.FILE_READ_CHARS)
        self.assertIsNone(self.call(tool='read', path='long.txt', offset=first['next_offset'])['next_offset'])

    def test_no_way_out_of_the_folder(self):
        (self.home/'disari.txt').write_text('gizli')
        (self.root/'bag').symlink_to(self.home/'disari.txt')
        (self.root/'bagdizin').symlink_to(self.home)
        for path in ['../disari.txt', str(self.home/'disari.txt'), 'bag', 'bagdizin/disari.txt', '/etc/passwd', '~/disari.txt']:
            self.refused(tool='read', path=path)
            self.refused(tool='prepare', path=path, old_text='gizli', new_text='x')
        self.refused(tool='list', path='..')
        self.refused(tool='prepare', path='../yeni.txt', new_text='x')

    def test_secrets_stay_closed(self):
        (self.root/'.env').write_text('A=1'); (self.root/'id_rsa').write_text('k'); (self.root/'parolalarım.txt').write_text('p')
        (self.root/'MY_TOKEN.txt').write_text('t'); (self.root/'.git').mkdir(); (self.root/'.git/config').write_text('c')
        for path in ['.env', 'id_rsa', 'parolalarım.txt', 'MY_TOKEN.txt', '.git/config']:
            self.refused(tool='read', path=path)
        self.refused(tool='prepare', path='.bashrc', new_text='x')
        for name in ['ŞİFRELER.txt', 'ŞIFRE.txt', 'şifre.txt', 'PAROLA.md']:
            (self.root/name).write_text('p'); self.refused(tool='read', path=name)
        names = [row['name'] for row in self.call(tool='list')['entries']]
        self.assertEqual(names, ['a.txt'])
        self.assertEqual(self.call(tool='find', name='env')['matches'], [])

    def test_bad_folders_are_ignored(self):
        for roots in [[], [str(self.home/'.ssh')], ['/etc'], ['/'], [str(self.root/'yok')], 'x', [5]]:
            with self.assertRaises(ValueError): tools.file_tool(json.dumps({'roots': roots, 'tool': 'list'}))
        (self.home/'.ssh').mkdir()
        with self.assertRaises(ValueError): tools.file_tool(json.dumps({'roots': [str(self.home/'.ssh')], 'tool': 'list'}))

    def test_only_text(self):
        (self.root/'b.bin').write_bytes(b'a\x00b'); (self.root/'c.txt').write_bytes(b'\xff\xfe')
        self.refused(tool='read', path='b.bin'); self.refused(tool='read', path='c.txt')
        os.mkfifo(self.root/'boru')
        self.refused(tool='read', path='boru')

    def test_prepare_writes_nothing(self):
        change = self.call(tool='prepare', path='a.txt', old_text='iki', new_text='İKİ', reason='r')
        self.assertIn('-iki', change['diff']); self.assertIn('+İKİ', change['diff'])
        self.assertEqual((self.root/'a.txt').read_text(encoding='utf-8'), 'bir\niki\nüç\n')
        self.call(tool='prepare', path='yeni.txt', new_text='x')
        self.assertFalse((self.root/'yeni.txt').exists())

    def test_edit_needs_one_exact_match(self):
        (self.root/'d.txt').write_text('aa aa')
        self.refused(tool='prepare', path='d.txt', old_text='aa', new_text='b')
        self.refused(tool='prepare', path='d.txt', old_text='yok', new_text='b')
        self.refused(tool='prepare', path='d.txt', new_text='b')
        self.refused(tool='prepare', path='d.txt', old_text='aa aa', new_text='aa aa')

    def test_hidden_characters_are_refused(self):
        for text in ['a‮b', 'a​b', 'a\x07b']:
            self.refused(tool='prepare', path='a.txt', old_text='iki', new_text=text)
        (self.root/'e.txt').write_text('bir‮iki\nson\n', encoding='utf-8')
        self.refused(tool='prepare', path='e.txt', old_text='son', new_text='SON')

    def test_apply_backs_up_and_keeps_mode(self):
        target = self.root/'a.txt'; target.chmod(0o640)
        digest = self.call(tool='prepare', path='a.txt', old_text='iki', new_text='2')['sha256']
        done = self.apply(path='a.txt', old_text='iki', new_text='2', sha256=digest)
        self.assertEqual(target.read_text(encoding='utf-8'), 'bir\n2\nüç\n')
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o640)
        backup = Path(done['backup'])
        self.assertEqual(backup.read_text(encoding='utf-8'), 'bir\niki\nüç\n')
        self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o600)
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ['a.txt'])

    def test_apply_refuses_a_file_that_changed(self):
        digest = self.call(tool='prepare', path='a.txt', old_text='iki', new_text='2')['sha256']
        (self.root/'a.txt').write_text('bir\niki\nüç\ndört\n', encoding='utf-8')
        with self.assertRaises(ValueError): self.apply(path='a.txt', old_text='iki', new_text='2', sha256=digest)
        with self.assertRaises(ValueError): self.apply(path='a.txt', old_text='iki', new_text='2')
        self.assertIn('dört', (self.root/'a.txt').read_text(encoding='utf-8'))

    def test_apply_rechecks_the_path(self):
        (self.home/'disari.txt').write_text('iki')
        digest = self.call(tool='prepare', path='a.txt', old_text='iki', new_text='2')['sha256']
        with self.assertRaises(ValueError): self.apply(path=str(self.home/'disari.txt'), old_text='iki', new_text='2', sha256=digest)
        self.assertEqual((self.home/'disari.txt').read_text(), 'iki')

    def test_new_file(self):
        done = self.apply(path='yeni.txt', new_text='merhaba\n', sha256='')
        self.assertEqual((self.root/'yeni.txt').read_text(), 'merhaba\n')
        self.assertEqual(done['backup'], '')
        self.assertEqual(stat.S_IMODE((self.root/'yeni.txt').stat().st_mode), 0o644)
        with self.assertRaises(ValueError): self.apply(path='yeni.txt', new_text='ezme', sha256='')
        self.refused(tool='prepare', path='olmayan/yeni.txt', new_text='x')

    def test_reports_through_main(self):
        self.assertIn('items', self.apply(path='z.txt', new_text='x\n', sha256=''))

    # ---- Regression tests for wip-20261106/guvenlik-incelemesi.md ----

    def test_f1_line_breaks_other_than_newline_are_refused(self):
        # bash and sh do not split on these; str.splitlines (the old diff) did, so the card showed "#; echo PWNED" as a comment.
        for text in ['safe\rtext\n', 'safe text\n', 'safe text\n', 'safe\x85text\n', 'true\r#; echo PWNED\n']:
            self.refused(tool='prepare', path='inv.txt', old_text='', new_text=text)
        (self.root/'run.sh').write_text('echo start\ntrue\n')
        for text in ['true\r#; echo PWNED-CR', 'true #; echo PWNED-LS', 'true\x85#; echo PWNED-NEL']:
            self.refused(tool='prepare', path='run.sh', old_text='true', new_text=text)
        self.refused(tool='prepare', path='run.sh', old_text='true\r', new_text='x')
        # Same characters already in the file, inside the shown part of the diff: refused as well.
        (self.root/'cr.sh').write_text('echo start\ntrue\r#; echo PWNED\nson\n')
        self.refused(tool='prepare', path='cr.sh', old_text='son', new_text='SON')

    def test_f1_diff_is_split_on_newline_only(self):
        change = self.call(tool='prepare', path='a.txt', old_text='iki', new_text='iki\nyeni')
        self.assertEqual(change['diff'], ['@@ -1,3 +1,4 @@', ' bir', ' iki', '+yeni', ' üç'])
        change = self.call(tool='prepare', path='yeni.txt', new_text='satır 1\nsatır 2\n')
        self.assertEqual(change['diff'], ['@@ -0,0 +1,2 @@', '+satır 1', '+satır 2'])

    def test_f1_invisible_characters_from_the_report_are_refused(self):
        for char in ['؜', '­', '\U000e0000', '\U000e0041', '᠎', 'ㅤ', '️', '͏', '‍', '⁦', '', '\U0010ffff', '͸', '\x1b']:
            self.refused(tool='prepare', path='a.txt', old_text='iki', new_text='i' + char + 'ki')
            self.refused(tool='prepare', path='yeni.txt', old_text='', new_text='x' + char)
        # A lone surrogate (possible in the model's JSON) is refused, not a crash.
        with self.assertRaises(ValueError): tools.file_tool('{"roots": %s, "tool": "prepare", "path": "yeni.txt", "new_text": "a\\ud800b"}' % json.dumps(self.roots))

    def test_f1_ordinary_text_still_works(self):
        for text in ['tab\there', 'Türkçe ğüşıöç İ', 'emoji ❤️ 👍', 'NFD şi' + unicodedata.normalize('NFD', 'ş')]:
            self.call(tool='prepare', path='a.txt', old_text='iki', new_text=text)

    def test_f1_unusual_spaces_are_written_out_on_the_card(self):
        diff = self.call(tool='prepare', path='a.txt', old_text='iki', new_text='rm -rf　x')['diff']
        self.assertIn('+rm\\u00a0-rf\\u3000x', diff)

    def test_f1_crlf_files_stay_editable_and_crlf(self):
        (self.root/'win.txt').write_bytes(b'bir\r\niki\r\n')
        change = self.call(tool='prepare', path='win.txt', old_text='iki', new_text='2')
        self.assertEqual(change['diff'], ['@@ -1,2 +1,2 @@', ' bir', '-iki', '+2'])
        self.apply(path='win.txt', old_text='iki', new_text='2', sha256=change['sha256'])
        self.assertEqual((self.root/'win.txt').read_bytes(), b'bir\r\n2\r\n')
        change = self.call(tool='prepare', path='win.txt', old_text='2\r\n', new_text='2\r\nüç\r\n')
        self.assertIn('+üç', change['diff'])

    def test_f2_path_spoofing_is_refused(self):
        for path in ['fatura‮txt.sh', 'rapor\nOK.txt', 'a\tb.txt', 'x​.txt', 'alt satir.txt', 'gizli\U000e0041.txt', 'aㅤ.txt']:
            self.refused(tool='prepare', path=path, new_text='x')
            self.refused(tool='read', path=path)
        (self.root/'kötü‮txt.sh').write_text('x')
        self.assertNotIn('kötü‮txt.sh', [row['name'] for row in self.call(tool='list')['entries']])
        self.assertEqual(self.call(tool='find', name='kötü')['matches'], [])

    def closed_names(self):
        nfd = lambda text: unicodedata.normalize('NFD', text)
        return [nfd('şifre.txt'), 'ｔｏｋｅｎ.txt', 'keys.txt', 'api_key.txt', 'apikey.txt', 'wallet.dat', 'prod.env', 'private.asc',
                'seed-phrase.txt', 'recovery-codes.txt', 'pass.txt', 'mnemonic.txt', 'kasa.kdb', 'yedek.age', nfd('ŞİFRE.txt'),
                'ŞİFRE.txt', 'ŞIFRE.txt', 'Şifre.txt', 'şifrem.txt', 'sifrelerim.txt', 'PAROLA.md', 'parolam.txt', 'Token.TXT',
                'ID_RSA', 'my.KEY', 'Passwords.txt', 'ＰＡＳＳＷＯＲＤ.txt', 'anahtarlar.txt', 'cüzdan.txt']

    def test_f3_secret_names_are_closed_in_every_spelling(self):
        for name in self.closed_names():
            (self.root/name).write_text('gizli')
            self.refused(tool='read', path=name)
            self.refused(tool='prepare', path=name, old_text='gizli', new_text='x')
        self.assertEqual([row['name'] for row in self.call(tool='list')['entries']], ['a.txt'])
        for part in ['ifre', 'token', 'key', 'wallet', 'env', 'asc', 'seed', 'recovery', 'pass', 'ＰＡＳＳ']:
            self.assertEqual(self.call(tool='find', name=part)['matches'], [], part)
        folder = self.root/unicodedata.normalize('NFD', 'Şifreler'); folder.mkdir(); (folder/'gmail.txt').write_text('p')
        self.refused(tool='read', path=str(folder/'gmail.txt'))
        self.assertEqual(self.call(tool='find', name='gmail')['matches'], [])
        self.refused(tool='prepare', path='．env', new_text='x')

    def test_f3_ordinary_names_stay_open(self):
        for name in ['ödev.md', 'İstanbul notları.txt', 'Kimya.txt', 'compass.txt', 'passport.txt', 'Iğdır.txt']:
            (self.root/name).write_text('ok')
            self.assertEqual(self.call(tool='read', path=name)['content'], 'ok', name)

    def secret_home(self):
        ssh = self.home/'.ssh'; ssh.mkdir()
        (ssh/'id_ed25519').write_text('FAKE-PRIVATE-KEY'); (ssh/'config').write_text('Host x\n')
        return ssh

    def test_f4_hard_link_to_a_closed_file_is_refused(self):
        ssh = self.secret_home()
        os.link(ssh/'id_ed25519', self.root/'notes.txt')
        self.refused(tool='read', path='notes.txt')
        self.refused(tool='prepare', path='notes.txt', old_text='FAKE', new_text='x')
        with self.assertRaises(ValueError): self.apply(path='notes.txt', old_text='FAKE', new_text='x', sha256='')
        self.assertEqual(self.call(tool='find', name='notes')['matches'], [])
        self.assertNotIn('notes.txt', [row['name'] for row in self.call(tool='list')['entries']])
        self.assertFalse(tools.FILE_BACKUPS.exists())
        self.assertEqual((ssh/'id_ed25519').read_text(), 'FAKE-PRIVATE-KEY')

    def swap_after_check(self, folder, target):
        """The folder is replaced by a symlink to `target` right after file_path checked the path (report F5/F6 repro)."""
        original = tools.file_path
        def swapped(raw, roots):
            result = original(raw, roots)
            folder.rename(folder.with_name(folder.name + '-eski')); folder.symlink_to(target)
            return result
        return mock.patch.object(tools, 'file_path', swapped)

    def test_f5_folder_swapped_after_the_check_does_not_leak(self):
        ssh = self.secret_home()
        inbox = self.root/'inbox'; inbox.mkdir(); (inbox/'config').write_text('zararsız\n')
        with self.swap_after_check(inbox, ssh):
            with self.assertRaises(ValueError): self.call(tool='read', path='inbox/config')

    def test_f5_racing_swap_never_leaks(self):
        ssh = self.secret_home()
        inbox = self.root/'inbox'; inbox.mkdir(); (inbox/'config').write_text('zararsız\n')
        real = self.root/'inbox-real'; link = self.root/'inbox-link'; inbox.rename(real); link.symlink_to(ssh)
        os.symlink('inbox-real', self.root/'inbox')
        (self.root/'inbox').unlink(); real.rename(inbox)
        stop = threading.Event()
        def swapper():
            while not stop.is_set():
                try:
                    os.rename(inbox, real); os.rename(link, inbox)
                    os.rename(inbox, link); os.rename(real, inbox)
                except OSError: pass
        thread = threading.Thread(target=swapper); thread.start()
        leaked = 0; reads = 0; ends = time.monotonic() + 1.5
        try:
            while time.monotonic() < ends:
                reads += 1
                try:
                    if 'Host x' in self.call(tool='read', path='inbox/config')['content']: leaked += 1
                except ValueError: pass
        finally:
            stop.set(); thread.join()
        self.assertGreater(reads, 50)
        self.assertEqual(leaked, 0)

    def test_f6_folder_swapped_before_the_write_does_not_write_outside(self):
        autostart = self.home/'.config/autostart'; autostart.mkdir(parents=True)
        (autostart/'run.desktop').write_text('Name=ORIGINAL\n')
        work = self.root/'work'; work.mkdir(); (work/'run.desktop').write_text('Name=ORIGINAL\n')
        digest = self.call(tool='prepare', path='work/run.desktop', old_text='Name=ORIGINAL', new_text='Name=B')['sha256']
        with self.swap_after_check(work, autostart):
            with self.assertRaises(ValueError): self.apply(path='work/run.desktop', old_text='Name=ORIGINAL', new_text='Name=B', sha256=digest)
        self.assertEqual((autostart/'run.desktop').read_text(), 'Name=ORIGINAL\n')
        self.assertEqual(sorted(path.name for path in autostart.iterdir()), ['run.desktop'])

    def test_f7_planted_symlinks_in_the_backups_folder_are_never_followed(self):
        outside = self.home/'outside'; outside.mkdir()
        tools.FILE_BACKUPS.mkdir(parents=True)
        digest = self.call(tool='prepare', path='a.txt', old_text='iki', new_text='2')['sha256']
        now = time.time()
        for second in range(-1, 4):
            name = time.strftime('%Y%m%d-%H%M%S', time.localtime(now + second)) + '-' + digest[:8] + '-a.txt'
            (tools.FILE_BACKUPS/name).symlink_to(outside/'planted.txt')
        (tools.FILE_BACKUPS/'dangling').symlink_to(self.home/'yok')
        done = self.apply(path='a.txt', old_text='iki', new_text='2', sha256=digest)
        self.assertFalse((outside/'planted.txt').exists())
        backup = Path(done['backup'])
        self.assertFalse(backup.is_symlink()); self.assertEqual(backup.read_text(encoding='utf-8'), 'bir\niki\nüç\n')
        self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o600)

    def test_f7_backups_folder_as_a_symlink_is_refused(self):
        outside = self.home/'outside'; outside.mkdir()
        tools.FILE_BACKUPS.parent.mkdir(parents=True); tools.FILE_BACKUPS.symlink_to(outside)
        digest = self.call(tool='prepare', path='a.txt', old_text='iki', new_text='2')['sha256']
        with self.assertRaises(ValueError): self.apply(path='a.txt', old_text='iki', new_text='2', sha256=digest)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertEqual((self.root/'a.txt').read_text(encoding='utf-8'), 'bir\niki\nüç\n')

    def test_f7_backup_names_are_safe_and_rotation_keeps_the_newest(self):
        (self.root/'ödev notu.txt').write_text('x\n')
        digest = self.call(tool='prepare', path='ödev notu.txt', old_text='x', new_text='y')['sha256']
        name = Path(self.apply(path='ödev notu.txt', old_text='x', new_text='y', sha256=digest)['backup']).name
        self.assertRegex(name, r'^[A-Za-z0-9._-]+$')
        with mock.patch.object(tools, 'FILE_BACKUPS_KEPT', 2):
            for text in ['y', 'z', 'w']:
                digest = self.call(tool='prepare', path='a.txt', old_text='iki' if text == 'y' else prev, new_text=text)['sha256']
                self.apply(path='a.txt', old_text='iki' if text == 'y' else prev, new_text=text, sha256=digest); prev = text
        self.assertEqual(len([path for path in tools.FILE_BACKUPS.iterdir() if path.is_file()]), 2)

    def test_f10_new_file_follows_the_umask(self):
        previous = os.umask(0o077)
        try: self.apply(path='gizli-degil.txt', new_text='x\n', sha256='')
        finally: os.umask(previous)
        self.assertEqual(stat.S_IMODE((self.root/'gizli-degil.txt').stat().st_mode), 0o600)

    def test_f10_old_text_is_capped(self):
        (self.root/'big.txt').write_text('a' * 30000)
        self.refused(tool='prepare', path='big.txt', old_text='a' * (tools.FILE_OLD_TEXT_MAX + 1), new_text='b')

    def test_f10_request_on_stdin(self):
        request = {'kind': 'files', 'operation': 'read', 'id': json.dumps({'roots': self.roots, 'tool': 'read', 'path': 'a.txt'})}
        done = subprocess.run([sys.executable, '-I', str(p), '-'], input=json.dumps(request), capture_output=True, text=True, timeout=20,
                              env={**os.environ, 'HOME': str(self.home)})
        self.assertEqual(json.loads(done.stdout)['content'], 'bir\niki\nüç\n', done.stdout + done.stderr)

    def test_f10_chat_history_is_made_private(self):
        store = self.home/'.local/share/plasmashell/QML/OfflineStorage/Databases'; store.mkdir(parents=True)
        base = __import__('hashlib').md5(b'EfonIslandChats').hexdigest()
        (store/(base + '.sqlite')).write_bytes(b'db'); (store/(base + '.sqlite')).chmod(0o644)
        outside = self.home/'other.ini'; outside.write_text('x'); outside.chmod(0o644)
        (store/(base + '.ini')).symlink_to(outside)
        with mock.patch.object(tools, 'CHAT_STORE', store):
            self.assertEqual(tools.harden_chat_store(), {'items': [], 'hardened': 1})
        self.assertEqual(stat.S_IMODE((store/(base + '.sqlite')).stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(outside.stat().st_mode), 0o644)
        # Through the helper protocol, as the native adapter calls it: "items" means no follow-up read.
        (store/(base + '.sqlite')).chmod(0o644)
        request = {'kind': 'chats', 'operation': 'harden', 'id': ''}
        done = subprocess.run([sys.executable, '-I', str(p), json.dumps(request)], capture_output=True, text=True, timeout=20, env={**os.environ, 'HOME': str(self.home)})
        reply = json.loads(done.stdout)
        self.assertEqual((reply.get('items'), reply.get('hardened')), ([], 1), done.stdout + done.stderr)
        self.assertEqual(stat.S_IMODE((store/(base + '.sqlite')).stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(outside.stat().st_mode), 0o644)

    def test_append_mode_existing_and_new(self):
        # Appending to an existing file preserves earlier lines and adds a newline boundary when missing.
        (self.root/'no_nl.txt').write_text('ilk satir', encoding='utf-8')
        prep = self.call(tool='prepare', mode='append', path='no_nl.txt', new_text='ikinci satir')
        self.assertTrue(prep['exists'])
        self.assertEqual(prep['mode'], 'append')
        done = tools.file_apply(json.dumps({'roots': self.roots, 'path': 'no_nl.txt', 'mode': 'append', 'new_text': 'ikinci satir', 'sha256': prep['sha256']}))
        self.assertTrue(done['applied'])
        self.assertEqual((self.root/'no_nl.txt').read_text(encoding='utf-8'), 'ilk satir\nikinci satir')
        self.assertTrue(Path(done['backup']).exists())
        # Append can also create a new file cleanly when absent, still refusing secret names or empty text.
        self.refused(tool='prepare', mode='append', path='no_nl.txt', old_text='ilk', new_text='x')
        self.refused(tool='prepare', mode='append', path='no_nl.txt', new_text='')
        self.refused(tool='prepare', mode='append', path='.env', new_text='SECRET=1')
        new_prep = self.call(tool='prepare', mode='append', path='eklenen.txt', new_text='yeni baslangic\n')
        self.assertFalse(new_prep['exists'])
        tools.file_apply(json.dumps({'roots': self.roots, 'path': 'eklenen.txt', 'mode': 'append', 'new_text': 'yeni baslangic\n', 'sha256': ''}))
        self.assertEqual((self.root/'eklenen.txt').read_text(encoding='utf-8'), 'yeni baslangic\n')

    def test_create_dirs_prepare_is_side_effect_free_and_safe(self):
        # Prepare never creates folders before explicit user approval.
        prep = self.call(tool='prepare', mode='replace', create_dirs=True, path='proje/alt/not.txt', new_text='merhaba\n')
        self.assertFalse(prep['exists'])
        self.assertFalse((self.root/'proje').exists())
        # Hidden/secret parent directory names stay blocked even with create_dirs=True.
        self.refused(tool='prepare', mode='replace', create_dirs=True, path='.gizli/not.txt', new_text='x')
        self.refused(tool='prepare', mode='replace', create_dirs=True, path='secrets/not.txt', new_text='x')
        # Apply creates missing dirs safely and writes the new file.
        done = tools.file_apply(json.dumps({'roots': self.roots, 'path': 'proje/alt/not.txt', 'mode': 'replace', 'create_dirs': True, 'new_text': 'merhaba\n', 'sha256': ''}))
        self.assertTrue(done['applied'])
        self.assertEqual((self.root/'proje/alt/not.txt').read_text(encoding='utf-8'), 'merhaba\n')


if __name__ == '__main__':
    unittest.main()
