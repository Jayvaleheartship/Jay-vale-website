"""Music-production guidance from ORIGINAL Interlude measured energy, not transcribed words."""
from pathlib import Path
import csv,json
import numpy as np
from performance_contrast import decode_pcm_to_raw,amplitude_envelope,build_gain
BASE=Path('/mnt/data/interlude_naturalness_20261129')
ORIG=Path('/mnt/data/interlude_working/original')
INFO={}
for stem,src in [('lead',ORIG/'0 Lead Vocals.mp3'),('backing',ORIG/'1 Backing Vocals.mp3')]:
 tmp=BASE/('_tmp_cue_'+stem+'.f32le')
 pcm=decode_pcm_to_raw(src,tmp)
 levels=amplitude_envelope(pcm);gains,_=build_gain(levels)
 del pcm
 tmp.unlink(missing_ok=True)
 assert len(levels)==len(gains)
 data=[]
 for i,(level,gain) in enumerate(zip(levels,gains)):
  active=level>-43
  cue='energetic' if gain>.35 else ('restrained' if gain<-.35 else 'neutral')
  data.append([round((i+.5)*.1,3),round(float(level),2),round(float(gain),3),int(active),cue])
 with (BASE/(stem+'_performance_cues_100ms.csv')).open('w',newline='') as f:
  w=csv.writer(f);w.writerow(['time_sec','original_rms_dbfs','trial_gain_db','active_flag','dynamic_cue']);w.writerows(data)
 segments=[]
 for beg in range(0,len(data),40):
  window=data[beg:beg+40]
  seg={'from_sec':round(beg*.1,1),'to_sec':round(min(len(data),beg+40)*.1,1),
       'avg_rms_dbfs':round(float(np.mean([r[1] for r in window])),1),
       'avg_gain_db':round(float(np.mean([r[2] for r in window])),3),
       'active_share':round(float(np.mean([r[3] for r in window])),2)}
  segments.append(seg)
 INFO[stem]=segments
(BASE/'Interlude_Performance_Cue_Sheet.md').write_text('''# Interlude — Real-performance cue map (original audio analysis)

Artist: Jay Vale; performer/writer/producer credit as provided by user: Jimmy Jansen.

**This is not transcription, and it does not identify breaths or words.** It only
locates energy, quietness and dynamic contrasts in the original reference stems.
NF is a high-level stylistic reference for precision, pressure changes and
narrative pacing; no NF audio, voice, distinctive lyrics or samples were used.

In a genuine vocal re-recording, consider contrasting quieter reflective phrases
with clearer louder emotional peaks *where the lyrics justify them*. Respect
natural inhale opportunities instead of generating arbitrary fake breaths.
Have the artist approve every timing/intonation decision by ear.

Available in separate lead/backing 100 ms CSV tables:
- time: source audio timeline;
- original_rms_dbfs: measured signal energy, NOT vocal emotion;
- trial_gain_db: gentle applied performance-contrast gain in our DSP test;
- active_flag/cue: provisional acoustic hints, never confirmed articulations.

**Do not infer exact NF phrasing, emotional intent, or human voice provenance
from these measurements.** The user must contribute actual recorded takes for
a genuinely human-recorded Interlude vocal.

'''+''.join(f'## {stem.title()} — 4-second energy overview\n\n| From–to | Avg source RMS | Avg trial gain | Activity |\n|---|---:|---:|---:|\n'+''.join(f"| {v['from_sec']:.1f}–{v['to_sec']:.1f}s | {v['avg_rms_dbfs']:.1f} dBFS | {v['avg_gain_db']:+.3f} dB | {v['active_share']:.0%} |\n" for v in segments)+'\n' for stem,segments in INFO.items()))
print('cue count', {name:len(v) for name,v in INFO.items()})