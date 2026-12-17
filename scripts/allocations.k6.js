import http from 'k6/http';
import exec from 'k6/execution';
import { Counter, Rate, Trend } from 'k6/metrics';

const origin = 'http://127.0.0.1:58110';
const conflict = __ENV.CASE === 'conflict';
const count = 40;
const completed = new Counter('completed_allocations');
const unexpected = new Rate('unexpected');
const command = new Trend('financial_command_ms', true);
export const options = {
  vus: 4, iterations: count, maxRedirects: 0,
  summaryTrendStats: ['med','p(95)','p(99)'],
  thresholds: {
    unexpected: ['rate==0'], http_req_failed: ['rate==0'],
    completed_allocations: ['count==40'], iterations: ['count==40'],
  },
};
function get(path) {
  const response = http.get(origin + path);
  if (response.status !== 200) throw new Error('Fixture unavailable');
  return response.json();
}
export function setup() {
  const rows = get('/test-load');
  if (rows.length !== count || get('/test-invariants').alarms !== 0)
    throw new Error('Invalid initial state');
  return {rows, client: get('/test-token/client').token,
          freelancer: get('/test-token/freelancer').token};
}
export default function (data) {
  const row = data.rows[exec.scenario.iterationInTest];
  const endpoint = origin + '/api/v1/milestones/' + row.mid;
  const params = (token, name) => ({
    headers: {Authorization:'Bearer '+token, 'Content-Type':'application/json'},
    tags: {name},
  });
  function record(ok) {
    unexpected.add(!ok);
    if (!ok) throw new Error('Unexpected financial response');
  }
  if (conflict) {
    const callback = ['POST', origin+'/payments/webhook', row.body, {
      headers: {'Content-Type':'application/json','X-Razorpay-Signature':row.signature,
                'X-Razorpay-Event-Id':row.event}, tags:{name:'duplicate-capture'},
    }];
    const copies = http.batch([callback,callback]);
    record(copies.every(r=>r.status===200 && r.json('status')==='accepted') &&
           copies[0].json('event_id')===copies[1].json('event_id'));
  }
  record(http.post(endpoint+'/submit','{}',params(data.freelancer,'submit')).status===200);
  const approval = ['POST',endpoint+'/approve',null,params(data.client,'approve')];
  if (conflict) {
    approval[3].responseCallback = http.expectedStatuses(200,400,409);
    const replies = http.batch([approval, approval]);
    record(replies.filter(r=>r.status===200).length===1 &&
           replies.some(r=>[400,409].includes(r.status)));
  } else {
    record(http.post(approval[1],null,approval[3]).status===200);
    const release = http.post(origin+'/api/v1/escrow/release/'+row.mid,null,
                              params(data.client,'release'));
    command.add(release.timings.duration);
    record(release.status===200);
  }
  completed.add(1);
}
export function teardown() {
  const state = get('/test-outcomes');
  const checks = get('/test-invariants');
  if (checks.alarms || checks.invoices!==count || checks.milestones!==count ||
      state.done!==count || state.inbox!==count ||
      state.released!==(conflict?0:count) || state.approved!==(conflict?count:0) ||
      state.remaining.length!==count || state.remaining.some(x=>x!==(conflict?10000:0)))
    throw new Error('FAILED: committed allocation mismatch');
}
