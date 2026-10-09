import {test} from 'node:test';
import assert from 'node:assert/strict';
import {apiErrorMessage} from '../src/lib/api-error.js';
test('backend string and nested error envelopes are visible',()=>{
 assert.equal(apiErrorMessage({error:'Approved partner required'},503),'Approved partner required');
 assert.equal(apiErrorMessage({error:{message:'Denied'}},403),'Denied');
});
test('validation details remain actionable and transport failures have a fallback',()=>{
 assert.equal(apiErrorMessage({error:'Validation failed',details:[{field:'amount',message:'Positive amount required'}]},422),'Positive amount required');
 assert.equal(apiErrorMessage({},502),'API error 502');
});
