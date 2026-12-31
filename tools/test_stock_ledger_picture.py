"""Focused visual-patch preflight; no TTS, audio or image generation outside the native static target."""
import argparse, copy, json, unittest
from pathlib import Path
import numpy as np
import stock_ledger_picture as s
from PIL import ImageColor

class StockPicturePreflight(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tm,cls.old,cls.err=s.check_input(cls.before,cls.lesson,s.EXPECTED_FILES)
        cls.win=s.windows(cls.tm)
    def test_exact_cue_windows(self):
        self.assertEqual([(r['cue'],r['first_frame'],r['last_frame_inclusive']) for r in self.win],[(15,1528,1616),(16,1617,1670),(17,1671,1792)])
        self.assertEqual([s.selected(k,self.win) for k in [1527,1528,1616,1617,1670,1671,1792,1793]],[None,0,0,1,1,2,2,None]);self.assertEqual(sum(r['last_frame_inclusive']-r['first_frame']+1 for r in self.win),265)
    def test_source_and_ledger_target(self):
        self.assertEqual(self.tm['lines'][13]['caption'],s.CAPTIONS[14]);self.assertEqual(self.tm['lines'][13]['focus'],1)
        patches=[s.picture_patch(self.lesson,w) for w in self.win];self.assertTrue(all(np.array_equal(patches[0],p) for p in patches[1:]))
        # The native static plate must show pending row as the only highlighted row.
        l=copy.deepcopy(self.lesson);b=l['scenes'][2]['beats'][1];b['focus']=2
        im,_=s.draw.make_plate(l,2,1,s.CAPTIONS[15]);ac,pale=s.draw.colorpair(l);p=s.draw.coords('ledger',3)
        self.assertEqual(im.getpixel((1100,p[0][1])),ImageColor.getrgb(s.draw.PANEL));self.assertEqual(im.getpixel((1100,p[1][1])),ImageColor.getrgb(s.draw.PANEL));self.assertEqual(im.getpixel((1100,p[2][1])),ImageColor.getrgb(pale))
    def test_native_crop_only(self):
        w,h=s.W,s.H;x0,y0,x1,y1=s.RECT;cw,ch=x1-x0,y1-y0
        src=np.arange(w*h*3//2,dtype=np.uint8);pat=np.full(cw*ch*3//2,127,dtype=np.uint8);after=np.frombuffer(s.paste_picture(src.tobytes(),pat),dtype=np.uint8)
        for offset,pw,ph,scale in [(0,w,h,1),(w*h,w//2,h//2,2),(w*h+w*h//4,w//2,h//2,2)]:
            mask=np.zeros((ph,pw),dtype=bool);mask[y0//scale:y1//scale,x0//scale:x1//scale]=True
            a=after[offset:offset+pw*ph].reshape(ph,pw);b=src[offset:offset+pw*ph].reshape(ph,pw);self.assertTrue(np.all(a[mask]==127));self.assertTrue(np.array_equal(a[~mask],b[~mask]))
    def test_bad_input_and_preimage_rejected(self):
        bad=copy.deepcopy(self.lesson);bad['scenes'][2]['items'][2]['label']='别的订单'
        with self.assertRaises(ValueError):s.check_input(self.before,bad,s.EXPECTED_FILES)
        wrong=copy.deepcopy(s.EXPECTED_FILES);wrong[s.LID+'.mp4']['sha256']='0'*64
        with self.assertRaises(ValueError):s.check_input(self.before,self.lesson,wrong)
    def test_visual_override_does_not_change_historical_clock(self):
        old=json.dumps(self.tm,ensure_ascii=False,sort_keys=True)
        for w in self.win:s.picture_patch(self.lesson,w)
        self.assertEqual(json.dumps(self.tm,ensure_ascii=False,sort_keys=True),old)
        self.assertEqual(self.tm['lines'][14]['focus'],1);self.assertEqual(self.tm['lines'][15]['transfer'],[0,2]);self.assertEqual(s.OVERRIDES[0]['focus'],2);self.assertIsNone(s.OVERRIDES[1]['transfer'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--before',required=True,type=Path);p.add_argument('--lessons',required=True,type=Path);a=p.parse_args()
    StockPicturePreflight.before=a.before;StockPicturePreflight.lesson=next(l for l in json.loads(a.lessons.read_text()) if l['id']==s.LID)
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(StockPicturePreflight);result=unittest.TextTestRunner(verbosity=2).run(suite);raise SystemExit(0 if result.wasSuccessful() else 1)
