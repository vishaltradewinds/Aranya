import unittest
from app.commercial_epoch_runtime_bridge import validate,KEYS

class EpochRuntimeBridgeTests(unittest.TestCase):
    def profile(self):
        return dict(zip(KEYS,("a"*64,"review","synthetic-object","b"*64)))
    def test_prepare(self):
        self.assertEqual(validate({"host":"127.0.0.1","profile":{}}),("prepare",{}))
    def test_valid_profile(self):
        self.assertEqual(validate({"host":"0.0.0.0","profile":self.profile()})[0],"review")
    def test_extra_environment_denied(self):
        for key in ("DATABASE_URL","PATH","PYTHONPATH"):
            with self.assertRaises(RuntimeError):
                validate({"host":"0.0.0.0","profile":{**self.profile(),key:"x"}})
    def test_arbitrary_command_denied(self):
        with self.assertRaises(RuntimeError):
            validate({"host":"127.0.0.1","profile":{},"command":"sh"})
    def test_invalid_binding_denied(self):
        for key,value in ((KEYS[0],"x"),(KEYS[1],"delete"),(KEYS[2],"../x"),(KEYS[3],"x")):
            with self.assertRaises(RuntimeError):
                validate({"host":"0.0.0.0","profile":{**self.profile(),key:value}})
