// Only disposable synthetic demo workspaces are modified by this acceptance check.
import assert from 'node:assert/strict';
import fs from 'node:fs';
const origin = process.argv[2] || 'http://127.0.0.1:8790';
if (!['http://127.0.0.1:8790', 'https://sentinel-rbac-demo.pages.dev'].includes(origin)) throw new Error('Unapproved demo target');
const evidence = [];
class Visitor {
  cookies = new Map(); token = '';
  async call(method, path, data) {
    const response = await fetch(origin + path, {
      method, headers: {Origin: origin, ...(this.token ? {Authorization: `Bearer ${this.token}`} : {}),
        Cookie: [...this.cookies].map(([k,v]) => `${k}=${v}`).join('; '),
        ...(data ? {'Content-Type': 'application/json'} : {})},
      body: data ? JSON.stringify(data) : undefined, signal: AbortSignal.timeout(35000),
    });
    for (const cookie of response.headers.getSetCookie()) {
      const pair = cookie.split(';')[0], i = pair.indexOf('=');
      if (pair.slice(i+1)) this.cookies.set(pair.slice(0,i), pair.slice(i+1));
      else this.cookies.delete(pair.slice(0,i));
    }
    const raw = await response.text();
    let body; try {body = JSON.parse(raw);} catch {body = raw;}
    evidence.push({method,path,status:response.status});
    return {status:response.status,body};
  }
  async login(username) {
    const result = await this.call('POST','/api/auth/login',{username,password:'Sentinel@2026'});
    assert.equal(result.status,200,JSON.stringify(result.body));
    this.token = result.body.access_token;
    return result.body;
  }
}
const admin = new Visitor(), other = new Visitor();
assert.equal((await admin.call('GET','/api/customers')).status,401);
assert.equal((await admin.call('GET','/ready')).body.session_store,'durable-object');
await admin.login('admin');
await other.login('admin');
assert.equal((await admin.call('GET','/api/customers')).body.total,24);
const roles = (await admin.call('GET','/api/roles')).body;
assert.equal(roles.total,6);
const added = await admin.call('POST','/api/roles',{name:'公开演示验收角色',code:'qa_demo_role',data_scope:'SELF',permission_ids:[],custom_dept_ids:[]});
assert.equal(added.status,201);
const changed = await admin.call('PUT',`/api/roles/${added.body.id}`,{
  name:'公开演示验收角色已更新',code:'qa_demo_role',data_scope:'SELF',permission_ids:[],custom_dept_ids:[],revision:added.body.revision,
});
assert.equal(changed.status,200);
assert.equal((await admin.call('GET','/api/roles')).body.total,7);
assert.equal((await other.call('GET','/api/roles')).body.total,6);
const customer = (await admin.call('GET','/api/customers')).body.items[0];
assert.equal((await admin.call('DELETE',`/api/customers/${customer.id}?revision=${customer.revision}`)).status,204);
assert.equal((await admin.call('GET','/api/customers')).body.total,23);
assert.equal((await other.call('GET','/api/customers')).body.total,24);
assert.equal((await admin.call('GET','/api/customers/export')).status,200);
assert.equal((await admin.call('GET','/api/audit-logs')).status,200);
const refreshed = await admin.call('POST','/api/auth/refresh');
assert.equal(refreshed.status,200);
admin.token = refreshed.body.access_token;
assert.equal((await admin.call('GET','/api/customers')).body.total,23);
const foreignToken = admin.token;
await other.login('staff');
assert.equal((await other.call('GET','/api/customers')).body.total,4);
assert.equal((await other.call('GET','/api/roles')).status,403);
assert.equal((await other.call('GET','/api/customers/export')).status,403);
other.token = foreignToken;
assert.equal((await other.call('GET','/api/customers')).status,401);
assert.equal((await admin.call('POST','/demo/reset')).status,204);
admin.token = '';
await admin.login('admin');
assert.equal((await admin.call('GET','/api/customers')).body.total,24);
assert.equal((await admin.call('GET','/api/roles')).body.total,6);
const report = {origin,checkedAt:new Date().toISOString(),passed:true,checks:evidence,
  verified:['native backend RBAC','role create/update persistence','visitor isolation','refresh rotation','export','audit','204 response','demo reset']};
fs.mkdirSync('.local/qa',{recursive:true});
fs.writeFileSync('.local/qa/'+(origin.startsWith('https:')?'public':'local')+'-acceptance.json',JSON.stringify(report,null,2));
console.log(JSON.stringify({passed:true,origin,requests:evidence.length,verified:report.verified}));
