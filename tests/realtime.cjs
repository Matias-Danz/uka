// Test the shipped modules with a fake clock and no network or credentials.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const timers = new Map(), channels = [], handlers = {};
let nextTimer = 0, reads = 0, seen = 0, user = {id:'a'};
const doc = {
  hidden:false, documentElement:{dataset:{}}, getElementById:()=>null,
  addEventListener:(key,cb)=>{handlers[key]=cb}
};
const client = {
  auth:{
    getSession:async()=>({data:{session:{user}}}),
    onAuthStateChange:fn=>{handlers.auth=fn}
  },
  channel(){
    const ch={
      on(kind,params,fn){this.receive=fn;this.params=params;return this},
      subscribe(fn){this.status=fn;fn('SUBSCRIBED');return this}
    };
    channels.push(ch);
    return ch;
  },
  removeChannel:async ch=>{ch.removed=true}
};
const context=vm.createContext({
  location:{hash:'#messages/b'}, document:doc,console,
  window:{ukaSupabaseClient:client,addEventListener:(name,fn)=>{handlers[name]=fn}},
  MutationObserver:class {observe(){}},
  setTimeout(fn,delay){timers.set(++nextTimer,{fn,delay});return nextTimer},
  clearTimeout(id){timers.delete(id)}
});
for(const name of ['uka-social-api.js','uka-online.js']){
  vm.runInContext(fs.readFileSync(name,'utf8'),context,{filename:name});
}
Object.assign(context.window.UKASocial,{
  getConversation:async()=>{reads++;return []},getMyProfile:async()=>user,
  getMessageOverview:async()=>[],getFriends:async()=>[{friend_id:'b'}],
  getChatPreference:async()=>null,getFriendRequests:async()=>({}),
  markConversationSeen:async()=>{seen++}
});
const tick=async delay=>{
  const task=[...timers].find(([,v])=>v.delay===delay);
  assert.ok(task,'Expected timer '+delay);
  timers.delete(task[0]);await task[1].fn();await new Promise(setImmediate);
};
(async()=>{
  await context.window.UKAOnline.mount();
  assert.equal(channels.length,2);
  const [dm,rx]=channels;
  assert.equal(dm.params.table,'direct_messages');
  assert.equal(dm.params.filter,undefined);
  await tick(30000);
  assert.equal(reads,2);
  const deliver=(sender_id,recipient_id,id)=>dm.receive({new:{id,sender_id,recipient_id,body:'test'}});
  deliver('b','c','foreign');
  deliver('b','a','mine');deliver('b','a','mine');
  assert.equal(seen,1);
  rx.status('CHANNEL_ERROR');await tick(5000);
  assert.equal(reads,3);
  rx.status('SUBSCRIBED');await tick(0);assert.equal(reads,4);
  doc.hidden=true;handlers.visibilitychange();assert.equal(timers.size,0);
  deliver('b','a','hidden');assert.equal(seen,1);
  doc.hidden=false;handlers.visibilitychange();await tick(0);
  user=null;handlers.auth();await tick(0);
  assert.ok(dm.removed&&rx.removed);
  deliver('b','a','late');assert.equal(seen,1);
  assert.equal(timers.size,0);
  // Render the live module with two conversations and a delayed response.
  const root={innerHTML:''},portal={innerHTML:''};
  doc.body={classList:{toggle(){}}};
  doc.getElementById=id=>({ukaOnlineRoot:root,ukaSocialPortal:portal})[id]||null;
  context.requestAnimationFrame=()=>{};
  const api=context.window.UKASocial;
  const ui=context.window.UKAOnline;
  api.getFriends=async()=>['b','c'].map(id=>({friend_id:id,profile:{id,username:'friend-'+id}}));
  api.getConversation=async()=>[{id:'wrong',body:'unrelated',sender_id:'b',recipient_id:'c'}];
  user={id:'a'};
  await ui.mount();
  assert.ok(root.innerHTML.includes('ukaChatInput'));
  assert.ok(!root.innerHTML.includes('unrelated'));
  handlers.input({target:{id:'ukaChatInput',value:'secret draft',style:{},scrollHeight:10}});
  context.location.hash='#messages/c';
  await ui.mount();
  assert.ok(root.innerHTML.includes('friend-c'));
  assert.ok(!root.innerHTML.includes('secret draft'));
  await ui.openShare({id:'ev',title:'Private share'});
  assert.ok(portal.innerHTML.includes('friend-b'));
  let resolveRead;
  api.getConversation=()=>new Promise(resolve=>{resolveRead=resolve});
  const old=ui.mount();
  await new Promise(setImmediate);
  user=null;handlers.auth('SIGNED_OUT',null);
  assert.equal(portal.innerHTML,'');
  assert.ok(!root.innerHTML.includes('friend-c'));
  user={id:'new'};
  api.getConversation=async()=>[];
  await ui.mount();
  resolveRead([{id:'late',sender_id:'a',recipient_id:'c',body:'previous session'}]);
  await old;
  assert.ok(!root.innerHTML.includes('previous session'));
  await assert.rejects(api.sendDirectMessage('c','stale',null,'a'),/Účet se změnil/);
})().catch(err=>{console.error(err);process.exitCode=1});
