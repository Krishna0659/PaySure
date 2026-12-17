// Run against a fresh python -m tests.browser_server only.
import http from 'k6/http';
import { Counter, Rate } from 'k6/metrics';
import { fail } from 'k6';
const base = 'http://127.0.0.1:58110';
const reject = __ENV.CASE === 'reject';
const iterations = 200;
const completed = new Counter('completed_invoices');
const errors = new Rate('unexpected');
export const options = {
  vus: 4, iterations, maxRedirects: 0,
  summaryTrendStats: ['med', 'p(95)', 'p(99)'],
  thresholds: { unexpected: ['rate==0'], iterations: ['count==200'],
                http_req_failed: ['rate==0'] },
};
function snapshot() {
  const result = http.get(base + '/test-invariants');
  if (result.status !== 200) fail('No local fixture');
  return result.json();
}
export function setup() {
  const initial = snapshot();
  if (initial.alarms || initial.invoices || initial.milestones) fail('Require clean fixture');
  const token = http.get(base + '/test-token/client').json('token');
  if (!token) fail('No fixture identity');
  return token;
}
export default function (token) {
  const expected = reject ? 400 : 201;
  const result = http.post(base + '/api/v1/invoices/project', JSON.stringify({
    title: 'Isolated project', total_amount: reject ? '0.30' : '0.29',
    milestones: [{ title: 'A', amount: '0.10' }, { title: 'B', amount: '0.19' }],
  }), {headers: {Authorization: 'Bearer ' + token, 'Content-Type': 'application/json'},
       tags: {scenario_kind: reject ? 'reject' : 'create'},
       responseCallback: http.expectedStatuses(expected)});
  errors.add(result.status !== expected);
  completed.add(result.status === 201 ? 1 : 0);
}
export function teardown() {
  const state = snapshot();
  const expected = reject ? 0 : iterations;
  if (state.alarms !== 0 || state.invoices !== expected || state.milestones !== expected * 2) {
    throw new Error('FAILED: invariant or committed count mismatch');
  }
}
