#!/usr/bin/env python3
"""Interlude-specific *performance contrast* sound-quality experiment.

A licensed/consented input only. An original Suno stem is still AI-generated
throughout this study. This script does not imitate NF's voice, access his
recordings, or calibrate against an AI-authorship classifier. The high-level
performance inspiration is controlled dynamic contrast and phrase space.

DSP: frequency-neutral, synchronized gain envelope on both stereo channels;
no jitter injection, hidden watermarks, voice impersonation or provenance
changes. It cannot turn generated audio into a human-recorded performance.
"""
import argparse, hashlib, json, math, subprocess
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.ndimage import gaussian_filter1d

FS=48000
HOP=4800 # 100 ms
ATTACK_MAX_DB=1.0
REST_MAX_DB=-0.85
CHUNK=FS*5

def file_sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as file:
        for x in iter(lambda:file.read(1<<20),b''):h.update(x)
    return h.hexdigest()

def decode_pcm_to_raw(source,path):
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-y','-i',str(source),
       '-map','0:a:0','-vn','-ac','2','-ar',str(FS),'-f','f32le',str(path)]
    p=subprocess.run(cmd,capture_output=True)
    if p.returncode:raise RuntimeError('ffmpeg failed: '+p.stderr.decode(errors='replace')[-600:])
    count=path.stat().st_size//8
    if count<FS*5 or path.stat().st_size%8:raise ValueError('Corrupt decoded source')
    return np.memmap(path,dtype='<f4',mode='r',shape=(count,2))

def amplitude_envelope(x):
    n=len(x)
    levels=[]
    for i in range(0,n,HOP):
        y=np.asarray(x[i:i+HOP],dtype=np.float64)
        rms=float(np.sqrt(np.mean(y*y)))
        levels.append(20*np.log10(max(rms,1e-8)))
    return np.asarray(levels)

def build_gain(levels):
    smooth=gaussian_filter1d(levels,sigma=4.0,mode='nearest') # 0.4-sec frame std
    active=smooth>-46
    if np.count_nonzero(active)<30:raise ValueError('No reliable active vocal phrases')
    lo,med,hi=np.percentile(smooth[active],[15,50,85])
    span=max(hi-lo,5.0)
    # Emphasize existing louder phrases and slightly relax softer ones.
    # There is *no* stochastic perturbation and no forced breath pattern.
    standardized=(smooth-med)/(0.40*span)
    shape=np.tanh(standardized)
    gain_db=np.where(shape>=0,ATTACK_MAX_DB*shape,-REST_MAX_DB*shape)
    activity=np.clip((smooth+54)/16,0,1)
    gain_db *= gaussian_filter1d(activity,sigma=1.5)
    # Gain envelope is continuous and shared by both channels.
    gain_db=gaussian_filter1d(gain_db,sigma=1.25)
    return gain_db,{'active_100ms_frames':int(np.count_nonzero(active)),
      'active_level_percentiles_dbfs':[round(float(x),4) for x in [lo,med,hi]],
      'gain_min_db':round(float(np.min(gain_db)),4),
      'gain_max_db':round(float(np.max(gain_db)),4)}

def iter_adjusted(src,gains):
    centers=(np.arange(len(gains))+.5)*HOP
    for start in range(0,len(src),CHUNK):
        end=min(len(src),start+CHUNK)
        factors=10**(np.interp(np.arange(start,end),centers,gains,left=gains[0],right=gains[-1])/20)
        raw=np.asarray(src[start:end],dtype=np.float64)
        yield start, raw, raw*factors[:,None]

def stats(x):
    return {'rms':float(np.sqrt(np.mean(np.square(x.astype('float64'))))),
      'peak':float(np.max(np.abs(x))),
      'channels':int(x.shape[1]),'sample_count':int(x.shape[0])}

def side_to_mid_db(x):
    z=x.astype(np.float64)
    m=(z[:,0]+z[:,1])/2;s=(z[:,0]-z[:,1])/2
    return float(20*np.log10((np.sqrt(np.mean(s*s))+1e-12)/(np.sqrt(np.mean(m*m))+1e-12)))

def compare(a,b):
    if a.shape!=b.shape:raise ValueError('Shape changed')
    return {'correlation':float(np.corrcoef(a.ravel(),b.ravel())[0,1]),
     'rms_delta_db':float(20*np.log10((stats(b)['rms']+1e-12)/(stats(a)['rms']+1e-12))),
     'side_to_mid_delta_db':side_to_mid_db(b)-side_to_mid_db(a),
     'normalized_error_db':float(20*np.log10((np.sqrt(np.mean((a-b)**2))+1e-12)/(stats(a)['rms']+1e-12))),
     'peak_source':stats(a)['peak'],'peak_preview':stats(b)['peak']}

