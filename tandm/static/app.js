'use strict';
const $ = (id) => document.getElementById(id);
const state = {me:null,org:null,conv:null,team:[],events:null,timer:null,requestKey:null,chosenDraft:null};
const show = (id,visible) => $(id).hidden = !visible;
function toast(message){const el=$('toast');el.textContent=message;el.classList.add('show');clearTimeout(state.timer);state.timer=setTimeout(()=>el.classList.remove('show'),4500)}
async function api(path,method='GET',payload){
 const headers={}; if(payload!==undefined)headers['Content-Type']='application/json';
 if(method!=='GET')headers['X-CSRF-Token']=state.me?.csrf||'';
 const res=await fetch(path,{method,headers,credentials:'same-origin',body:payload===undefined?undefined:JSON.stringify(payload)});
 const data=await res.json().catch(()=>({})); if(!res.ok)throw Error(typeof data.detail==='string'?data.detail:data.status==='uncertain'?'Delivery could not be verified. Check Meta before trying again.':data.status==='rejected'?'Meta rejected the message. Check channel permissions and messaging window.':`Request failed (${res.status})`);return data;
}
const date=(seconds)=>new Date(seconds*1000).toLocaleString();
function node(tag,text,cls){const el=document.createElement(tag);if(text!==undefined)el.textContent=text;if(cls)el.className=cls;return el}
function clear(el){el.replaceChildren()}
function option(value,label){const el=node('option',label);el.value=String(value);return el}
function memberTag(name,color){const tag=node('span',name,'employee-tag');tag.style.borderColor=color||'#8ca8d3';return tag}
async function load(){
 try{state.me=await api('/api/me');show('login',false);show('workspace',true);$('identity').replaceChildren(node('span',state.me.name));
 const logout=node('button','Sign out');logout.addEventListener('click',async()=>{try{await api('/auth/logout','POST',{});window.location.reload()}catch(e){toast(e.message)}});$('identity').append(logout);
 const select=$('org');clear(select);for(const org of state.me.organizations)select.append(option(org.id,org.name));state.org=Number(select.value);
 select.addEventListener('change',async()=>{state.org=Number(select.value);state.conv=null;state.requestKey=null;show('send-form',false);show('ai-panel',false);await reload();connectEvents()});
 for(const id of ['filter','search'])$(id).addEventListener(id==='search'?'input':'change',()=>refreshList().catch(e=>toast(e.message)));
 $('refresh').addEventListener('click',()=>reload().catch(e=>toast(e.message)));
 $('org-form').addEventListener('submit',createOrganization);$('team-form').addEventListener('submit',addTeam);$('scope-form').addEventListener('submit',saveScope);$('reply-form').addEventListener('submit',addReply);
 $('knowledge-form').addEventListener('submit',addKnowledge);$('send-form').addEventListener('submit',sendReply);
 $('send-body').addEventListener('input',()=>{state.requestKey=null});
 for(const button of document.querySelectorAll('[data-ai]'))button.addEventListener('click',()=>runAI(button.dataset.ai,button));
 $('use-ai').addEventListener('click',()=>{if(state.chosenDraft){$('send-body').value=state.chosenDraft.slice(0,1000);state.requestKey=null;$('send-body').focus();toast('Draft inserted. Review and click Send reply to deliver.')}});
 try{await reload();connectEvents()}catch(e){toast('Unable to load workspace: '+e.message)}
 }catch(e){show('workspace',false);show('login',true);$('login-error').textContent=e.message==='Sign in with Google first'||e.message.startsWith('Session expired')?'':e.message;}
}
function connectEvents(){
 state.events?.close();if(!state.org)return;
 state.events=new EventSource('/api/stream?org_id='+state.org);$('sync-status').textContent='Connecting…';
 state.events.addEventListener('open',()=>{$('sync-status').textContent='Live updates connected'});
 state.events.addEventListener('refresh',()=>{reload().catch(e=>toast(e.message))});
 state.events.addEventListener('error',()=>{$('sync-status').textContent='Reconnecting…'});
}
async function reload(){await Promise.all([refreshList(),loadTeam(),loadSavedReplies()]);const mine=state.me.organizations.find(o=>o.id===state.org);
 if(mine?.role==='admin')await Promise.all([loadKnowledge(),loadOverview(),loadScope()]);if(state.conv)await selectConversation(state.conv)}
