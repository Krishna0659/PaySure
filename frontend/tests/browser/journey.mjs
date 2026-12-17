// Replay of the inspected CLI journey. Production code uses no test identities.
import { chromium } from 'playwright';
import { installCheckoutFixture } from './checkout-fixture.js';
import { mkdir, writeFile } from 'node:fs/promises';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
const origin='http://127.0.0.1:58111';
const output=fileURLToPath(new URL('../../../output/playwright/',import.meta.url));
await mkdir(output,{recursive:true});
const browser=await chromium.launch({headless:true,...(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{})});
const results=[];
const title=`Browser release contract ${Date.now()}`;
const contexts=[];
async function pageFor(role,path){const context=await browser.newContext({viewport:{width:1440,height:1000}});contexts.push(context);const page=await context.newPage();page.on('pageerror',error=>console.log('browser exception',error.name,error.message.slice(0,120)));
page.on('response',res=>{if(res.status()>=400)console.log('browser response',res.status(),new URL(res.url()).pathname);});
page.on('requestfailed',req=>console.log('browser request failed',new URL(req.url()).pathname));
page.on('dialog',async d=>{if(d.type()==='confirm')await d.accept();else await d.dismiss();});await page.goto(`${origin}${path}?test_role=${role}`);return page;}
async function check(name,fn){await fn();results.push({name,status:'PASS'});console.log(`PASS ${name}`);}
try {
 const client=await pageFor('client','/invoices/new');
 await check('Creation failure preserves inputs',async()=>{
  await client.getByPlaceholder('e.g. Website Overhaul Design').fill(title);
  await client.getByPlaceholder('Milestone 1 Name').fill('Browser deliverable');
  await client.getByPlaceholder('Amount',{exact:true}).fill('1000001');
  await client.getByRole('button',{name:'Create Invoice',exact:true}).last().click();
  await client.getByText('Amount is outside the permitted INR limit.').waitFor();
  assert.equal(await client.getByPlaceholder('e.g. Website Overhaul Design').inputValue(),title);
 });
 let invoiceUrl;
 await check('Atomic creation and verified capture show 100 INR',async()=>{
  await client.getByPlaceholder('Amount',{exact:true}).fill('100');
  await client.getByRole('button',{name:'Create Invoice',exact:true}).last().click();
  await client.waitForURL('**/invoices');
  await client.getByText(title,{exact:true}).click();
  await client.waitForURL(/\/invoices\/[0-9a-f-]{36}$/);invoiceUrl=client.url();
  await client.getByRole('heading',{name:title,exact:true}).waitFor();
  await client.evaluate(installCheckoutFixture);
  await client.getByRole('button',{name:'Fund Project',exact:true}).click();
  await client.getByText('₹100 locked',{exact:true}).waitFor();
 });
 const freelancer=await pageFor('freelancer','/marketplace');
 await check('Freelancer proposal and atomic client assignment',async()=>{
  await freelancer.getByRole('textbox').fill('Browser proposal with acceptance');
  await freelancer.getByRole('button',{name:'Apply',exact:true}).click();
  await freelancer.getByText('Application submitted. Private project details become available after assignment.', {exact:true}).waitFor();
  await client.getByRole('button',{name:'Applications',exact:true}).click();
  const assignment=client.waitForResponse(r=>r.request().method()==='POST' &&
    /\/applications\/[^/]+\/approve$/.test(new URL(r.url()).pathname));
  await client.getByRole('button',{name:'Approve',exact:true}).click();
  assert.equal((await assignment).ok(),true);
  await freelancer.goto(invoiceUrl);
  await freelancer.getByRole('heading',{name:title,exact:true}).waitFor();
  await freelancer.getByRole('button',{name:'Submit Work'}).click();
  await freelancer.getByPlaceholder('Deliverable URL or notes...').fill('Browser final delivery');
  await freelancer.getByRole('button',{name:'Submit',exact:true}).click();
  await freelancer.getByText('Submitted',{exact:true}).waitFor();
 });
 await check('Client approval then release conserves accounting',async()=>{
  await client.reload();
  const approval=client.waitForResponse(r=>r.url().includes('/approve')&&r.request().method()!=='GET');
  await client.getByRole('button',{name:'Approve Work'}).click();
  const approved=await approval;assert.equal(approved.status(),200,await approved.text());
  await client.getByRole('button',{name:'Release Payment'}).click();
  await client.getByText('₹0 locked',{exact:true}).waitFor();
  await client.getByText('Completed',{exact:true}).waitFor();
  const region=client.getByRole('region',{name:'Project accounting and rights'});
  const earned=region.getByText('Earned entitlement',{exact:true}).locator('..').locator('dd');
  await earned.filter({hasText:'₹100.00'}).waitFor();
  assert.equal(await earned.textContent(),'₹100.00');
  await client.screenshot({path:output+'client-release-final.png',fullPage:true});
 });
 await check('Profile save, account export and obligation-protected closure',async()=>{
  await freelancer.goto(origin+'/account');
  await freelancer.getByLabel('Full name',{exact:true}).fill('Browser retained freelancer');
  await freelancer.getByRole('button',{name:'Save profile'}).click();
  await freelancer.getByText('Profile saved.',{exact:true}).waitFor();
  const download=freelancer.waitForEvent('download');await freelancer.getByRole('button',{name:'Download my data'}).click();
  assert.equal((await download).suggestedFilename(),'paysure-account-export.json');
  await freelancer.getByRole('button',{name:'Request account closure'}).click();
  await freelancer.getByText('Status: blocked',{exact:true}).waitFor();
  await freelancer.getByText('Earned entitlement remains unsettled',{exact:true}).waitFor();
  await freelancer.screenshot({path:output+'account-blocked.png',fullPage:true});
 });
 await check('Unapproved provider setup surfaces failure',async()=>{
  await freelancer.getByLabel('Partner linked-account reference').fill('acc_testfixture');
  await freelancer.getByRole('button',{name:'Verify beneficiary reference'}).click();
  await freelancer.getByRole('alert').filter({hasText:'Approved Route operating model'}).waitFor();
 });
 const admin=await pageFor('admin','/admin');
 await check('Admin reporting and refused premature account closure',async()=>{
  await admin.getByText('Total Volume',{exact:true}).waitFor();
  assert.ok(Number((await admin.locator('main').innerText()).match(/₹([0-9,]+)/)[1].replaceAll(',',''))>=100);
  await admin.getByRole('button',{name:'User Directory'}).click();
  const row=admin.getByRole('row').filter({hasText:'freelancer@example.com'});
  const response=admin.waitForResponse(r=>r.url().includes('complete-closure'));
  await row.getByRole('button',{name:'Complete closure'}).click();assert.equal((await response).status(),409);
  await admin.screenshot({path:output+'admin-final.png',fullPage:true});
 });
} catch(error){for(const [i,c] of contexts.entries()){for(const page of c.pages()){await page.screenshot({path:output+`failure-${i}.png`,fullPage:true});await writeFile(output+`failure-${i}.txt`,await page.locator('body').innerText());}}results.push({name:'Journey error',status:'FAIL',detail:error.message});throw error;}
finally {await writeFile(output+'journey-results.json',JSON.stringify({scope:'Real Chromium with test-owned Clerk signing key and provider transport, isolated migrated PostgreSQL; external SSO/checkout not certified',results},null,2));await browser.close();}
