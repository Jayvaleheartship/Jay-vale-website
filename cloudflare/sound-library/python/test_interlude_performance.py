#!/usr/bin/env python3
"""Real Interlude signal tests, not a simulated detector model."""
import unittest,json,hashlib,zipfile
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import welch
BASE=Path('/mnt/data/interlude_naturalness_20261129')
SRC=Path('/mnt/data/interlude_working/original')
ZIP=Path('/mnt/data/interlude_sources/Interlude x Detuned Fragments (Mashup) Stems.zip')
N=9268992
FS=48000

def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()

def side_ratio(x):
 mid=.5*(x[:,0]+x[:,1]);side=.5*(x[:,0]-x[:,1])
 return 20*np.log10((np.sqrt(np.mean(side**2))+1e-12)/(np.sqrt(np.mean(mid**2))+1e-12))

def compare(file_a,file_b):
 with sf.SoundFile(file_a) as a,sf.SoundFile(file_b) as b:
  assert len(a)==len(b) and a.samplerate==b.samplerate
  sum_a=sum_b=sum_cross=sum_err=sum_rmsa=sum_rmsb=0.
  max_a=max_b=0.
  count=0
  for i in range(0,len(a),FS*5):
   x=a.read(FS*5,always_2d=True,dtype='float64')
   y=b.read(FS*5,always_2d=True,dtype='float64')
   sum_a+=x.sum();sum_b+=y.sum();sum_cross+=(x*y).sum()
   sum_err+=np.sum((x-y)**2)
   sum_rmsa+=np.sum(x*x);sum_rmsb+=np.sum(y*y)
   count+=x.size
   max_a=max(max_a,float(np.max(np.abs(x))));max_b=max(max_b,float(np.max(np.abs(y))))
  ma=sum_a/count;mb=sum_b/count
  cov=sum_cross/count-ma*mb
  var_a=sum_rmsa/count-ma*ma;var_b=sum_rmsb/count-mb*mb
  return {'waveform_correlation':cov/np.sqrt(var_a*var_b),
    'residual_db_vs_original':20*np.log10(np.sqrt(sum_err/sum_rmsa)+1e-12),
    'rms_delta_db':20*np.log10(np.sqrt(sum_rmsb/sum_rmsa)),
    'peak_original':max_a,'peak_trial':max_b}

class TestInterludeRealAudio(unittest.TestCase):
 def test_unmodified_originals(self):
  self.assertEqual(sha(ZIP),'63973b514ad7b622d3daa25429442d35ec3416b2e70468aa9204781a271dc96a')
  self.assertEqual(sha(SRC/'0 Lead Vocals.mp3'),'ef4dba5f7ac2fefbd5f2ff91d94e96df9ceb6d8f709e9848d608dbd9621db63e')
  self.assertEqual(sha(SRC/'1 Backing Vocals.mp3'),'0556313a5e293ef8674f5cfeaa6850c0dc28cec106a8965b7714c86344b50e3c')
 def test_all_four_full_files_are_193s_48k_stereo_lossless(self):
  for file in ['lead_expression_full.wav','backing_expression_full.wav',
               'interlude_AI_reference_mix.wav','interlude_AI_vocal_performance_study_mix.wav']:
   with self.subTest(file=file):
    i=sf.info(BASE/file)
    self.assertEqual(i.frames,N);self.assertEqual(i.samplerate,FS)
    self.assertEqual(i.channels,2);self.assertEqual(i.subtype,'PCM_24')
 def test_full_mix_is_level_matched_and_distinct(self):
  d=compare(BASE/'interlude_AI_reference_mix.wav',BASE/'interlude_AI_vocal_performance_study_mix.wav')
  self.assertGreater(d['waveform_correlation'],.995)
  self.assertLess(d['waveform_correlation'],.99999999)
  self.assertLess(abs(d['rms_delta_db']),0.05)
  self.assertLess(d['peak_original'],0.999)
  self.assertLess(d['peak_trial'],0.999)
  (BASE/'QC_FULL_COMPARISON.json').write_text(json.dumps(d,indent=2)+'\n')
 def test_vocal_stereo_and_pitch_sign_timing_preserved(self):
  for name in ['lead','backing']:
   with self.subTest(name=name):
    a,_=sf.read(BASE/f'{name}_expression_original_excerpt.wav',always_2d=True)
    b,_=sf.read(BASE/f'{name}_expression_preview_excerpt.wav',always_2d=True)
    self.assertEqual(a.shape,(FS*25,2));self.assertEqual(b.shape,a.shape)
    self.assertLess(abs(side_ratio(a)-side_ratio(b)),.11)
    self.assertGreater(np.corrcoef(a.ravel(),b.ravel())[0,1],.995)
    # Shared gain envelope cannot move a phoneme or pitch; signs stay in sync.
    mask=(np.abs(a)>.0008)&(np.abs(b)>.0008)
    sign_agreement=float(np.mean(np.sign(a[mask])==np.sign(b[mask])))
    self.assertGreater(sign_agreement,.9999)
    old_report=json.loads((BASE/f'{name}_expression_report.json').read_text())
    self.assertEqual(old_report['model_or_detector'],'NOT RUN')
    self.assertFalse(old_report['release_approved'])
    self.assertEqual(old_report['output_provenance'],
      'Audio processing of the same AI-generated vocal (not human-recorded)')
 def test_blind_test_has_three_audio_options_per_section(self):
  for name in ['lead_focused','backing_focused']:
   for letter in 'ABX':
    file=BASE/'blind_test'/f'{name}_{letter}.mp3'
    self.assertTrue(file.exists())
    self.assertGreater(file.stat().st_size,500_000)
  key=json.loads((BASE/'blind_test'/'ANSWER_KEY.json').read_text())
  self.assertEqual(set(key),{'lead_focused','backing_focused'})
  self.assertTrue(all(k['X_is'] in 'AB' for k in key.values()))

if __name__=='__main__':
 unittest.main(verbosity=2)