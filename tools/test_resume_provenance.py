"""Fail closed on mixed sources and overlapping/absent batch selections."""
import json,tempfile,unittest
from pathlib import Path
import batch_render as b
import resume_identity as r
class Test(unittest.TestCase):
    def doc(self):
        return dict(schema=1,prior_source=r.PRIOR_SOURCE,prior_run=r.PRIOR_RUN,visual_release=r.VISUAL,
            reuse_batches=["01","02","03","04","05","06"],regenerate_batches=["00"])
    def test_identity_follows_the_original_shard_not_the_assembly(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);q=root/r.FILE;q.parent.mkdir();q.write_text(json.dumps(self.doc()))
            self.assertEqual(r.identity(root,b.IDS[5],"a"*40,999),("a"*40,999))
            self.assertEqual(r.identity(root,b.IDS[6],"a"*40,999),(r.PRIOR_SOURCE,r.PRIOR_RUN))
    def test_duplicate_missing_and_wrong_producer_rejected(self):
        for change in ({"reuse_batches":["00","01","02","03","04","05","06"]},{"regenerate_batches":["00","00"]},
                       {"prior_source":"0"*40},{"prior_run":12},{"visual_release":"9"*40},{"regenerate_batches":[]}):
            with self.subTest(change=change),tempfile.TemporaryDirectory() as d:
                root=Path(d);q=root/r.FILE;q.parent.mkdir();q.write_text(json.dumps({**self.doc(),**change}))
                with self.assertRaises(ValueError):r.selection(root)
    def test_no_resume_does_not_create_previous_attribution(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(r.identity(Path(d),b.IDS[19],"c"*40,1234567),("c"*40,1234567))
if __name__=="__main__":unittest.main()
