import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from scripts.postgres_backup import backup,restore
class BackupTests(unittest.TestCase):
    @patch("scripts.postgres_backup.subprocess.run")
    def test_backup(self,run):
        with tempfile.TemporaryDirectory() as tmp:
            def create(args,check): Path(args[args.index("--file")+1]).write_bytes(b"dump")
            run.side_effect=create; out=backup("postgresql://localhost/db",str(Path(tmp)/"db.dump"))
            self.assertEqual(out.stat().st_size,4); self.assertEqual(run.call_args.args[0][0],"pg_dump")
    @patch("scripts.postgres_backup.subprocess.run")
    def test_restore(self,run):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"x.dump"; p.write_bytes(b"x"); restore("postgresql://localhost/db",p)
            self.assertIn("--exit-on-error",run.call_args.args[0])
    def test_missing_url(self):
        with self.assertRaises(ValueError): backup("","x.dump")
if __name__=="__main__": unittest.main()
