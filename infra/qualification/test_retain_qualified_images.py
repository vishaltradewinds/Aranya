import gzip
import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

from retain_qualified_images import verify_archive

TAG="aranya-api-wolfi-diagnostic:latest"
USER="10001:10001"

class ArchiveContract(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"image.tar.gz"

    def make(self, *, corrupt=False, compressed=False, user=USER, arch="amd64",
             tag=TAG, missing=False, traversal=False, duplicate=False):
        layer=b"synthetic uncompressed layer bytes"
        config=json.dumps(dict(os="linux",architecture=arch,config={"User":user},
                     rootfs={"diff_ids":["sha256:"+hashlib.sha256(layer).hexdigest()]})).encode()
        image="sha256:"+hashlib.sha256(config).hexdigest()
        manifest=json.dumps([dict(Config="config.json",RepoTags=[tag],Layers=["layer.tar"])]).encode()
        payload=layer+b"tamper" if corrupt else layer
        if compressed:
            payload=gzip.compress(payload)
        files=[("manifest.json",manifest),("config.json",config)]
        if not missing:
            files.append(("layer.tar",payload))
        if traversal:
            files.append(("../escape",b"x"))
        if duplicate:
            files.append(("config.json",config))
        with tarfile.open(self.path,"w:gz") as archive:
            for name,data in files:
                member=tarfile.TarInfo(name)
                member.size=len(data)
                archive.addfile(member,io.BytesIO(data))
        return image

    def test_raw_layer(self):
        self.assertTrue(verify_archive(self.path,self.make(),TAG,USER)["layer_diff_ids_verified"])
    def test_gzip_layer(self):
        self.assertTrue(verify_archive(self.path,self.make(compressed=True),TAG,USER)["layer_diff_ids_verified"])
    def test_wrong_config(self):
        self.make()
        with self.assertRaises(ValueError):
            verify_archive(self.path,"sha256:"+"f"*64,TAG,USER)
    def test_corrupt_layer(self):
        with self.assertRaises(ValueError):
            verify_archive(self.path,self.make(corrupt=True),TAG,USER)
    def test_corrupt_compressed_layer(self):
        with self.assertRaises(ValueError):
            verify_archive(self.path,self.make(corrupt=True,compressed=True),TAG,USER)
    def test_missing_layer(self):
        with self.assertRaises(ValueError):
            verify_archive(self.path,self.make(missing=True),TAG,USER)
    def test_unexpected_tag(self):
        with self.assertRaises(ValueError):
            verify_archive(self.path,self.make(tag="unqualified:latest"),TAG,USER)
    def test_root_user(self):
        with self.assertRaises(ValueError):
            verify_archive(self.path,self.make(user="0"),TAG,USER)
    def test_wrong_platform(self):
        with self.assertRaises(ValueError):
            verify_archive(self.path,self.make(arch="arm64"),TAG,USER)
    def test_traversal(self):
        with self.assertRaises(ValueError):
            verify_archive(self.path,self.make(traversal=True),TAG,USER)
    def test_duplicate_entry(self):
        with self.assertRaises(ValueError):
            verify_archive(self.path,self.make(duplicate=True),TAG,USER)
