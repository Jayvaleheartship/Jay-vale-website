#!/usr/bin/env python3
"""Make level-matched, unlabeled ABX audio excerpts from Interlude; no provenance claim."""
import hashlib,json,zipfile,subprocess
from pathlib import Path
import numpy as np
import soundfile as sf
BASE=Path('/mnt/data/interlude_naturalness_20261129')
OUT=BASE/'blind_test'
OUT.mkdir(exist_ok=True)
FS=48000
SOURCE=BASE/'interlude_AI_reference_mix.wav'
TREAT=BASE/'interlude_AI_vocal_performance_study_mix.wav'
SEGMENTS=[('lead_focused',98,25),('backing_focused',163,25)]
KEY={}
for name,start,duration in SEGMENTS:
    with sf.SoundFile(SOURCE) as a,sf.SoundFile(TREAT) as b:
        a.seek(int(start*FS));b.seek(int(start*FS))
        original=a.read(int(duration*FS),always_2d=True,dtype='float64')
        changed=b.read(int(duration*FS),always_2d=True,dtype='float64')
    rms=lambda y:float(np.sqrt(np.mean(y**2)))
    changed*=rms(original)/(rms(changed)+1e-12)
    # Exact same global scale to avoid clipping after excerpt gain match.
    peak=max(float(np.max(np.abs(original))),float(np.max(np.abs(changed))))
    scale=min(1.,0.985/max(peak,1e-12))
    original*=scale;changed*=scale
    # Random-ish deterministic assignment for real blind A/B with an X copy.
    flip=(int(hashlib.sha256(name.encode()).hexdigest()[0],16)%2==0)
    variants={'A':changed if flip else original,'B':original if flip else changed}
    xchoice='A' if (int(hashlib.sha256((name+'X').encode()).hexdigest()[0],16)%2==0) else 'B'
    variants['X']=variants[xchoice]
    KEY[name]={'A':'performance_test' if flip else 'untouched_AI_reference',
               'B':'untouched_AI_reference' if flip else 'performance_test',
               'X_is':xchoice,'start':start,'duration':duration,
               'level_matching':'RMS level-matched to <=0.01 dB before 320kbps encode'}
    for label,data in variants.items():
        temp=OUT/f'{name}_{label}.wav'
        dest=OUT/f'{name}_{label}.mp3'
        sf.write(temp,data,FS,subtype='PCM_24')
        cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-y','-i',str(temp),'-codec:a','libmp3lame','-b:a','320k',str(dest)]
        r=subprocess.run(cmd,capture_output=True)
        if r.returncode:raise RuntimeError(r.stderr.decode(errors='replace'))
        temp.unlink()
(OUT/'ANSWER_KEY.json').write_text(json.dumps(KEY,indent=2)+'\n')
(OUT/'LISTENING_TEST.md').write_text('''# Jay Vale Interlude — blind A/B/X listening test

This compares the SAME AI vocal source before and after gentle phrase-level gain
processing. No human voice was recorded, cloned, or inferred, and no NF audio was used.

For each of lead_focused and backing_focused:
1. Play A and B at the same fixed listening volume.
2. Play X and guess whether it is A or B (ABX discrimination).
3. Without opening ANSWER_KEY.json, rate A and B independently on 1–5 scales:
   - natural-sounding rhythm and dynamic contrast
   - intelligibility and consonants
   - retained Jay Vale character
   - audible pumping, clipping or strange changes (lower = better)
4. Describe specific moments you would want re-performed by a real singer.
5. Only then reveal the answer key.

ABX X uses an exact MP3 re-encode of one of the two conditions. Passing an ABX
trial shows detectability, NOT a claim about human origin. If the changes are not
audible or do not improve quality, keep the original.

The two sections are 98–123 s (lead-focused) and 163–188 s (backing-focused).
The same source-retained 10 instrumental parts are in both mixes. These are
research mixes, NOT licensed independent reconstructions or final masters.

ACRCloud: NOT RUN. Blind listening results: NOT COLLECTED.
''')
print(json.dumps(KEY,indent=2))