def quiet_pockets(levels,activity=-44,min_sec=.2,max_sec=1.9):
    quiet=levels<activity;start=None;spots=[]
    for i,flag in enumerate(np.r_[quiet,False]):
        if flag and start is None:start=i
        if not flag and start is not None:
            dur=(i-start)*HOP/FS
            if min_sec<=dur<=max_sec:spots.append({'start_sec':round(start*.1,2),'end_sec':round(i*.1,2),
              'comment':'Quiet region candidate; NOT verified as a natural breath or pause'})
            start=None
    return spots

def run(source,out,name,excerpt_start,excerpt_seconds=25.0,write_full=True):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    raw_path=out/(name+'_decoded_tmp.f32le')
    x=decode_pcm_to_raw(source,raw_path)
    try:
        levels=amplitude_envelope(x)
        gains,settings=build_gain(levels)
        input_energy=0;out_energy=0;output_peak=0;count=0
        # Preflight: compute true render peak/gain and level preservation.
        for _,original,adjusted in iter_adjusted(x,gains):
            input_energy+=np.sum(original*original)
            out_energy+=np.sum(adjusted*adjusted)
            output_peak=max(output_peak,float(np.max(np.abs(adjusted))))
            count+=original.size
        normalize=np.sqrt(input_energy/out_energy) if out_energy>0 else 1.0
        limiter=min(1.0,0.995/(output_peak*normalize+1e-12))
        factor=normalize*limiter
        begin=int(excerpt_start*FS)
        end=min(len(x),begin+int(excerpt_seconds*FS))
        if end<=begin:raise ValueError('Requested excerpt out of file')
        orig_excerpt=np.asarray(x[begin:end]).copy()
        expr_excerpt=np.empty_like(orig_excerpt,dtype=np.float32)
        full_path=out/(name+'_expression_full.wav') if write_full else None
        with sf.SoundFile(str(full_path),mode='w',samplerate=FS,channels=2,format='WAV',subtype='PCM_24') if full_path else _nullwriter() as output:
            for offset,original,adjusted in iter_adjusted(x,gains):
                processed=(adjusted*factor).astype(np.float32)
                if full_path:output.write(processed)
                lo=max(begin,offset);hi=min(end,offset+len(original))
                if hi>lo:expr_excerpt[lo-begin:hi-begin]=processed[lo-offset:hi-offset]
        orig_path=out/(name+'_expression_original_excerpt.wav')
        preview_path=out/(name+'_expression_preview_excerpt.wav')
        sf.write(orig_path,orig_excerpt,FS,subtype='PCM_24')
        sf.write(preview_path,expr_excerpt,FS,subtype='PCM_24')
        comparison=compare(orig_excerpt,expr_excerpt)
        metadata={'project':'Interlude x Detuned Fragments',
          'method':'Non-impersonating broad performance contrast; level envelope only',
          'reference_artist':'NF (public high-level delivery characteristics; NO NF audio used)',
          'source_file':Path(source).name,'source_sha256':file_sha(source),
          'generated_at_utc':datetime.now(timezone.utc).isoformat(),
          'original_source_provenance':'Suno AI reference vocal',
          'output_provenance':'Audio processing of the same AI-generated vocal (not human-recorded)',
          'model_or_detector':'NOT RUN','release_approved':False,
          'audio_format':{'sample_rate':FS,'channels':2,'subtype':'PCM_24'},
          'target_excerpts':{'start_sec':excerpt_start,'duration_sec':(end-begin)/FS},
          'gain_processing':settings,'rms_global_normalization':factor,
          'candidate_break_windows':quiet_pockets(levels)[:70],
          'comparison':comparison,
          'output_files':{'original_preview':orig_path.name,'expression_preview':preview_path.name,
                          'full_preview':full_path.name if full_path else None},
          'limitations':['A compression/automation adjustment does not create a human performance',
           'No licensed NF recordings were analyzed or copied',
           'No human singer recordings were generated, blended or impersonated',
           'No blind listener study performed',
           'No ACRCloud testing and no evidence of lower AI detection']}
        (out/(name+'_expression_report.json')).write_text(json.dumps(metadata,indent=2)+'\n')
        return metadata
    finally:
        del x
        raw_path.unlink(missing_ok=True)

class _nullwriter:
    def __enter__(self):return self
    def __exit__(self,*args):pass

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--source',required=True)
    ap.add_argument('--out',required=True)
    ap.add_argument('--label',required=True)
    ap.add_argument('--excerpt-start',type=float,required=True)
    ap.add_argument('--excerpt-duration',type=float,default=25)
    ap.add_argument('--no-full',action='store_true')
    v=ap.parse_args()
    print(json.dumps(run(v.source,v.out,v.label,v.excerpt_start,v.excerpt_duration,not v.no_full)['comparison'],indent=2))