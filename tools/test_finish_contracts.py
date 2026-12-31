"""Small fail-closed contracts, without TTS, a repository token or network."""
import unittest
from finish_render import corrected, kind, KINDS, WORD_ID, OLD_WORD, NEW_WORD, smooth
class Contracts(unittest.TestCase):
    def setUp(self):
        self.a=[dict(caption="“问？",speech="问？",start_sample=0,end_sample=3000,next_sample=4800),
                dict(caption="”答。",speech="答。",start_sample=4800,end_sample=9800,next_sample=12000)]
        self.q=dict(index=2,previous="“问？",current="”答。",closer="”")
    def test_same_text_and_samples(self):
        result=corrected(self.a,[self.q])
        self.assertEqual([x["caption"] for x in result],["“问？”","答。"])
        self.assertEqual(self.a[1]["caption"],"”答。")
        for left,right in zip(self.a,result):
            self.assertEqual({k:v for k,v in left.items() if k!="caption"},{k:v for k,v in right.items() if k!="caption"})
    def test_stale_or_unmarked_or_duplicate_quotes_rejected(self):
        for request in ([],[{**self.q,"previous":"别的问题？"}],[self.q,self.q]):
            with self.subTest(request=request),self.assertRaises(ValueError):corrected(self.a,request)
    def test_single_utterance_positive_wording(self):
        lines=[{"scene":2,"beat":0,"caption":OLD_WORD,"speech":OLD_WORD} for _ in range(12)]
        out=smooth(lines,WORD_ID);self.assertEqual(out[:11],lines[:11]);self.assertEqual(out[11]["caption"],NEW_WORD)
        self.assertEqual(smooth(lines,"ch04-04-mysql-postgresql"),lines)
        lines[-1]["speech"]="改过的原音。"
        with self.assertRaises(ValueError):smooth(lines,WORD_ID)
    def test_explanation_names_only_the_active_recipient(self):
        old="这个团购系统没拆服务，照样可以在下单之后发事件，让通知和积分分别接。"
        a=[dict(scene=2,beat=0,caption=old,speech=old) for _ in range(12)]
        b=smooth(a,"ch02-11-decision-tree");self.assertEqual(a[:11],b[:11])
        self.assertEqual(b[11]["caption"],b[11]["speech"]);self.assertIn("让通知稍后再办",b[11]["caption"]);self.assertNotIn("积分",b[11]["caption"])
    def test_combined_changes_synthesize_once(self):
        self.assertEqual(kind("x",{"x":1},{"x":1}),KINDS[0]);self.assertEqual(kind("x",{},{"x":1}),KINDS[1]);self.assertEqual(kind("x",{},{}),KINDS[2])
if __name__=="__main__":unittest.main()
