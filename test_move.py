import errno
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

import move


class RemoveFileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        # 两种路由都限制在临时目录，避免临时路径中的 f- 触发收藏路由。
        self.enterContext(patch.object(move, 'base_path', str(self.root)))
        self.enterContext(patch.object(move, 'base_favor_path', str(self.root)))

    def readonly_file(self, path):
        path.write_text('old', encoding='utf-8')
        path.chmod(stat.S_IREAD)
        self.addCleanup(lambda: path.chmod(stat.S_IWRITE) if path.exists() else None)

    @unittest.skipUnless(os.name == 'nt', 'Windows read-only deletion behavior')
    def test_removes_readonly_file(self):
        path = self.root / 'readonly.txt'
        self.readonly_file(path)
        move.remove_file(str(path))
        self.assertFalse(path.exists())

    @unittest.skipUnless(os.name == 'nt', 'Windows read-only deletion behavior')
    def test_removes_directory_with_nested_readonly_file(self):
        directory = self.root / 'album'
        nested = directory / 'nested'
        nested.mkdir(parents=True)
        self.readonly_file(nested / 'photo.jpg')
        move.remove_file(str(directory))
        self.assertFalse(directory.exists())

    @unittest.skipUnless(os.name == 'nt', 'Windows read-only deletion behavior')
    def test_replaces_destination_containing_readonly_file(self):
        source = self.root / 'source'
        source.mkdir()
        (source / 'new.txt').write_text('new', encoding='utf-8')
        target = self.root / 'archive' / 'album'
        target.mkdir(parents=True)
        self.readonly_file(target / 'old.txt')
        with patch.object(move, 'base_path', str(self.root)):
            move.move_file(str(source), '/archive', 'album')
        self.assertFalse(source.exists())
        self.assertEqual([p.name for p in target.iterdir()], ['new.txt'])
        self.assertEqual((target / 'new.txt').read_text(encoding='utf-8'), 'new')

    def test_creates_missing_parents_before_rename(self):
        source = self.root / 'source'
        source.mkdir()
        with patch.object(move.shutil, 'copytree', side_effect=AssertionError):
            move.move_file(str(source), '/archive/photos/', 'album')
        self.assertTrue((self.root / 'archive/photos/album').is_dir())
        self.assertFalse(source.exists())

    @unittest.skipUnless(os.name == 'nt', 'Windows read-only deletion behavior')
    def test_copy_fallback_removes_readonly_sources(self):
        archive = self.root / 'archive'
        archive.mkdir()
        for name in ('album', 'single.jpg'):
            with self.subTest(name=name):
                source = self.root / name
                photo = source
                if name == 'album':
                    photo = source / 'nested/photo.jpg'
                    photo.parent.mkdir(parents=True)
                self.readonly_file(photo)
                target = archive / photo.relative_to(self.root)
                self.addCleanup(lambda p=target: p.chmod(stat.S_IWRITE) if p.exists() else None)
                with patch.object(move.os, 'rename', side_effect=OSError(errno.EXDEV, 'cross-device')):
                    move.move_file(str(source), '/archive', name)
                self.assertFalse(source.exists())
                self.assertEqual(target.read_bytes(), b'old')
                self.assertFalse(target.stat().st_mode & stat.S_IWRITE)

    def test_failed_copy_preserves_source(self):
        source = self.root / 'album'
        source.mkdir()
        photo = source / 'photo.jpg'
        photo.write_bytes(b'original')
        with patch.object(move.os, 'rename', side_effect=OSError(errno.EXDEV, 'cross-device')), \
                patch.object(move.shutil, 'copytree', side_effect=PermissionError('copy denied')):
            with self.assertRaises(PermissionError):
                move.move_file(str(source), '/archive', 'album')
        self.assertEqual(photo.read_bytes(), b'original')

    def test_permission_failure_keeps_source_and_propagates(self):
        source = self.root / 'source.txt'
        source.write_text('new', encoding='utf-8')
        target = self.root / 'archive' / 'file.txt'
        target.parent.mkdir()
        target.write_text('old', encoding='utf-8')
        with patch.object(move, 'base_path', str(self.root)), patch.object(
            move.os, 'remove', side_effect=PermissionError('access denied')
        ):
            with self.assertRaises(PermissionError):
                move.move_file(str(source), '/archive', 'file.txt')
        self.assertEqual(source.read_text(encoding='utf-8'), 'new')
        self.assertEqual(target.read_text(encoding='utf-8'), 'old')


if __name__ == '__main__':
    unittest.main()