async function refreshList(){if(!state.org)return;const qs=new URLSearchParams({org_id:String(state.org),filter:$('filter').value,q:$('search').value});
 const data=await api('/api/conversations?'+qs);const list=$('list');clear(list);
 if(!data.items.length){list.append(node('p','No conversations match this filter.','muted'));return}
 for(const item of data.items){const btn=node('button');btn.className='conversation';btn.setAttribute('aria-current',String(item.id===state.conv));
 btn.append(node('strong',item.provider==='facebook'?'Messenger':'Instagram'));
 btn.append(node('div',`Customer ${item.customer_id}`,'meta'));btn.append(node('div',item.last_preview,'preview'));
 btn.append(node('div',item.assignee_name?'Assigned to '+item.assignee_name:'Unassigned','meta'));
 btn.addEventListener('click',()=>selectConversation(item.id).catch(e=>toast(e.message)));list.append(btn)}
}
async function loadTeam(){const data=await api('/api/team?org_id='+state.org);state.team=data.items;const mine=state.me.organizations.find(o=>o.id===state.org);
 const admin=mine.role==='admin';for(const id of ['team-admin','save-reply-admin','knowledge-admin','overview-admin'])show(id,admin);
 if(admin){clear($('members'));for(const member of state.team){const card=node('div',undefined,'member');card.append(memberTag(member.name,member.color));card.append(node('span',` ${member.email} · ${member.role}`));
 if(member.id!==state.me.id){const revoke=node('button','Revoke access');revoke.addEventListener('click',async()=>{if(!confirm(`Remove ${member.email} from this organization?`))return;
 try{await api('/api/team/'+member.id+'?org_id='+state.org,'DELETE');toast('Access revoked');await reload()}catch(e){toast(e.message)}});card.append(revoke)}$('members').append(card)}}
}
async function loadSavedReplies(){const data=await api('/api/saved-replies?org_id='+state.org);const el=$('replies');clear(el);
 if(!data.items.length){el.append(node('p','No saved replies yet.','muted'));return}
 const admin=state.me.organizations.find(o=>o.id===state.org)?.role==='admin';
 for(const r of data.items){const card=node('div',undefined,'note');card.append(node('strong',r.title));card.append(node('p',r.body));
 const use=node('button','Use in reply');use.addEventListener('click',()=>{if(!state.conv){toast('Select a conversation first');return}if($('send-form').hidden){toast('Reply sending is unavailable on this conversation');return}$('send-body').value=r.body.slice(0,1000);state.requestKey=null;$('send-body').focus()});card.append(use);
 if(admin){const del=node('button','Delete reply');del.addEventListener('click',async()=>{if(!confirm('Delete this saved reply?'))return;
 try{await api(`/api/saved-replies/${r.id}?org_id=${state.org}`,'DELETE');toast('Saved reply deleted');await loadSavedReplies()}catch(e){toast(e.message)}});card.append(del)}el.append(card)} }
async function selectConversation(id){state.conv=id;const data=await api('/api/conversations/'+id);if(state.conv!==id)return;const conv=data.conversation;
 clear($('thread-head'));$('thread-head').append(node('h2',conv.provider==='facebook'?'Messenger conversation':'Instagram conversation'));
 $('thread-head').append(node('p',`Customer ID ${conv.customer_id}`));
 const messages=$('messages');clear(messages);if(!data.messages.length)messages.append(node('p','No messages yet','muted'));
 for(const msg of data.messages){const bubble=node('div',undefined,'bubble'+(msg.direction==='outbound'?' outgoing':''));
 if(msg.direction==='outbound')bubble.append(memberTag(msg.sender_name||'Team',msg.sender_color));
 bubble.append(node('div',msg.body));bubble.append(node('time',date(msg.created_at)));messages.append(bubble)}
 show('send-form',data.send_available);$('reply-info').textContent=data.send_reason;
 show('ai-panel',data.ai_available);if(!data.ai_available)show('use-ai',false);
 const details=$('selected-details');clear(details);const label=node('label','Assigned employee');const sel=node('select');sel.setAttribute('aria-label','Assigned employee');
 sel.append(option('','Unassigned'));for(const u of state.team)sel.append(option(u.id,`${u.name} (${u.role})`));sel.value=conv.assignee_id===null?'':String(conv.assignee_id);
 const assignBtn=node('button','Update assignment');assignBtn.addEventListener('click',async()=>{try{assignBtn.disabled=true;const result=await api(`/api/conversations/${id}/assign`,'POST',{assignee_id:sel.value?Number(sel.value):null});toast(result.email_notification==='queued'?'Assignment saved; email notification queued':'Assignment saved');await refreshList();await selectConversation(id)}catch(e){toast(e.message)}finally{assignBtn.disabled=false}});
 label.append(sel);details.append(label,assignBtn);details.append(node('h3','Internal notes'));
 const notes=node('div');notes.className='note-list';if(!data.notes.length)notes.append(node('p','No internal notes','muted'));
 for(const note of data.notes){const card=node('div',undefined,'note');card.append(memberTag(note.author,note.color));card.append(node('small',date(note.created_at)));card.append(node('p',note.body));notes.append(card)}details.append(notes);
 const form=node('form');const text=node('textarea');text.maxLength=2000;text.required=true;text.placeholder='Note for teammates only';text.setAttribute('aria-label','Private internal note');const save=node('button','Add private note');save.type='submit';
 form.append(text,save);form.addEventListener('submit',async(e)=>{e.preventDefault();try{save.disabled=true;await api(`/api/conversations/${id}/notes`,'POST',{body:text.value});toast('Private note saved');await selectConversation(id)}catch(err){toast(err.message)}finally{save.disabled=false}});details.append(form);
 await refreshList();
}
async function sendReply(e){e.preventDefault();if(!state.conv)return;
 const button=$('send-button'),body=$('send-body').value;if(!body.trim())return;
 if(!confirm('Send this message to the customer through Meta?'))return;
 if(!state.requestKey)state.requestKey=crypto.randomUUID();button.disabled=true;
 try{const result=await api(`/api/conversations/${state.conv}/send`,'POST',{body,request_key:state.requestKey});
 if(result.status==='sent'){toast('Message sent through Meta');$('send-body').value='';state.requestKey=null;await selectConversation(state.conv)}
 else{toast('Send outcome: '+result.status+'. Check Meta before trying again.')}}
 catch(err){toast(err.message)}finally{button.disabled=false}
}
async function runAI(action,button){if(!state.conv)return;button.disabled=true;$('ai-output').textContent='Generating '+action+'…';show('use-ai',false);state.chosenDraft=null;
 try{const result=await api(`/api/conversations/${state.conv}/ai`,'POST',{action});$('ai-output').textContent=result.result;
 if(action==='draft'&&!$('send-form').hidden){state.chosenDraft=result.result;show('use-ai',true)}}catch(e){$('ai-output').textContent='';toast(e.message)}finally{button.disabled=false}}
