// Run with node tests/evening.cjs. Exercise the actual browser filter with a fixed clock.
process.env.TZ='Europe/Prague';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const src=fs.readFileSync(require('node:path').join(__dirname,'../uka-app.js'),'utf8');
const slice=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
const code=[slice('const daysFromNow=', '\n'),slice('function stillRunning','// Administrační'),slice('function filterEvents','function homeFilterArgs'),slice('function hasVerifiedCoords','\n'),slice('function distance(a,b)','\n')].join('\n');
const RealDate=Date;
let now=+new RealDate(2026,11,13,19);
class Clock extends RealDate {
  constructor(...args){super(...(args.length?args:[now]))}
  static now(){return now}
}
const event=(id,time,fields={})=>({id,time,date:'2026-12-13',lat:49.195,lng:16.608,...fields});
const events=[event('old','17:00'),event('far','20:00',{lat:50}),event('live','18:00',{end_at:'2026-12-14T01:00:00+01:00'}),event('later','20:00',{lat:49.21}),event('night','02:00',{date:'2026-12-14'}),event('morning','08:00',{date:'2026-12-14'})];
const run=new Function('Date','allMergedEvents','correctEventCategory','onlyAvailable',code+'\nreturn filterEvents({period:"evening",loc:[49.195,16.608],maxRadius:5}).map(e=>e.id)');
const check=()=>run(Clock,()=>events,e=>e,false);
assert.deepEqual(check(),['live','night','later']);
now=+new RealDate(2026,11,14,0,30);
assert.deepEqual(check(),['live','night']);
now=+new RealDate(2026,11,14,1,1);
assert.deepEqual(check(),['night']);
