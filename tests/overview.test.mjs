import test from 'node:test';
import assert from 'node:assert/strict';
import { summarizePeriod } from '../site/period.mjs';
import { thermalEvidence, thermalBand, regionalRows, phaseLabel, chartIndex } from '../site/overview.mjs';
import { icingSignals } from '../site/time.mjs';

const start=Date.UTC(2025,0,1);
const iso=i=>new Date(start+i*3600000).toISOString();
const point=(name, overrides={})=>({name,hours:Array.from({length:72},(_,i)=>({
  interval_start:iso(i),state_time:iso(i+1), bridge:{index:0,pavement_c:8,snow_status:'below_indicator',...overrides[i]}, road:{index:0,pavement_c:10,snow_status:'below_indicator'}
}))});

test('temperature evidence independent of missing ice index and unavailable period tail',()=>{
 const p=point('warm', {0:{index:null,pavement_c:8},1:{index:null,pavement_c:null},2:{index:null,pavement_c:0},3:{index:7,mechanism:'Frost or vapor deposition'}});
 const s=summarizePeriod(p,'bridge',24);
 assert.equal(s.classification,'unknown');
 assert.deepEqual(thermalEvidence(p,'bridge',0,24),{minimumC:0,knownHours:23,missingHours:1,unknownIceWarmHours:2,unknownIceColdHours:1,unknownIceNoTempHours:1,unavailableRows:0,atOrBelowHours:1});
 assert.equal(thermalEvidence(p,'bridge',70,24).missingHours,22);
 assert.equal(thermalEvidence(p,'bridge',70,24).unavailableRows,22);
 assert.equal(thermalEvidence(p,'bridge',70,24).unknownIceNoTempHours,0);
 assert.equal(thermalBand(0).label,'≤32°F');
 assert.equal(thermalBand(.001).label,'>32–40°F');
 assert.equal(thermalBand(8/1.8).label,'>32–40°F');
 assert.equal(thermalBand(8/1.8+.001).label,'>40–50°F');
 assert.equal(thermalBand(18/1.8).label,'>40–50°F');
 assert.equal(thermalBand(18/1.8+.001).label,'>50°F');
 assert.equal(thermalBand(null).label,'Unavailable');
});

test('regional rows preserve carry-in, gap, unavailable tail, snow and chronological sorting',()=>{
 const points=[point('unknown',{2:{index:null}}),point('later',{6:{index:4},7:{index:0}}),
 point('carry',{0:{index:4},1:{index:0},3:{index:4},4:{index:null},6:{index:4}}),point('snow',{1:{snow_status:'unassessed'}})];
 const rows=regionalRows(points,'bridge',1,24,3,'onset','all');
 assert.deepEqual(rows.map(x=>x.point.name),['carry','later','snow','unknown']);
 assert.equal(rows[0].summary.carryIn,true);
 assert.equal(rows[0].summary.episodes.length,3);
 assert.equal(rows[0].summary.episodes[1].endingStatus,'gap');
 assert.equal(rows[0].cells[0].signal,icingSignals.none);
 assert.equal(rows[0].cells[3].signal,icingSignals.unknown);
 assert.deepEqual(regionalRows(points,'bridge',1,24,3,'onset','signals').map(x=>x.point.name),['carry','later']);
 assert.equal(regionalRows(points,'bridge',1,24,3,'onset','snow').length,1);
 assert.equal(regionalRows(points,'bridge',1,24,3,'onset','unknown').length,2);
 assert.equal(regionalRows(points,'road',1,24,3,'onset','signals').length,0);
 const tail=regionalRows(points,'bridge',70,24,71,'name','all')[0].cells;
 assert.equal(tail.length,24);
 assert.equal(tail[2].signal,icingSignals.unknown);
 assert.equal(tail[2].available,false);
});

test('phase labels distinguish absent QPF, trace, ambiguous phase and zero',()=>{
 assert.equal(phaseLabel({qpf_mm:null,phase:'rain'}),'QPF unavailable');
 assert.equal(phaseLabel({qpf_mm:0,phase:'unknown'}),'No QPF in forecast inputs');
 assert.equal(phaseLabel({qpf_mm:.00254,phase:'rain'}),'Rain · <0.1 in');
 assert.equal(phaseLabel({qpf_mm:1,phase:'unknown'}),'Phase unresolved · <0.1 in');
 assert.equal(phaseLabel({qpf_mm:6.35,phase:'rain'}),'Rain · 0.3 in');
 assert.equal(phaseLabel({qpf_mm:25.4,phase:'rain'}),'Rain · 1.0 in');
 assert.equal(chartIndex(80,48,112,24),12);
 assert.equal(chartIndex(-100,48,112,24),0);
 assert.equal(chartIndex(999,48,112,24),23);
});
