import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import stub_server


class TestStaticAssets(unittest.TestCase):
    def test_resolve_asset_path_maps_supported_prefixes(self):
        with tempfile.TemporaryDirectory() as tmp:
            sub = os.path.join(tmp, 'gui', 'atlases')
            os.makedirs(sub, exist_ok=True)
            target = os.path.join(sub, 'mainui_test.bundle')
            with open(target, 'wb') as f:
                f.write(b'bundle-bytes')

            orig_roots = stub_server.ASSET_ROOTS
            try:
                stub_server.ASSET_ROOTS = [tmp]
                self.assertEqual(
                    stub_server.resolve_asset_path('/assets/gui/atlases/mainui_test.bundle'),
                    os.path.realpath(target),
                )
                self.assertEqual(
                    stub_server.resolve_asset_path('/MT2_S/data/StreamingAssets/gui/atlases/mainui_test.bundle'),
                    os.path.realpath(target),
                )
                self.assertEqual(
                    stub_server.resolve_asset_path('/MT2_S/StableRes/gui/atlases/mainui_test.bundle'),
                    os.path.realpath(target),
                )
                # 防止目录穿越
                self.assertIsNone(stub_server.resolve_asset_path('/assets/../../Windows/win.ini'))
                self.assertIsNone(stub_server.resolve_asset_path('/assets/nonexistent.bundle'))
            finally:
                stub_server.ASSET_ROOTS = orig_roots


if __name__ == '__main__':
    unittest.main()
