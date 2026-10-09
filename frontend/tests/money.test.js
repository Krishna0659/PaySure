import test from 'node:test';
import assert from 'node:assert/strict';
import {toPaise,fromPaise} from '../src/lib/money.js';
test('exact decimal INR conversion',()=>{assert.equal(toPaise('0.29'),29);assert.equal(fromPaise(toPaise('0.10')+toPaise('0.19')),'0.29');});
test('invalid money values are rejected',()=>{for(const value of ['NaN','Infinity','-1','0','0.001','1e3','1000000.01'])assert.throws(()=>toPaise(value));});
