#!/usr/bin/env python3
"""ACOUSTIC REFERENCE COMPARISON + CONSERVATIVE VOCAL TONE PREVIEW.

Measured reference clips may be licensed natural singing, or user supplied
recordings with *unverified* provenance. This is an EQ/recording-character
experiment only. It does not create a human performance, impersonate the
reference voice, calibrate an AI detector or prove AI origin.

The spectrum of a human voice is NOT a stable human-vs-AI marker. Matching dry
speech to compressed/processed music can be misleading. Hence only a small
broad-band maximum change is allowed and stereo/dynamics/pitch stay untouched.
"""
import argparse, hashlib, json, subprocess, math
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import firwin2, oaconvolve, welch, resample_poly

FS=48000
BAND_EDGES=[90,180,350,700,1400,2800,5600,9000]
FIR_TAPS=513
SAFE_CHANGE_DB=0.6


def sha256(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()


def decode(path):
    cmd=['ffmpeg','-v','error','-nostdin','-i',str(path),'-ac','2','-ar',str(FS),'-f','f32le','pipe:1']
    result=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('Cannot decode '+str(path)+': '+result.stderr.decode(errors='replace')[:200])
    data=np.frombuffer(result.stdout,dtype='<f4')
    if data.size<FS*2 or data.size%2:raise ValueError('Reference audio is too short or invalid')
    arr=data.reshape(-1,2).copy()
    if not np.all(np.isfinite(arr)):raise ValueError('Invalid non-finite samples')
    return arr


def mono(x): return (x[:,0].astype(np.float64)+x[:,1].astype(np.float64))*0.5


def spectral_profile(x):
    """Welch on selected active frames, return normalized log-band energy.

    These are *mix-timbre measurements*, not human vocal identity or AI clues.
    """
    y=mono(x)
    sec=FS//2
    chunks=[]
    for i in range(0,len(y)-sec+1,sec):
        part=y[i:i+sec]
        energy=np.sqrt(np.mean(part*part))
        if energy>0.005: chunks.append((float(energy),i))
    if not chunks:raise ValueError('No sufficiently active voice segments')
    # Use a bounded number of highest-energy windows for repeatability.
    chosen=sorted(chunks,key=lambda t:t[0],reverse=True)[:min(100,len(chunks))]
    chosen.sort(key=lambda t:t[1])
    all_data=np.concatenate([y[i:i+sec] for _,i in chosen])
    freq,power=welch(all_data,FS,nperseg=4096,noverlap=2048,scaling='spectrum')
    powers=[]
    for a,b in zip(BAND_EDGES[:-1],BAND_EDGES[1:]):
        mask=(freq>=a)&(freq<b)
        powers.append(10*np.log10(float(np.mean(power[mask]))+1e-14))
    vals=np.asarray(powers)
    # Normalize by the band median to ignore recording volume.
    return {'power_db':vals.tolist(),'normalized_db':(vals-np.median(vals)).tolist(),
            'active_windows':len(chosen),'duration_analyzed_sec':len(chosen)*0.5}


def choose_excerpt(x,duration_sec=25):
    n=min(len(x),int(duration_sec*FS))
    if n==len(x):return 0,n
    y=mono(x)
    block=int(0.5*FS)
    level=np.asarray([np.sqrt(np.mean(y[i:i+block]**2)) for i in range(0,len(y)-block+1,block)])
    window=max(1,n//block)
    sums=np.convolve(level, np.ones(window), mode='valid')
    # Choose an active phrase rather than a silent transition.
    at=int(np.argmax(sums))*block
    return at,min(len(x),at+n)


def design_spectral_preview(source_profile,reference_profile,max_change_db=SAFE_CHANGE_DB):
    source=np.asarray(source_profile['normalized_db'])
    ref=np.asarray(reference_profile['normalized_db'])
    if source.shape!=ref.shape or len(source)!=len(BAND_EDGES)-1:raise ValueError('Incompatible profiles')
    raw=ref-source
    # Matching speech/mixed singing is not scientifically valid as origin transfer.
    # Limit the effect strictly and preserve general timbre.
    delta=np.clip(raw,-max_change_db,max_change_db)
    centroids=np.sqrt(np.array(BAND_EDGES[:-1])*np.array(BAND_EDGES[1:]))
    xp=np.r_[0,60,centroids,11000,FS/2]
    fp=np.r_[0,0,delta,0,0]
    grid=np.linspace(0,FS/2,1025)
    desired_db=np.interp(grid,xp,fp)
    gain=np.power(10,desired_db/20)
    # firwin2 produces an FIR with a bounded, smooth real-valued response.
    taps=firwin2(FIR_TAPS,grid/(FS/2),gain,window='hann',fs=2)
    return taps.astype('float64'),raw.tolist(),delta.tolist()


def apply_preview(x,taps):
    delay=(len(taps)-1)//2
    padded=np.pad(x.astype('float64'),((delay,delay),(0,0)),mode='reflect')
    processed=np.empty_like(x,dtype='float64')
    for ch in (0,1):
        filtered=oaconvolve(padded[:,ch],taps,mode='full')
        processed[:,ch]=filtered[len(taps)-1:len(taps)-1+len(x)]
    # Normalize only overall gain, never control a detector score.
    target=np.sqrt(np.mean(x.astype('float64')**2))
    current=np.sqrt(np.mean(processed**2))
    if current>1e-9:processed*=target/current
    peak=np.max(np.abs(processed))
    if peak>0.999:processed*=0.999/peak
    return processed


def compare_audio(a,b):
    a=np.asarray(a,dtype=np.float64)
    b=np.asarray(b,dtype=np.float64)
    if a.shape!=b.shape:raise ValueError('Mismatched length or channel shape')
    error=b-a
    def corr(x,y):
        return float(np.corrcoef(x,y)[0,1]) if np.std(x)>1e-10 and np.std(y)>1e-10 else None
    return {'waveform_correlation':corr(a.ravel(),b.ravel()),
            'relative_error_db':float(20*np.log10((np.sqrt(np.mean(error**2))+1e-12)/
                                    (np.sqrt(np.mean(a**2))+1e-12))),
            'loudness_proxy_delta_db':float(20*np.log10((np.sqrt(np.mean(b**2))+1e-12)/
                                           (np.sqrt(np.mean(a**2))+1e-12))),
            'peak_source':float(np.max(np.abs(a))),'peak_preview':float(np.max(np.abs(b))),
            'duration_sec':len(a)/FS,'channels':2,'sample_rate':FS}


def run(target_path,reference_paths,output_dir,label='lead',preview_seconds=25,
        reference_provenance='UNVERIFIED',max_change_db=SAFE_CHANGE_DB):
    if not reference_paths:raise ValueError('At least one licensed/consented reference is required')
    if max_change_db<=0 or max_change_db>0.6:raise ValueError('Preview cap must be >0 and <=0.6 dB')
    out=Path(output_dir);out.mkdir(parents=True,exist_ok=True)
    target=decode(target_path)
    tprof=spectral_profile(target)
    ref_profs=[]
    for p in reference_paths:
        ref_profs.append(spectral_profile(decode(p)))
    rprof={ 'normalized_db':np.median([r['normalized_db'] for r in ref_profs],axis=0).tolist(),
            'active_windows':sum(r['active_windows'] for r in ref_profs)}
    taps,raw,delta=design_spectral_preview(tprof,rprof,max_change_db)
    start,end=choose_excerpt(target,preview_seconds)
    excerpt=target[start:end].astype('float64')
    edited=apply_preview(excerpt,taps)
    source_file=out/(label+'_original_excerpt.wav')
    preview_file=out/(label+'_gentle_tone_preview.wav')
    sf.write(source_file,excerpt,FS,subtype='PCM_24')
    sf.write(preview_file,edited,FS,subtype='PCM_24')
    report={
        'purpose':'Cautious tonal comparison with reference data; not conversion of AI into human recording',
        'timestamp_utc':datetime.now(timezone.utc).isoformat(),
        'target':{'file':Path(target_path).name,'sha256':sha256(target_path),'recording_provenance':'AI reference stem'},
        'reference_recordings':[{'file':Path(p).name,'sha256':sha256(p)} for p in reference_paths],
        'reference_provenance':reference_provenance,
        'reference_licenses':'Requires user-specified source rights outside this experiment',
        'source_profile':tprof,'reference_profile':rprof,'frequency_bands_hz':BAND_EDGES,
        'raw_band_difference_db':raw,'capped_band_adjustment_db':delta,
        'max_adjustment_db':max_change_db,'pitch_or_timing_edited':False,
        'stereo_balance_edited':False,'ai_detection_score':'NOT_RUN',
        'vocal_origin_after_processing':'AI-assisted vocal remains AI-assisted',
        'excerpt_start_sec':start/FS,'excerpt_end_sec':end/FS,
        'objective_comparison':compare_audio(excerpt,edited),
        'original_excerpt':source_file.name,'preview_excerpt':preview_file.name,
        'listening_review':'NOT_PERFORMED',
        'limitations':[
            'Speaker/singer pitch and articulation are not learned or transferred',
            'Spectral profiles vary strongly with microphone, compression, EQ, room and performance',
            'Speech references are not a matched singing dataset',
            'Human recording provenance is not established by signal statistics',
            'No guarantee that human perception or detector classification improves']}
    result_file=out/(label+'_reference_comparison.json')
    result_file.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    return report

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target',required=True)
    parser.add_argument('--reference',required=True,action='append')
    parser.add_argument('--out',required=True)
    parser.add_argument('--label',default='lead')
    parser.add_argument('--seconds',type=float,default=25)
    parser.add_argument('--reference-provenance',default='UNVERIFIED')
    args=parser.parse_args()
    report=run(args.target,args.reference,args.out,args.label,args.seconds,args.reference_provenance)
    print(json.dumps({'target':report['target']['file'],
        'excerpt_start_sec':report['excerpt_start_sec'],
        'comparison':report['objective_comparison'],
        'capped_band_adjustment_db':report['capped_band_adjustment_db']},indent=2))