async function loadScope(){const result=await api('/api/org-settings?org_id='+state.org);$('agent-scope').value=result.agent_scope;$('channel-settings').textContent=result.configured_channels.length?result.configured_channels.map(c=>c.provider+' account '+c.business_id).join(' · '):'No Meta business channel registered for this organization. Configure protected service credentials to connect.'}
async function saveScope(e){e.preventDefault();try{await api('/api/org-settings?org_id='+state.org,'POST',{agent_scope:$('agent-scope').value});toast('Employee visibility policy saved');await reload()}catch(err){toast(err.message)}}
async function createOrganization(e){e.preventDefault();if(!confirm('Create a new organization and make your Google account its administrator?'))return;
 try{const result=await api('/api/organizations','POST',{name:$('new-org-name').value,slug:$('new-org-slug').value});
 state.me.organizations.push({id:result.id,name:result.name,role:result.role});$('org').append(option(result.id,result.name));$('org').value=String(result.id);state.org=result.id;state.conv=null;
 $('org-form').reset();show('send-form',false);show('ai-panel',false);await reload();connectEvents();toast('Organization created. Connect Meta accounts through protected service settings.')}
 catch(err){toast(err.message)}}
async function addTeam(e){e.preventDefault();try{await api('/api/team?org_id='+state.org,'POST',{email:$('team-email').value,role:$('team-role').value});$('team-form').reset();toast('Member added. They may now sign in with Google.');await loadTeam()}catch(err){toast(err.message)}}
async function addReply(e){e.preventDefault();try{await api('/api/saved-replies?org_id='+state.org,'POST',{title:$('reply-title').value,body:$('reply-body').value});$('reply-form').reset();toast('Saved reply added');await loadSavedReplies()}catch(err){toast(err.message)}}
async function addKnowledge(e){e.preventDefault();try{await api('/api/knowledge?org_id='+state.org,'POST',{title:$('knowledge-title').value,content:$('knowledge-content').value});$('knowledge-form').reset();toast('Approved knowledge saved');await loadKnowledge()}catch(err){toast(err.message)}}
async function loadKnowledge(){const data=await api('/api/knowledge?org_id='+state.org);clear($('knowledge-list'));
 for(const entry of data.items){const el=node('div',undefined,'note');el.append(node('strong',entry.title));el.append(node('p',entry.content));
 const del=node('button','Delete knowledge');del.addEventListener('click',async()=>{if(!confirm('Delete this approved fact?'))return;
 try{await api(`/api/knowledge/${entry.id}?org_id=${state.org}`,'DELETE');await loadKnowledge()}catch(e){toast(e.message)}});el.append(del);$('knowledge-list').append(el)}}
async function loadOverview(){const result=await api('/api/admin/overview?org_id='+state.org);const metrics=$('metrics');clear(metrics);
 for(const [label,value] of Object.entries(result.metrics))metrics.append(node('p',`${label.replaceAll('_',' ')}: ${value}`));
 const el=$('audit-list');clear(el);for(const event of result.events){el.append(node('p',`${date(event.created_at)} · ${event.actor||'System'} · ${event.event} · #${event.resource_id||'—'}`,'audit-item'))}}
window.addEventListener('offline',()=>{$('sync-status').textContent='Offline — outgoing messages paused'});
window.addEventListener('online',()=>{if(state.me)reload().catch(e=>toast(e.message))});
load();