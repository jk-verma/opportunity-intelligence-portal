// Deploy only after applying personal_sync.sql and setting private secrets.
// Never expose a GitHub credential or the service role key to the frontend.
const origin = "https://jk-verma.github.io";
const cors = {"Access-Control-Allow-Origin":origin,"Access-Control-Allow-Headers":"authorization, apikey, content-type","Access-Control-Allow-Methods":"POST, OPTIONS","Vary":"Origin"};
const json=(body:unknown,status=200)=>new Response(JSON.stringify(body),{status,headers:{...cors,"Content-Type":"application/json"}});
Deno.serve(async(req)=>{
 if(req.headers.get("Origin")!==origin)return json({error:"Origin not allowed"},403);
 if(req.method==="OPTIONS")return new Response(null,{status:204,headers:cors});
 if(req.method!=="POST")return json({error:"Method not allowed"},405);
 const auth=req.headers.get("Authorization")||"";
 if(!auth.startsWith("Bearer "))return json({error:"Sign in first"},401);
 const base=Deno.env.get("SUPABASE_URL"), key=Deno.env.get("SUPABASE_SERVICE_ROLE_KEY"), github=Deno.env.get("PORTAL_GITHUB_TOKEN");
 const admins=(Deno.env.get("PORTAL_ADMIN_USER_IDS")||"").split(",").map(s=>s.trim()).filter(Boolean);
 if(!base||!key||!github||!admins.length)return json({error:"Administrator configuration incomplete"},503);
 try{
   const userRes=await fetch(base+"/auth/v1/user",{headers:{apikey:key,Authorization:auth},signal:AbortSignal.timeout(8000)});
   if(!userRes.ok)return json({error:"Invalid or expired session"},401);
   const user=await userRes.json();
   if(!admins.includes(user.id))return json({error:"Administrator permission required"},403);
   const lease=await fetch(base+"/rest/v1/rpc/portal_claim_refresh",{method:"POST",headers:{apikey:key,Authorization:"Bearer "+key,"Content-Type":"application/json"},body:JSON.stringify({p_user:user.id}),signal:AbortSignal.timeout(8000)});
   if(!lease.ok)return json({error:"Refresh service unavailable"},503);
   if(await lease.json()!==true)return json({error:"A refresh was requested recently. Try again after 30 minutes."},429);
   const gh=await fetch("https://api.github.com/repos/jk-verma/opportunity-intelligence-portal/actions/workflows/collect.yml/dispatches",{method:"POST",headers:{Authorization:"Bearer "+github,Accept:"application/vnd.github+json","Content-Type":"application/json","X-GitHub-Api-Version":"2022-11-28"},body:JSON.stringify({ref:"main"}),signal:AbortSignal.timeout(10000)});
   if(!gh.ok)return json({error:"GitHub did not accept the workflow request",status:gh.status},502);
   return json({message:"Collection workflow requested. Reload published listings after it completes."},202);
 }catch{return json({error:"Refresh request failed"},503);}
});
