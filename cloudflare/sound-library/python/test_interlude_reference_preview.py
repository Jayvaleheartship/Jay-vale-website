"""Interlude-only real-audio acceptance checks for conservative vocal tone preview.
Requires actual source Interlude stems and user-provided voice controls.
"""
import json, hashlib, unittest
from pathlib import Path
import numpy as np
import soundfile as sf

BASE=Path('/mnt/data/interlude_working/output')

class TestInterludeTonePreview(unittest.TestCase):
    def test_only_real_interlude_lead_and_backing(self):
        for name in ('lead','backing'):
            with self.subTest(name=name):
                report=json.loads((BASE/(name+'_reference_comparison.json')).read_text())
                self.assertIn(name.title(),report['target']['file'])
                self.assertEqual(report['vocal_origin_after_processing'],'AI-assisted vocal remains AI-assisted')
                self.assertEqual(report['ai_detection_score'],'NOT_RUN')
                self.assertLessEqual(max(abs(v) for v in report['capped_band_adjustment_db']),.60000001)
                self.assertEqual(report['reference_provenance'],'UNVERIFIED')
                self.assertFalse(report['pitch_or_timing_edited'])
                self.assertFalse(report['stereo_balance_edited'])
    def test_playable_same_length_48khz24bit_stereo(self):
        for name in ('lead','backing'):
            with self.subTest(name=name):
                source=BASE/(name+'_original_excerpt.wav');preview=BASE/(name+'_gentle_tone_preview.wav')
                before,fs1=sf.read(source,always_2d=True)
                after,fs2=sf.read(preview,always_2d=True)
                self.assertEqual(fs1,fs2);self.assertEqual(fs1,48000)
                self.assertEqual(before.shape,after.shape)
                self.assertEqual(before.shape,(25*48000,2))
                self.assertEqual(sf.info(preview).subtype,'PCM_24')
                self.assertTrue(np.isfinite(after).all())
                self.assertLess(np.max(np.abs(after)),1.0)
                # The processed audio should be measurably different but highly similar.
                self.assertGreater(np.corrcoef(before.ravel(),after.ravel())[0,1],.998)
                self.assertGreater(np.std(after-before),1e-6)
                # Stereo fold-down characteristics cannot be accidentally eliminated.
                for x in (before,after):
                    self.assertGreater(np.std(x[:,0]),1e-4)
                    self.assertGreater(np.std(x[:,1]),1e-4)
                def side_ratio(x):
                    return 20*np.log10((np.sqrt(np.mean(((x[:,0]-x[:,1])/2)**2))+1e-12)/
                                       (np.sqrt(np.mean(((x[:,0]+x[:,1])/2)**2))+1e-12))
                self.assertLess(abs(side_ratio(before)-side_ratio(after)),0.15)
    def test_measured_gain_neutrality(self):
        for name in ('lead','backing'):
            before,_=sf.read(BASE/(name+'_original_excerpt.wav'))
            after,_=sf.read(BASE/(name+'_gentle_tone_preview.wav'))
            delta=20*np.log10((np.sqrt(np.mean(after**2))+1e-12)/
                              (np.sqrt(np.mean(before**2))+1e-12))
            self.assertLess(abs(delta),.02)

if __name__=='__main__':unittest.main(verbosity=2)