/* Shows current and saved activity in Workbench. */
import {el} from '../shared/ui.js';
import {runActivity} from './run-activity.js';
import {targetRuns} from './workbench-view.js';
function timeOf(value) {
  const time = Date.parse(value);
  return Number.isFinite(time) ? new Date(time).toISOString().slice(11, 19) : '';
}
export function compactActivity(value){
  const state=value.state, stage=state.stage, collecting=['baseline_running','testing'].includes(stage);
  if(!collecting && stage!=='packaging')return [];
  const target=stage==='packaging'?targetRuns(value.executions,value.candidate_revision).at(-1):null;
  const run=state.run || target?.document.run;
  const rows=runActivity(value,run?.id,stage==='packaging'?'testing':stage).map(entry=>({
    time:timeOf(entry.time),message:entry.message,type:'activity'}));
  if(target) {
    const received=timeOf(target.created_at_utc);
    rows.push({time:received,message:'Execution receipt received',type:'activity'});
    for(const command of target.document.stages||[]) {
      rows.push({time:'',message:'$ '+command.argv.join(' '),type:'command'});
      const last=(command.stderr||command.stdout||'').trimEnd().split('\n').at(-1);
      if(last)rows.push({time:'',message:last,type:'output'});
      rows.push({time:'',message:'exit '+command.exit_code,type:command.exit_code===0?'success':'error'});
    }
  }
  return rows;
}
export function activityConsole(){
  const panel=el('section',null,'activity-console'),head=el('div',null,'console-heading');
  panel.setAttribute('aria-label','Live command activity');head.append(el('strong','Terminal'),el('span','UTC'));
  const log=el('div',null,'activity-lines');log.setAttribute('role','log');log.setAttribute('aria-live','polite');log.tabIndex=0;
  panel.append(head,log);let seen='',follow=true;
  log.onscroll=()=>{follow=log.scrollHeight-log.clientHeight-log.scrollTop<12;};
  return {panel,update(v){
    const rows=compactActivity(v),key=JSON.stringify(rows);panel.hidden=!rows.length;
    if(key===seen)return;seen=key;
    const old=log.children,atTail=follow;
    let i=0;while(i<old.length&&i<rows.length&&old[i].dataset.key===JSON.stringify(rows[i]))i++;
    while(log.children.length>i)log.lastChild.remove();
    for(const r of rows.slice(i)){
      const line=el('div',null,'console-line');line.dataset.type=r.type;line.dataset.key=JSON.stringify(r);
      line.append(el('time',r.time),el('span',r.message));log.append(line);
    }
    if(atTail)log.scrollTop=log.scrollHeight;
  }};
}
