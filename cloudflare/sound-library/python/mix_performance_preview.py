#!/usr/bin/env python3
"""Non-release reference mix using user-owned Interlude AI instrumental & vocal stems.
Original references and a subtle phrase-contrast vocal processing are compared
with identical static gain. Does not claim human rerecording, reconstruction, or
AI detector classification. No NF recordings used.
"""
import json,subprocess, hashlib
from pathlib import Path
import numpy as np
import soundfile as sf
FS=48000; CHUNK=FS*5

def sha(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()

def ffmpeg_decode(source,dest):
 cmd=['ffmpeg','-hide_banner','-nostdin','-loglevel','error','-y',
      '-i',str(source),'-ac','2','-ar',str(FS),'-f','f32le',str(dest)]
 p=subprocess.run(cmd,capture_output=True)
 if p.returncode:raise RuntimeError(p.stderr.decode()[-500:])
 return np.memmap(dest,dtype='<f4',mode='r',shape=(dest.stat().st_size//8,2))

def run(inst,lead,back,lead_trial,back_trial,out):
 out=Path(out);out.mkdir(parents=True,exist_ok=True)
 paths=[Path(inst),Path(lead),Path(back),Path(lead_trial),Path(back_trial)]
 with sf.SoundFile(paths[0]) as f:
  if f.samplerate!=FS or f.channels!=2:raise ValueError('Instrumental not 48k stereo')
  n=len(f)
 raw_paths=[out/'_tmp_lead.f32le',out/'_tmp_back.f32le']
 a=ffmpeg_decode(lead,raw_paths[0]);b=ffmpeg_decode(back,raw_paths[1]);
 try:
  if n!=len(a) or n!=len(b):raise ValueError('Original audio timestamps misaligned')
  with sf.SoundFile(lead_trial) as lv,sf.SoundFile(back_trial) as bv:
   if len(lv)!=n or len(bv)!=n:raise ValueError('Experiment full vocals are misaligned')
   if any(f.samplerate!=FS or f.channels!=2 for f in [lv,bv]):raise ValueError('Experiment format mismatch')
  peak=0.0;sum_sq=0.0;sum_sq_trial=0.0;total=0
  with sf.SoundFile(inst) as instrumental,sf.SoundFile(lead_trial) as lv,sf.SoundFile(back_trial) as bv:
   for at in range(0,n,CHUNK):
    size=min(CHUNK,n-at)
    i=instrumental.read(size,always_2d=True,dtype='float64')
    raw=i+np.asarray(a[at:at+size],dtype=np.float64)+np.asarray(b[at:at+size],dtype=np.float64)
    trial=i+lv.read(size,always_2d=True,dtype='float64')+bv.read(size,always_2d=True,dtype='float64')
    peak=max(peak,float(np.max(np.abs(raw))),float(np.max(np.abs(trial))))
    sum_sq+=float(np.sum(raw*raw));sum_sq_trial+=float(np.sum(trial*trial));total+=raw.size
  common_gain=min(1.,0.985/max(peak,1e-6))
  outputs={'original':out/'interlude_AI_reference_mix.wav',
           'performance':out/'interlude_AI_vocal_performance_study_mix.wav'}
  with sf.SoundFile(inst) as instrumental,sf.SoundFile(lead_trial) as lv,sf.SoundFile(back_trial) as bv,\
    sf.SoundFile(str(outputs['original']),'w',FS,2,subtype='PCM_24') as original,\
    sf.SoundFile(str(outputs['performance']),'w',FS,2,subtype='PCM_24') as performance:
   for at in range(0,n,CHUNK):
    size=min(CHUNK,n-at)
    ins=instrumental.read(size,always_2d=True,dtype='float64')
    original.write((ins+np.asarray(a[at:at+size],dtype=np.float64)+
                    np.asarray(b[at:at+size],dtype=np.float64))*common_gain)
    performance.write((ins+lv.read(size,always_2d=True,dtype='float64')+
                       bv.read(size,always_2d=True,dtype='float64'))*common_gain)
  qc={'project':'Interlude x Detuned Fragments','date':'2026-11-29',
      'purpose':'User-owned AI-reference whole-song audition; NOT independently reconstructed',
      'all_source_vocals_AI_reference':True,'output_vocals_origin':'AI reference processed by slow dynamic envelope',
      'source_instrumentals':'USER-SUPPLIED SOURCE-RETAINED (AI REFERENCE); NOT licensed reconstructed instrumental',
      'NF_performance_influence':'General dynamics and phrasing concepts, no NF source/voice used',
      'detector':'NOT_RUN','human_performance_verified':False,'final_master':False,
      'sample_rate_hz':FS,'channels':2,'frames':n,'duration_sec':n/FS,
      'peak_pre_gain':peak,'common_linear_gain':common_gain,
      'nominal_rms_delta_db':20*np.log10((np.sqrt(sum_sq_trial/total)+1e-12)/(np.sqrt(sum_sq/total)+1e-12)),
      'files':{k:{'name':v.name,'sha256':sha(v)} for k,v in outputs.items()}}
  (out/'MIX_A_B_QC.json').write_text(json.dumps(qc,indent=2)+'\n')
  return qc
 finally:
  del a,b
  for p in raw_paths:p.unlink(missing_ok=True)

if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser()
 for name in ['inst','lead','back','lead_trial','back_trial','out']:
  p.add_argument('--'+name.replace('_','-'),required=True)
 x=p.parse_args()
 print(json.dumps(run(x.inst,x.lead,x.back,x.lead_trial,x.back_trial,x.out),indent=2))