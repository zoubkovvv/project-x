import { filterJobs, workerRows } from "./ui.mjs";

const $ = id => document.getElementById(id);
const statuses = ["queued", "processing", "done", "failed"];
let activeStatus = "processing";
const escapeHTML = value => String(value ?? "—").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)
  });
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail));
  return data;
}
async function submit(body, batch=false) {
  document.querySelectorAll("button").forEach(b=>b.disabled=true);
  try { await api(batch?"/api/jobs/batch":"/api/jobs", body); $("message").textContent="Задачи приняты."; await refresh(); }
  catch(e) { $("message").textContent=e.message; }
  finally { document.querySelectorAll("button").forEach(b=>b.disabled=false); }
}
$("run").onsubmit=e=>{e.preventDefault();submit({algorithm:$("algorithm").value,seconds:Number($("seconds").value),multi:Number($("multi").value)});};
$("set").onclick=()=>submit({mode:"benchmark_set"},true);
$("hundred").onclick=()=>submit({mode:"random_100"},true);
$("fail").onclick=()=>submit({type:"fail"});
function result(job) {
  const parsed=job.parsed_result;
  if(!parsed) return "—";
  if(parsed.throughput) return Object.entries(parsed.throughput).map(([size,speed])=>
    escapeHTML(size)+" B: "+(speed>=1e6?(speed/1e6).toFixed(2)+" GB/s":(speed/1000).toFixed(2)+" MB/s")).join("<br>");
  return escapeHTML(parsed.sign_per_second)+" sign/s<br>"+escapeHTML(parsed.verify_per_second)+" verify/s";
}
async function refresh() {
  const [jobs,stats]=await Promise.all([api("/api/jobs"),api("/api/stats")]);
  $("stats").innerHTML=statuses.map(status=>'<button class="stat '+(status===activeStatus?'active':'')+'" data-status="'+status+'" aria-pressed="'+(status===activeStatus)+'"><strong>'+stats[status]+'</strong>'+status+'</button>').join("");
  $("stats").querySelectorAll("button").forEach(button => button.onclick = () => {
    activeStatus = button.dataset.status;
    refresh();
  });
  $("workers").innerHTML=workerRows(stats.workers).map(([worker,count])=>'<tr><td>'+escapeHTML(worker)+'</td><td>'+count+'</td></tr>').join("") || '<tr><td colspan="2">Нет завершённых задач</td></tr>';
  const expanded=new Set([...document.querySelectorAll("details[open]")].map(d=>d.id));
  $("jobs").innerHTML=filterJobs(jobs, activeStatus).map(j=>'<tr><td>'+escapeHTML(j.job_id.slice(0,8))+'<small>'+escapeHTML(j.created_at)+'</small></td><td>'+escapeHTML(j.type==="fail"?"fail":j.algorithm)+'<small>'+j.seconds+' sec · multi '+j.multi+'</small></td><td class="'+escapeHTML(j.status)+'">'+escapeHTML(j.status)+'<small>попытка '+j.attempt+'</small></td><td>'+escapeHTML(j.worker)+'<small>'+escapeHTML(j.node_name)+'</small></td><td>'+result(j)+'</td></tr><tr class="details-row"><td colspan="5"><details id="job-'+escapeHTML(j.job_id)+'"><summary>Подробности / raw output</summary><pre>'+escapeHTML(JSON.stringify(j,null,2))+'</pre></details></td></tr>').join("");
  expanded.forEach(id=>{if($(id)) $(id).open=true;});
  $("empty").hidden=filterJobs(jobs, activeStatus).length>0;
}
async function poll(){try{await refresh();}catch(e){$("message").textContent="Обновление недоступно: "+e.message;}setTimeout(poll,1500);}
poll();
