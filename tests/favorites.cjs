const assert=require('node:assert/strict');
const fs=require('node:fs');
const src=fs.readFileSync(require('node:path').join(__dirname,'../uka-app.js'),'utf8');
const slice=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
const code=[slice('  const STORE=', '  let approvedSubmissions'),slice('  let favoriteOwner,','function showDetails(id)'),slice('  function switchFavorites(', "  document.addEventListener('click',e=>{")].join('\n');
const cells=new Map([['uka-favorites-v1','["unknown"]']]);
const storage={getItem:k=>cells.get(k),setItem:(k,v)=>cells.set(k,v)};
const tick=()=>new Promise(resolve=>setTimeout(resolve,5));
let session=null, notify, fetchRows, save, writeCount=0;
const client={
  auth:{getSession:async()=>({data:{session}}),onAuthStateChange:fn=>{notify=fn}},
  from(table){
    assert.equal(table,'user_favorites');
    return {select:()=>({eq:(_,owner)=>({limit:()=>fetchRows(owner)})}),
      insert:row=>{writeCount++;return save(row)},
      delete:()=>({eq:(_,owner)=>({eq:(_,id)=>save({user_id:owner,event_id:id})})})};
  }
};
const api=new Function('window','localStorage',`
  const el=()=>null,repaintFavorites=()=>{},settleAuthButton=()=>{},showToast=()=>{};
  ${code}
  return {startUserFavoritesSync,toggleFav,ids:()=>[...favorites]};
`)({ukaSupabaseClient:client},storage);
function switchTo(id){
  session=id?{user:{id}}:null;
  notify(id?'SIGNED_IN':'SIGNED_OUT',session);
}
(async()=>{
  await api.startUserFavoritesSync(client);
  assert.deepEqual(api.ids(),[]);
  await api.toggleFav('guest');
  let finishRead;
  fetchRows=owner=>owner==='A'?new Promise(r=>finishRead=r):{data:[{event_id:'B1'}]};
  switchTo('A');
  assert.deepEqual(api.ids(),[]);
  await tick();
  switchTo('B');
  await tick();
  finishRead({data:[{event_id:'A1'}]});
  await tick();
  assert.deepEqual(api.ids(),['B1']);
  save=()=>({error:{code:'denied'}});
  await api.toggleFav('B1');
  assert.deepEqual(api.ids(),['B1']);
  save=row=>{assert.equal(row.user_id,'B');return {error:null}};
  await api.toggleFav('B2');
  await api.toggleFav('B1');
  assert.deepEqual(api.ids(),['B2']);
  fetchRows=()=>new Promise(r=>finishRead=r);
  switchTo('B');
  await tick();
  await api.toggleFav('B4');
  finishRead({data:[{event_id:'B2'}]});
  await tick();
  assert.deepEqual(api.ids(),['B2','B4']);
  let finishWrite;
  save=()=>new Promise(r=>finishWrite=r);
  const pending=api.toggleFav('B3');
  await api.toggleFav('B3');
  assert.equal(writeCount,3);
  switchTo(null);
  finishWrite({error:null});
  await pending;
  assert.deepEqual(api.ids(),['guest']);
  assert.deepEqual([...cells.values()],['["unknown"]','["guest"]']);
})().catch(err=>{console.error(err);process.exitCode=1});
